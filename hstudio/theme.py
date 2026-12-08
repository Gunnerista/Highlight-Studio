"""Visual theme shared by slides, overlays and the spotlight."""

from __future__ import annotations

from dataclasses import dataclass, field

from .common import hex_rgb


@dataclass
class Theme:
    accent: tuple = (19, 181, 224)
    background: tuple = (14, 15, 18)
    text: tuple = (255, 255, 255)
    muted: tuple = (160, 166, 176)
    panel: tuple = (22, 22, 24)
    heading_font: str = "rajdhani-bold"
    sub_font: str = "rajdhani-semibold"
    body_font: str = "inter"
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict | None) -> "Theme":
        t = cls()
        for k, v in (d or {}).items():
            if k in {"accent", "background", "text", "muted", "panel"}:
                setattr(t, k, hex_rgb(v))
            elif k in {"heading_font", "sub_font", "body_font"}:
                setattr(t, k, str(v))
            else:
                t.extra[k] = v
        return t
