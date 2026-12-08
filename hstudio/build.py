"""Project YAML -> finished highlight video.

Every timeline item becomes one encoded segment (same size, fps, codec and audio format),
segments are joined with the concat demuxer without re-encoding, then an optional music bed
is mixed in. Paths in the YAML are resolved relative to the YAML file.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from . import overlay, slides, stats as stats_mod
from .common import LOCAL_ONLY, Encoder, HStudioError, encode_args, fit_filter, probe, read_frames, require_tool, run
from .theme import Theme

AUDIO_ARGS = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
SILENCE = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]


class Project:
    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        if not self.path.is_file():
            raise HStudioError(f"Project file not found: {self.path}")
        # safe_load: YAML cannot create Python objects or run code.
        self.cfg = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        self.root = self.path.parent
        self.size = tuple(int(v) for v in self.cfg.get("size", (1920, 1080)))
        self.fps = int(self.cfg.get("fps", 30))
        self.theme = Theme.from_dict(self.cfg.get("theme"))
        self.player = self.cfg.get("player") or {}
        self.keep_audio = bool(self.cfg.get("keep_clip_audio", False))
        out = self.cfg.get("output", "out/highlights.mp4")
        self.output = self.rel(out)
        if self.output.suffix.lower() != ".mp4":
            raise HStudioError("output must be an .mp4 file")
        self.work = self.rel(self.cfg.get("work_dir", ".hstudio_work"))

    def rel(self, p: str | Path) -> Path:
        p = Path(str(p)).expanduser()
        return p if p.is_absolute() else (self.root / p).resolve()

    def timeline(self) -> list[dict]:
        items = []
        for it in self.cfg.get("timeline") or []:
            if not isinstance(it, dict):
                raise HStudioError(f"Timeline items must be mappings, got {it!r}")
            if "clips" in it:  # include a reviewed clip list from `hstudio scenes`
                data = yaml.safe_load(self.rel(it["clips"]).read_text(encoding="utf-8")) or {}
                for c in data.get("clips", []):
                    if c.get("keep", True):
                        merged = {k: v for k, v in it.items() if k != "clips"}
                        merged.update({k: v for k, v in c.items() if v not in (None, "")})
                        items.append(merged)
            else:
                items.append(it)
        if not items:
            raise HStudioError("The timeline is empty")
        return items


def _key(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _still_segment(pj: Project, img: Image.Image, seconds: float, out: Path) -> Path:
    frames = max(1, round(seconds * pj.fps))
    png = out.with_suffix(".png")
    img.convert("RGB").resize(pj.size).save(png)
    tmp = out.with_name(out.stem + ".part.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-framerate", str(pj.fps), "-i", str(png), *SILENCE,
         "-vf", f"format=yuv420p,loop=-1:1,trim=end_frame={frames},setpts=N/{pj.fps}/TB",
         "-t", f"{frames / pj.fps:.4f}", *encode_args(pj.fps)[:-1], *AUDIO_ARGS, "-shortest", str(tmp)])
    tmp.replace(out)
    return out


def _slide_image(pj: Project, it: dict) -> Image.Image:
    kind = it.get("slide")
    if kind == "title":
        return slides.title_slide({**pj.player, **(it.get("player") or {})}, pj.size, pj.theme)
    if kind == "stats":
        tiles = it.get("stats")
        if not tiles and it.get("from_stats"):
            bundle = json.loads(pj.rel(it["from_stats"]).read_text(encoding="utf-8"))
            tiles = stats_mod.to_tiles(bundle, it.get("position"), int(it.get("limit", 8)))
            if "only" in it:
                wanted = [str(x).lower() for x in it["only"]]
                tiles = [t for t in tiles if t["label"].lower() in wanted]
        return slides.stats_slide(it.get("title", "Season numbers"), tiles or [], pj.size, pj.theme, it.get("footnote"))
    if kind == "text":
        return slides.text_slide(it.get("title", ""), it.get("lines") or [], pj.size, pj.theme)
    if kind == "card":
        return slides.card_slide(it.get("title", ""), it.get("subtitle"), pj.size, pj.theme)
    raise HStudioError(f"Unknown slide type {kind!r} (use title, stats, text or card)")


def _clip_segment(pj: Project, it: dict, out: Path) -> Path:
    src = pj.rel(it["clip"])
    if not src.is_file():
        raise HStudioError(f"Clip not found: {src}")
    info = probe(src)
    start = float(it.get("start", 0))
    end = float(it.get("end", info["duration"]))
    if end <= start:
        raise HStudioError(f"Clip end must be after start: {src.name} {start}->{end}")
    dur = end - start
    w, h = pj.size
    ov = overlay.clip_overlay(pj.size, pj.theme, it.get("tag"), it.get("corner") or pj.cfg.get("corner"))
    use_audio = pj.keep_audio and info["has_audio"] and it.get("audio", True)

    if it.get("spotlight"):
        return _spotlight_segment(pj, it, src, start, dur, ov, use_audio, out)

    ov_png = out.with_name(out.stem + "_ov.png")
    ov.save(ov_png)
    tmp = out.with_name(out.stem + ".part.mp4")
    audio_in = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src)] if use_audio else SILENCE
    run(["ffmpeg", "-v", "error", "-y", *LOCAL_ONLY, "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-i", str(ov_png),
         *audio_in, "-filter_complex", f"[0:v]{fit_filter(w, h, pj.fps)}[v];[v][1:v]overlay=0:0,format=yuv420p[vo]",
         "-map", "[vo]", "-map", "2:a", "-t", f"{dur:.3f}", *encode_args(pj.fps)[:-1], *AUDIO_ARGS, str(tmp)])
    tmp.replace(out)
    return out


def _spotlight_segment(pj, it, src, start, dur, ov: Image.Image, use_audio, out: Path) -> Path:
    from . import track

    sp = it["spotlight"]
    frames = list(read_frames(src, start, dur, pj.size, pj.fps))
    if not frames:
        raise HStudioError(f"No frames read from {src}")
    w, h = pj.size
    seed_t = float(sp.get("t", start)) - (start if sp.get("absolute", True) else 0)
    seed_frame = int(round(seed_t * pj.fps))
    print(f"  tracking {len(frames)} frames of {src.name} ...", flush=True)
    tracks = track.detect_tracks(frames, sp.get("model", "yolo11n.pt"), int(sp.get("imgsz", 1280)),
                                 float(sp.get("conf", 0.2)))
    path = track.follow(tracks, seed_frame, (float(sp["x"]) * w, float(sp["y"]) * h))
    strength = track.strengths(path)
    if sp.get("only_before") is not None:  # light only until the action, e.g. the first 3 seconds
        stop = int(float(sp["only_before"]) * pj.fps)
        strength = [s if i < stop else max(0.0, 1 - (i - stop) / 10) * s for i, s in enumerate(strength)]
    name = sp.get("name", pj.player.get("name", ""))
    number = sp.get("number", pj.player.get("number"))
    label = sp.get("label") or " ".join(str(v) for v in (number, str(name).upper()) if v not in (None, "")).strip()
    freeze = float(sp.get("freeze", 0))
    ov_arr = np.asarray(ov)
    alpha = ov_arr[..., 3:4].astype(np.float32) / 255.0

    def comp(fr):
        return (fr * (1 - alpha) + ov_arr[..., :3] * alpha).astype(np.uint8)

    vid = out.with_name(out.stem + "_v.mp4")
    enc = Encoder(vid, pj.size, pj.fps)
    freeze_frames = int(round(freeze * pj.fps))
    for i, fr in enumerate(frames):
        if i == seed_frame and freeze_frames:
            lit = track.draw_spotlight(fr, path[i], pj.theme, label, 1.0)
            enc.write(comp(lit), repeat=freeze_frames)
        enc.write(comp(track.draw_spotlight(fr, path[i], pj.theme, label, strength[i])))
    enc.close()

    total = (len(frames) + freeze_frames) / pj.fps
    tmp = out.with_name(out.stem + ".part.mp4")
    if use_audio:
        cut = seed_frame / pj.fps
        af = (f"[1:a]atrim=0:{cut:.4f},asetpts=PTS-STARTPTS[a1];[1:a]atrim={cut:.4f},asetpts=PTS-STARTPTS[a2];"
              f"[2:a]atrim=0:{freeze_frames / pj.fps:.4f}[s];[a1][s][a2]concat=n=3:v=0:a=1[a]")
        run(["ffmpeg", "-v", "error", "-y", "-i", str(vid), "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
             *SILENCE, "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy", *AUDIO_ARGS,
             "-t", f"{total:.4f}", str(tmp)])
    else:
        run(["ffmpeg", "-v", "error", "-y", "-i", str(vid), *SILENCE, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             *AUDIO_ARGS, "-t", f"{total:.4f}", str(tmp)])
    tmp.replace(out)
    vid.unlink(missing_ok=True)
    return out


def build(project_path: str | Path, keep_work: bool = True) -> Path:
    require_tool("ffmpeg")
    pj = Project(project_path)
    pj.work.mkdir(parents=True, exist_ok=True)
    items = pj.timeline()
    segs: list[Path] = []
    for n, it in enumerate(items, 1):
        seg = pj.work / f"seg_{n:03d}_{_key([it, pj.cfg.get('theme'), pj.player, pj.size, pj.fps, pj.keep_audio])}.mp4"
        if seg.exists():  # cached: same item, same settings
            segs.append(seg)
            continue
        print(f"[{n}/{len(items)}] {next(iter(it))}", flush=True)
        if "slide" in it:
            _still_segment(pj, _slide_image(pj, it), float(it.get("duration", 4)), seg)
        elif "image" in it:
            img = Image.open(pj.rel(it["image"]))
            _still_segment(pj, img, float(it.get("duration", 4)), seg)
        elif "clip" in it:
            _clip_segment(pj, it, seg)
        else:
            raise HStudioError(f"Timeline item {n} needs one of slide, image, clip or clips")
        segs.append(seg)

    lst = pj.work / "concat.txt"
    # concat list quoting: a ' inside a path is written as '\'' (ffmpeg concat syntax)
    lst.write_text("".join("file '" + s.as_posix().replace("'", "'\\''") + "'\n" for s in segs), encoding="utf-8")
    joined = pj.work / "joined.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])

    pj.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = pj.output.with_name(pj.output.stem + ".part.mp4")
    music = pj.cfg.get("music")
    if music:
        m = pj.rel(music["file"])
        if not m.is_file():
            raise HStudioError(f"Music file not found: {m}")
        total = probe(joined)["duration"]
        vol = float(music.get("volume", 1.0))
        fi, fo = float(music.get("fade_in", 1.0)), float(music.get("fade_out", 2.5))
        start = float(music.get("start", 0))
        clip_vol = float(music.get("clip_volume", 0.0 if not pj.keep_audio else 0.35))
        mf = (f"[1:a]atrim={start}:{start + total:.3f},asetpts=PTS-STARTPTS,volume={vol},"
              f"afade=t=in:d={fi},afade=t=out:st={max(0.0, total - fo):.3f}:d={fo}[m];"
              f"[0:a]volume={clip_vol}[c];[m][c]amix=inputs=2:duration=first:normalize=0[a]")
        run(["ffmpeg", "-v", "error", "-y", "-i", str(joined), "-stream_loop", "-1", "-i", str(m), "-filter_complex", mf,
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", *AUDIO_ARGS, "-movflags", "+faststart", "-t", f"{total:.3f}",
             str(tmp)])
    else:
        run(["ffmpeg", "-v", "error", "-y", "-i", str(joined), "-c", "copy", "-movflags", "+faststart", str(tmp)])
    tmp.replace(pj.output)
    if not keep_work:
        shutil.rmtree(pj.work, ignore_errors=True)
    return pj.output


def compress(src: str | Path, out: str | Path, target_mb: float = 50, height: int = 1080) -> Path:
    """Two-pass-free size target: pick a bitrate from the duration, cap the height."""
    require_tool("ffmpeg")
    info = probe(src)
    total_kbit = target_mb * 8 * 1024 * 0.96
    v_kbps = max(400, int(total_kbit / info["duration"] - 128))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", f"scale=-2:{min(height, info['height'] or height)}",
         "-c:v", "libx264", "-preset", "medium", "-b:v", f"{v_kbps}k", "-maxrate", f"{int(v_kbps * 1.5)}k",
         "-bufsize", f"{v_kbps * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
         str(tmp)])
    tmp.replace(out)
    return out
