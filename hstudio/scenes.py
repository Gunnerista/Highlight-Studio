"""Split a long match video into scenes and write a reviewable clip list + contact sheet."""

from __future__ import annotations

from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from .common import HStudioError, load_font, read_frames


def detect(src: str | Path, threshold: float = 27.0, min_len: float = 1.5) -> list[tuple[float, float]]:
    try:
        from scenedetect import ContentDetector, SceneManager, open_video
    except ImportError:
        raise HStudioError("Scene cut needs PySceneDetect: pip install 'highlight-studio[scenes]'") from None
    video = open_video(str(src))
    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=threshold, min_scene_len=max(1, int(min_len * video.frame_rate))))
    sm.detect_scenes(video, show_progress=False)
    scenes = [(a.get_seconds(), b.get_seconds()) for a, b in sm.get_scene_list()]
    if not scenes:  # one continuous shot
        scenes = [(0.0, float(video.duration.get_seconds()))]
    return scenes


def write_clip_list(src: str | Path, scenes, out: str | Path, min_len: float = 1.5, max_len: float | None = None) -> Path:
    clips = []
    for i, (a, b) in enumerate(scenes, 1):
        if b - a < min_len:
            continue
        if max_len and b - a > max_len:
            b = a + max_len
        clips.append({"id": i, "clip": str(src), "start": round(a, 3), "end": round(b, 3), "keep": True, "tag": ""})
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    header = ("# Review: set keep: false to drop a scene, edit start/end, add a tag or a spotlight\n"
              "# spotlight example -> spotlight: {t: 12.4, x: 0.52, y: 0.63, name: 'PLAYER', number: 9}\n")
    p.write_text(header + yaml.safe_dump({"clips": clips}, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p


def contact_sheet(src: str | Path, scenes, out: str | Path, cols: int = 5, thumb_w: int = 384) -> Path:
    thumb_h = thumb_w * 9 // 16
    rows = (len(scenes) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb_w, max(1, rows) * (thumb_h + 34)), (14, 15, 18))
    d = ImageDraw.Draw(sheet)
    f = load_font("inter", 20, weight=700)
    for i, (a, b) in enumerate(scenes):
        mid = a + (b - a) / 2
        frame = next(read_frames(src, mid, 0.2, size=(thumb_w, thumb_h)), None)
        r, c = divmod(i, cols)
        x, y = c * thumb_w, r * (thumb_h + 34)
        if frame is not None:
            sheet.paste(Image.fromarray(frame), (x, y))
        d.text((x + 8, y + thumb_h + 6), f"#{i + 1}  {a:6.1f}s to {b:6.1f}s", font=f, fill=(230, 230, 230))
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(p, quality=88)
    return p
