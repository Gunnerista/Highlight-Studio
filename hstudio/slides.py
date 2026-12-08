"""Full-screen slides (title, stats, text, section card) drawn with Pillow."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .common import HStudioError, fit_font, load_font
from .theme import Theme


def _canvas(size, theme: Theme) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size, theme.background)
    # Soft diagonal light so the slide is not a flat block of colour.
    glow = Image.new("L", size, 0)
    ImageDraw.Draw(glow).ellipse([int(w * 0.45), int(-h * 0.6), int(w * 1.5), int(h * 0.9)], fill=60)
    glow = glow.filter(ImageFilter.GaussianBlur(h // 4))
    img.paste(Image.new("RGB", size, theme.accent), (0, 0), glow.point(lambda v: v // 3))
    return img


def _accent_bar(d: ImageDraw.ImageDraw, x, y, h, theme: Theme):
    d.rectangle([x, y, x + max(6, h // 18), y + h], fill=theme.accent)


def title_slide(player: dict, size, theme: Theme) -> Image.Image:
    """Big name, number and one line of facts (position, club, born...)."""
    w, h = size
    img = _canvas(size, theme)
    d = ImageDraw.Draw(img)
    s = h / 1080
    x0 = int(140 * s)
    name = str(player.get("name", "")).upper()
    if not name:
        raise HStudioError("player.name is required for the title slide")
    number = player.get("number")
    if number not in (None, ""):
        nf = load_font(theme.heading_font, int(420 * s))
        txt = str(number)
        b = d.textbbox((0, 0), txt, font=nf)
        d.text((w - (b[2] - b[0]) - int(120 * s), int(h * 0.5 - (b[3] - b[1]) / 2 - b[1])), txt, font=nf,
               fill=tuple(int(c * 0.35 + bg * 0.65) for c, bg in zip(theme.accent, theme.background)))
    nf = fit_font(theme.heading_font, name, width=int(w * 0.62), height=int(190 * s))
    nb = d.textbbox((0, 0), name, font=nf)
    y_name = int(h * 0.46) - (nb[3] - nb[1])
    _accent_bar(d, x0 - int(40 * s), y_name + nb[1], nb[3] - nb[1], theme)
    d.text((x0, y_name), name, font=nf, fill=theme.text)
    facts = [str(player[k]) for k in ("position", "club", "born", "nationality", "foot", "height") if player.get(k)]
    if facts:
        ff = load_font(theme.sub_font, int(50 * s))
        d.text((x0, y_name + nb[3] + int(30 * s)), "   ·   ".join(facts).upper(), font=ff, fill=theme.muted)
    if player.get("tagline"):
        tf = load_font(theme.body_font, int(34 * s), weight=600)
        d.text((x0, y_name + nb[3] + int(110 * s)), str(player["tagline"]), font=tf, fill=theme.accent)
    return img


def stats_slide(title: str, stats: list[dict], size, theme: Theme, footnote: str | None = None) -> Image.Image:
    """Up to 8 tiles: big value, small label."""
    if not stats:
        raise HStudioError("stats slide needs at least one {label, value}")
    stats = stats[:8]
    w, h = size
    s = h / 1080
    img = _canvas(size, theme)
    d = ImageDraw.Draw(img)
    x0 = int(140 * s)
    hf = load_font(theme.heading_font, int(96 * s))
    _accent_bar(d, x0 - int(40 * s), int(150 * s), int(80 * s), theme)
    d.text((x0, int(140 * s)), str(title).upper(), font=hf, fill=theme.text)
    cols = 4 if len(stats) > 4 else len(stats)
    rows = (len(stats) + cols - 1) // cols
    gap = int(36 * s)
    tile_w = (w - 2 * x0 - gap * (cols - 1)) // cols
    tile_h = int(250 * s) if rows == 1 else int(220 * s)
    top = int(h * 0.36) if rows == 1 else int(h * 0.31)
    vf = load_font(theme.heading_font, int(130 * s))
    lf = load_font(theme.body_font, int(28 * s), weight=600)
    for i, st in enumerate(stats):
        r, c = divmod(i, cols)
        x = x0 + c * (tile_w + gap)
        y = top + r * (tile_h + gap)
        d.rounded_rectangle([x, y, x + tile_w, y + tile_h], radius=int(14 * s), fill=theme.panel)
        d.rectangle([x, y, x + tile_w, y + int(6 * s)], fill=theme.accent)
        val = str(st.get("value", ""))
        f = vf if d.textlength(val, font=vf) < tile_w - 40 * s else fit_font(theme.heading_font, val, width=int(tile_w - 40 * s))
        d.text((x + int(28 * s), y + int(28 * s)), val, font=f, fill=theme.text)
        d.text((x + int(30 * s), y + tile_h - int(62 * s)), str(st.get("label", "")).upper(), font=lf, fill=theme.muted)
    if footnote:
        ff = load_font(theme.body_font, int(24 * s), weight=500)
        d.text((x0, h - int(90 * s)), str(footnote), font=ff, fill=theme.muted)
    return img


def text_slide(title: str, lines: list[str], size, theme: Theme) -> Image.Image:
    w, h = size
    s = h / 1080
    img = _canvas(size, theme)
    d = ImageDraw.Draw(img)
    x0 = int(140 * s)
    hf = load_font(theme.heading_font, int(96 * s))
    _accent_bar(d, x0 - int(40 * s), int(200 * s), int(80 * s), theme)
    d.text((x0, int(190 * s)), str(title).upper(), font=hf, fill=theme.text)
    bf = load_font(theme.body_font, int(44 * s), weight=600)
    y = int(380 * s)
    for line in lines[:7]:
        d.rectangle([x0, y + int(20 * s), x0 + int(18 * s), y + int(38 * s)], fill=theme.accent)
        d.text((x0 + int(50 * s), y), str(line), font=bf, fill=theme.text)
        y += int(92 * s)
    return img


def card_slide(title: str, subtitle: str | None, size, theme: Theme) -> Image.Image:
    """Section divider, e.g. 'LEAGUE 1' / '2025 SEASON'."""
    w, h = size
    s = h / 1080
    img = _canvas(size, theme)
    d = ImageDraw.Draw(img)
    tf = fit_font(theme.heading_font, str(title).upper(), width=int(w * 0.75), height=int(170 * s))
    tb = d.textbbox((0, 0), str(title).upper(), font=tf)
    tx = (w - (tb[2] - tb[0])) // 2 - tb[0]
    ty = int(h * 0.45) - (tb[3] - tb[1]) // 2 - tb[1]
    d.text((tx, ty), str(title).upper(), font=tf, fill=theme.text)
    line_y = ty + tb[3] + int(34 * s)
    d.rectangle([w // 2 - int(90 * s), line_y, w // 2 + int(90 * s), line_y + int(8 * s)], fill=theme.accent)
    if subtitle:
        sf = load_font(theme.sub_font, int(56 * s))
        sb = d.textbbox((0, 0), str(subtitle).upper(), font=sf)
        d.text(((w - (sb[2] - sb[0])) // 2 - sb[0], line_y + int(40 * s)), str(subtitle).upper(), font=sf, fill=theme.muted)
    return img


def save(img: Image.Image, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    img.save(p)
    return p
