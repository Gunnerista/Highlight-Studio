"""Player auto-tracking spotlight.

You give one seed point (time in the clip + where the player stands, as 0..1 of the frame).
YOLO finds people in every frame, ByteTrack links them into tracks, and we follow the
track that contains the seed. When the track is lost we re-attach to the nearest person,
and if nobody is close the spotlight fades out instead of jumping to the wrong player.

Security note: model weights are loaded with PyTorch (pickle). Only use weights you trust,
for example the official yolo11n.pt that Ultralytics downloads by default.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .common import HStudioError, load_font
from .theme import Theme


@dataclass
class Seed:
    t: float  # seconds from clip start
    x: float  # 0..1 horizontal position of the player (anywhere on the body)
    y: float  # 0..1 vertical position


def detect_tracks(frames: list[np.ndarray], model_name: str = "yolo11n.pt", imgsz: int = 1280, conf: float = 0.2,
                  progress=None) -> list[list[tuple[int, np.ndarray]]]:
    """Return, per frame, a list of (track_id, xyxy box) for every person."""
    # Stop Ultralytics from pip-installing packages at runtime; dependencies come from pyproject only.
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    try:
        from ultralytics import YOLO
    except ImportError:
        raise HStudioError("Spotlight needs Ultralytics: pip install 'highlight-studio[track]'") from None
    model = YOLO(model_name)
    out = []
    for i, fr in enumerate(frames):
        res = model.track(fr[..., ::-1], persist=True, classes=[0], imgsz=imgsz, conf=conf, verbose=False,
                          tracker="bytetrack.yaml")[0]
        boxes = []
        if res.boxes is not None and len(res.boxes):
            xyxy = res.boxes.xyxy.cpu().numpy()
            ids = res.boxes.id.cpu().numpy().astype(int) if res.boxes.id is not None else -np.arange(1, len(xyxy) + 1)
            boxes = [(int(t), b) for t, b in zip(ids, xyxy)]
        out.append(boxes)
        if progress:
            progress(i + 1, len(frames))
    return out


def _center(b):
    return np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2])


def follow(tracks, seed_frame: int, seed_xy: tuple[float, float], max_gap: int = 20) -> list[np.ndarray | None]:
    """Pick the seeded person and follow them forward and backward. Returns one box (or None) per frame."""
    n = len(tracks)
    seed_frame = min(max(0, seed_frame), n - 1)
    cands = tracks[seed_frame]
    if not cands:
        raise HStudioError(f"No person detected at the seed frame {seed_frame}. Move the seed time a little.")
    sx, sy = seed_xy

    def score(b):
        inside = b[0] <= sx <= b[2] and b[1] <= sy <= b[3]
        return (0 if inside else 1, np.linalg.norm(_center(b) - np.array([sx, sy])))

    tid, box = min(cands, key=lambda c: score(c[1]))
    path: list[np.ndarray | None] = [None] * n
    path[seed_frame] = box

    for direction in (1, -1):
        cur_id, last, gap, vel = tid, box, 0, np.zeros(2)
        i = seed_frame + direction
        while 0 <= i < n:
            here = dict(tracks[i])
            nxt = here.get(cur_id)
            if nxt is None and tracks[i]:
                pred = _center(last) + vel * (gap + 1)
                h = max(1.0, last[3] - last[1])
                cid, cb = min(tracks[i], key=lambda c: np.linalg.norm(_center(c[1]) - pred))
                if np.linalg.norm(_center(cb) - pred) < 0.9 * h:
                    cur_id, nxt = cid, cb
            if nxt is not None:
                vel = 0.7 * vel + 0.3 * (_center(nxt) - _center(last)) / (gap + 1)
                path[i], last, gap = nxt, nxt, 0
            else:
                gap += 1
                if gap > max_gap:
                    break
            i += direction
    return _smooth(path)


def _smooth(path, alpha: float = 0.35):
    out, prev = [], None
    for b in path:
        if b is None:
            out.append(None)
            prev = None
            continue
        prev = b.astype(float) if prev is None else alpha * b + (1 - alpha) * prev
        out.append(prev.copy())
    # fill short holes (<= 8 frames) by interpolation so the light does not flicker
    idx = [i for i, b in enumerate(out) if b is not None]
    for a, c in zip(idx, idx[1:]):
        if 1 < c - a <= 9:
            for k in range(a + 1, c):
                w = (k - a) / (c - a)
                out[k] = (1 - w) * out[a] + w * out[c]
    return out


def draw_spotlight(frame: np.ndarray, box, theme: Theme, label: str | None = None, strength: float = 1.0) -> np.ndarray:
    """Dim the frame around the player, glow ring at the feet, label above the head."""
    if box is None or strength <= 0:
        return frame
    h, w = frame.shape[:2]
    s = h / 1080
    x0, y0, x1, y1 = [float(v) for v in box]
    cx, bh = (x0 + x1) / 2, max(20.0, y1 - y0)
    img = Image.fromarray(frame).convert("RGBA")

    mask = Image.new("L", (w, h), 0)
    rx, ry = max(bh * 0.75, 70 * s), bh * 0.95
    ImageDraw.Draw(mask).ellipse([cx - rx, (y0 + y1) / 2 - ry, cx + rx, (y0 + y1) / 2 + ry], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(bh * 0.35))
    dim = Image.new("RGBA", (w, h), (0, 0, 0, int(115 * strength)))
    dim.putalpha(Image.eval(mask, lambda v: int((255 - v) * 0.45 * strength)))
    img = Image.alpha_composite(img, dim)

    ring = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    bw = max(10.0, x1 - x0)
    ew = min(max(bw * 0.75, 40 * s), 170 * s)
    eh = max(ew * 0.26, 10 * s)
    fy = min(y1, h - eh - 6 * s)  # keep the ring inside the frame on close-ups
    a = int(255 * strength)
    rd.ellipse([cx - ew, fy - eh, cx + ew, fy + eh], outline=(*theme.accent, a), width=max(3, int(5 * s)))
    glow = ring.filter(ImageFilter.GaussianBlur(8 * s))
    img = Image.alpha_composite(Image.alpha_composite(img, glow), ring)

    if label:
        d = ImageDraw.Draw(img)
        f = load_font(theme.heading_font, int(34 * s))
        tw = d.textlength(label, font=f)
        pad, bh_lab = int(14 * s), int(46 * s)
        lx, ly = cx - tw / 2 - pad, y0 - bh_lab - int(26 * s)
        lx = min(max(lx, 10 * s), w - tw - 2 * pad - 10 * s)
        ly = max(ly, 10 * s)
        d.rounded_rectangle([lx, ly, lx + tw + 2 * pad, ly + bh_lab], radius=int(6 * s), fill=(*theme.accent, a))
        tri = int(12 * s)
        d.polygon([(cx - tri, ly + bh_lab), (cx + tri, ly + bh_lab), (cx, ly + bh_lab + tri)], fill=(*theme.accent, a))
        b = d.textbbox((0, 0), label, font=f)
        d.text((lx + pad, ly + (bh_lab - (b[3] - b[1])) / 2 - b[1]), label, font=f, fill=(10, 10, 12, a))
    return np.asarray(img.convert("RGB"))


def strengths(path, fade: int = 8) -> list[float]:
    """Fade the spotlight in and out at the ends of each visible run."""
    n = len(path)
    out = [0.0] * n
    i = 0
    while i < n:
        if path[i] is None:
            i += 1
            continue
        j = i
        while j < n and path[j] is not None:
            j += 1
        for k in range(i, j):
            out[k] = min(1.0, (k - i + 1) / fade, (j - k) / fade)
        i = j
    return out
