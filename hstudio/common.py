"""Shared helpers: colours, fonts, safe subprocess calls and video I/O."""

from __future__ import annotations

import json
import os
import shutil
import subprocess  # nosec B404 - used only via _cmd() with list arguments
import urllib.request
from pathlib import Path
from typing import Iterator, Sequence

import numpy as np
from PIL import ImageFont

FPS_DEFAULT = 30
SIZE_DEFAULT = (1920, 1080)

# Open-licensed (SIL OFL) fonts fetched on demand from the official google/fonts repo.
# Nothing is bundled, so the repository stays small and licences stay with their source.
FONT_SOURCES = {
    "inter": "ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    "rajdhani-bold": "ofl/rajdhani/Rajdhani-Bold.ttf",
    "rajdhani-semibold": "ofl/rajdhani/Rajdhani-SemiBold.ttf",
    "sedgwick": "ofl/sedgwickavedisplay/SedgwickAveDisplay-Regular.ttf",
}
FONT_BASE_URL = "https://raw.githubusercontent.com/google/fonts/main/"
CACHE_DIR = Path(os.environ.get("HSTUDIO_CACHE", Path.home() / ".cache" / "highlight-studio"))


class HStudioError(RuntimeError):
    """A user-facing error with a readable message."""


def hex_rgb(value: str | Sequence[int]) -> tuple[int, int, int]:
    if isinstance(value, (list, tuple)):
        return tuple(int(v) for v in value[:3])  # type: ignore[return-value]
    v = str(value).lstrip("#")
    if len(v) != 6:
        raise HStudioError(f"Colour must be #RRGGBB, got {value!r}")
    return tuple(int(v[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def font_path(name_or_path: str) -> Path:
    """Return a local font file. Known names are downloaded once into the cache."""
    p = Path(name_or_path).expanduser()
    if p.suffix.lower() in {".ttf", ".otf"}:
        if not p.exists():
            raise HStudioError(f"Font file not found: {p}")
        return p
    key = name_or_path.lower()
    if key not in FONT_SOURCES:
        raise HStudioError(f"Unknown font {name_or_path!r}. Use a .ttf/.otf path or one of {sorted(FONT_SOURCES)}")
    dest = CACHE_DIR / "fonts" / f"{key}.ttf"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = FONT_BASE_URL + FONT_SOURCES[key]
        if not url.startswith("https://raw.githubusercontent.com/google/fonts/"):
            raise HStudioError("Refusing to download a font from an unexpected address")
        tmp = dest.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=30) as r, open(tmp, "wb") as f:  # nosec B310 - fixed https URL
            shutil.copyfileobj(r, f)
        try:
            if tmp.stat().st_size < 10_000:
                raise OSError("too small")
            ImageFont.truetype(str(tmp), 20)  # must parse as a real font
        except OSError:
            tmp.unlink(missing_ok=True)
            raise HStudioError(f"Font download looks wrong: {url}") from None
        tmp.replace(dest)
    return dest


def load_font(name_or_path: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(font_path(name_or_path)), int(size))
    if weight is not None:
        try:
            axes = f.get_variation_axes()
            vals = []
            for ax in axes:
                nm = ax.get("name", b"").decode() if isinstance(ax.get("name"), bytes) else str(ax.get("name"))
                if nm.lower().startswith("weight"):
                    vals.append(max(ax["minimum"], min(ax["maximum"], weight)))
                elif nm.lower().startswith("optical"):
                    vals.append(max(ax["minimum"], min(ax["maximum"], size)))
                else:
                    vals.append(ax["default"])
            f.set_variation_by_axes(vals)
        except (OSError, AttributeError):
            pass  # static font: weight is fixed by the file
    return f


def fit_font(name: str, text: str, *, width: int | None = None, height: int | None = None, weight: int | None = None):
    """Largest font size whose rendered text fits the given width and/or height."""
    lo, hi = 6, 600
    while hi - lo > 1:
        mid = (lo + hi) // 2
        b = load_font(name, mid, weight).getbbox(text)
        ok = (width is None or b[2] - b[0] <= width) and (height is None or b[3] - b[1] <= height)
        lo, hi = (mid, hi) if ok else (lo, mid)
    return load_font(name, lo, weight)


_TOOLS: dict[str, str] = {}


def require_tool(name: str) -> str:
    """Absolute path of an FFmpeg binary (resolved once, so later PATH changes cannot swap it)."""
    if name not in _TOOLS:
        path = shutil.which(name)
        if not path:
            raise HStudioError(f"'{name}' was not found on PATH. Install FFmpeg first (see README).")
        _TOOLS[name] = str(Path(path).resolve())
    return _TOOLS[name]


def _cmd(args: Sequence[str]) -> list[str]:
    args = list(args)
    if args[0] not in ("ffmpeg", "ffprobe"):
        raise HStudioError(f"Unexpected program: {args[0]}")
    return [require_tool(args[0]), *args[1:]]


# Inputs may only be local files or pipes (no http:, concat:, data: ... protocols).
LOCAL_ONLY = ["-protocol_whitelist", "file,pipe,fd"]


def run(args: Sequence[str]) -> None:
    """Run ffmpeg/ffprobe without a shell (arguments are never interpreted by a shell)."""
    res = subprocess.run(_cmd(args), capture_output=True, text=True)  # nosec B603 - fixed program, list args
    if res.returncode != 0:
        raise HStudioError(f"Command failed ({args[0]}): {res.stderr.strip()[-800:]}")


def probe(path: str | Path) -> dict:
    res = subprocess.run(  # nosec B603 - fixed program, list args
        _cmd(["ffprobe", "-v", "error", *LOCAL_ONLY, "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
         "-of", "json", str(path)]), capture_output=True, text=True)
    if res.returncode != 0:
        raise HStudioError(f"Cannot read video {path}: {res.stderr.strip()}")
    info = json.loads(res.stdout)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    return {"duration": float(info["format"]["duration"]), "width": v and v["width"], "height": v and v["height"],
            "has_audio": a}


def fit_filter(w: int, h: int, fps: int) -> str:
    """Scale to fit inside WxH, pad with black, fixed fps, square pixels."""
    return (f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1")


def read_frames(src: str | Path, start: float, duration: float, size=SIZE_DEFAULT, fps=FPS_DEFAULT) -> Iterator[np.ndarray]:
    """Yield RGB frames (H, W, 3) uint8 from src[start:start+duration]."""
    w, h = size
    cmd = ["ffmpeg", "-v", "error", *LOCAL_ONLY, "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{duration:.3f}",
           "-vf", fit_filter(w, h, fps), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(_cmd(cmd), stdout=subprocess.PIPE)  # nosec B603
    n = w * h * 3
    try:
        while True:
            buf = proc.stdout.read(n)  # type: ignore[union-attr]
            if len(buf) < n:
                break
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    finally:
        proc.stdout.close()  # type: ignore[union-attr]
        proc.wait()


class Encoder:
    """Write RGB frames to an H.264 file. Output appears under its final name only on success."""

    def __init__(self, out: str | Path, size=SIZE_DEFAULT, fps=FPS_DEFAULT, crf: int = 18):
        self.out = Path(out)
        self.tmp = self.out.with_name(self.out.stem + ".part.mp4")
        w, h = size
        self.size = size
        self.proc = subprocess.Popen(  # nosec B603
            _cmd(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
                  "-i", "-", *encode_args(fps, crf), str(self.tmp)]), stdin=subprocess.PIPE)
        self.frames = 0

    def write(self, frame: np.ndarray, repeat: int = 1) -> None:
        data = np.ascontiguousarray(frame[..., :3], dtype=np.uint8).tobytes()
        for _ in range(repeat):
            self.proc.stdin.write(data)  # type: ignore[union-attr]
            self.frames += 1

    def close(self) -> Path:
        self.proc.stdin.close()  # type: ignore[union-attr]
        if self.proc.wait() != 0:
            raise HStudioError(f"Encoding failed for {self.out}")
        self.tmp.replace(self.out)
        return self.out


def encode_args(fps: int, crf: int = 18) -> list[str]:
    return ["-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(fps),
            "-g", str(fps * 2), "-an"]
