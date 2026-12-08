"""Command line: hstudio <command> ...  (run `hstudio -h`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .common import HStudioError, font_path, FONT_SOURCES


def _cmd_build(a):
    from .build import build, compress

    out = build(a.project, keep_work=not a.clean)
    print(f"done: {out}")
    if a.web:
        web = out.with_name(out.stem + "_web.mp4")
        compress(out, web, a.web_mb)
        print(f"web copy: {web}")


def _cmd_scenes(a):
    from .scenes import contact_sheet, detect, write_clip_list

    scenes = detect(a.video, a.threshold, a.min_len)
    out = Path(a.out or Path(a.video).with_suffix(".clips.yaml"))
    write_clip_list(a.video, scenes, out, a.min_len, a.max_len)
    sheet = contact_sheet(a.video, scenes, out.with_suffix(".jpg"))
    print(f"{len(scenes)} scenes -> {out}\ncontact sheet -> {sheet}")


def _cmd_spotlight(a):
    """Spotlight one clip without a project file (quick test)."""
    import tempfile

    import yaml

    from .build import build

    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "p.yaml"
        proj.write_text(yaml.safe_dump({
            "output": str(Path(a.out).resolve()), "work_dir": str(Path(td) / "w"), "keep_clip_audio": True,
            "player": {"name": a.name, "number": a.number},
            "timeline": [{"clip": str(Path(a.video).resolve()), "start": a.start, "end": a.end, "tag": a.tag,
                          "spotlight": {"t": a.t, "x": a.x, "y": a.y, "freeze": a.freeze}}]}), encoding="utf-8")
        print(f"done: {build(proj)}")


def _cmd_stats(a):
    from . import stats

    if a.env_file:
        stats.load_env_file(a.env_file)
    if a.search:
        for p in stats.search_players(a.search):
            print(f"{p['id']:<16} {p['name']}  |  {p.get('team') or ''}  |  {p.get('position') or ''}")
        return
    if not (a.player and a.season):
        raise HStudioError("Give --player and --season (or --search NAME to find the player id)")
    bundle = stats.fetch(a.player, a.season, a.competition)
    out = stats.save_bundle(bundle, a.out)
    print(f"saved -> {out}")
    for t in stats.to_tiles(bundle):
        print(f"  {t['label']:<16} {t['value']}")


def _cmd_slide(a):
    import json

    import yaml

    from . import slides
    from .theme import Theme

    data = yaml.safe_load(Path(a.spec).read_text(encoding="utf-8")) if a.spec else {}
    theme = Theme.from_dict(data.get("theme"))
    size = tuple(data.get("size", (1920, 1080)))
    kind = a.kind
    if kind == "title":
        img = slides.title_slide(data.get("player") or {}, size, theme)
    elif kind == "stats":
        tiles = data.get("stats")
        if a.from_stats:
            from .stats import to_tiles
            tiles = to_tiles(json.loads(Path(a.from_stats).read_text(encoding="utf-8")))
        img = slides.stats_slide(data.get("title", "Season numbers"), tiles or [], size, theme, data.get("footnote"))
    elif kind == "text":
        img = slides.text_slide(data.get("title", ""), data.get("lines") or [], size, theme)
    else:
        img = slides.card_slide(data.get("title", ""), data.get("subtitle"), size, theme)
    print(f"saved -> {slides.save(img, a.out)}")


def _cmd_fonts(a):
    for k in FONT_SOURCES:
        print(f"{k:<20} {font_path(k)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="hstudio", description="Football player highlight builder")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="render a project YAML into a video")
    b.add_argument("project")
    b.add_argument("--web", action="store_true", help="also write a small web copy")
    b.add_argument("--web-mb", type=float, default=50)
    b.add_argument("--clean", action="store_true", help="delete cached segments afterwards")
    b.set_defaults(fn=_cmd_build)

    s = sub.add_parser("scenes", help="cut a long video into scenes + contact sheet + clip list")
    s.add_argument("video")
    s.add_argument("-o", "--out")
    s.add_argument("--threshold", type=float, default=27.0)
    s.add_argument("--min-len", type=float, default=1.5)
    s.add_argument("--max-len", type=float, default=None)
    s.set_defaults(fn=_cmd_scenes)

    t = sub.add_parser("spotlight", help="track one player in one clip and render it")
    t.add_argument("video")
    t.add_argument("--start", type=float, default=0)
    t.add_argument("--end", type=float, required=True)
    t.add_argument("--t", type=float, required=True, help="seed time (seconds in the source video)")
    t.add_argument("--x", type=float, required=True, help="player x as 0..1 of width")
    t.add_argument("--y", type=float, required=True, help="player y as 0..1 of height")
    t.add_argument("--name", default="")
    t.add_argument("--number", default="")
    t.add_argument("--tag", default=None)
    t.add_argument("--freeze", type=float, default=0.0)
    t.add_argument("-o", "--out", default="spotlight.mp4")
    t.set_defaults(fn=_cmd_spotlight)

    st = sub.add_parser("stats", help="fetch season numbers from TheStatsAPI (key from THESTATSAPI_KEY)")
    st.add_argument("--search")
    st.add_argument("--player")
    st.add_argument("--season")
    st.add_argument("--competition")
    st.add_argument("--env-file", help="read THESTATSAPI_KEY from this .env (never printed)")
    st.add_argument("-o", "--out", default="stats.json")
    st.set_defaults(fn=_cmd_stats)

    sl = sub.add_parser("slide", help="render a single slide PNG")
    sl.add_argument("kind", choices=["title", "stats", "text", "card"])
    sl.add_argument("--spec", help="YAML with player/stats/title/lines/theme")
    sl.add_argument("--from-stats", help="stats.json from `hstudio stats`")
    sl.add_argument("-o", "--out", default="slide.png")
    sl.set_defaults(fn=_cmd_slide)

    f = sub.add_parser("fonts", help="download the open-licence fonts into the cache")
    f.set_defaults(fn=_cmd_fonts)

    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except HStudioError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
