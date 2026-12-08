"""Transparent overlays drawn on top of match clips: a bottom-left tag and a top-right label."""

from __future__ import annotations

from PIL import Image, ImageDraw

from .common import load_font
from .theme import Theme


def clip_overlay(size, theme: Theme, tag: str | None = None, corner: str | None = None) -> Image.Image:
    w, h = size
    s = h / 1080
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = load_font(theme.body_font, int(27 * s), weight=700)
    pad_x, box_h = int(22 * s), int(46 * s)
    if tag:
        tw = d.textlength(tag, font=f)
        x0, y0 = int(40 * s), h - int(40 * s) - box_h
        d.rounded_rectangle([x0, y0, x0 + tw + 2 * pad_x, y0 + box_h], radius=int(6 * s), fill=(*theme.panel, 215))
        d.rectangle([x0, y0, x0 + int(5 * s), y0 + box_h], fill=(*theme.accent, 255))
        _text_mid(d, (x0 + pad_x + int(3 * s), y0, box_h), tag, f, theme.text)
    if corner:
        tw = d.textlength(corner, font=f)
        x1, y0 = w - int(40 * s), int(40 * s)
        d.rounded_rectangle([x1 - tw - 2 * pad_x, y0, x1, y0 + box_h], radius=int(6 * s), fill=(*theme.panel, 215))
        _text_mid(d, (x1 - tw - pad_x, y0, box_h), corner, f, theme.text)
    return img


def _text_mid(d: ImageDraw.ImageDraw, pos, text, font, fill):
    x, y, box_h = pos
    b = d.textbbox((0, 0), text, font=font)
    d.text((x, y + (box_h - (b[3] - b[1])) / 2 - b[1]), text, font=font, fill=fill)
