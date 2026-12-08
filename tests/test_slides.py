from hstudio import overlay, slides
from hstudio.theme import Theme

SIZE = (1280, 720)


def test_all_slides_render(fonts):
    t = Theme()
    imgs = [
        slides.title_slide({"name": "Player Name", "number": 9, "position": "Forward"}, SIZE, t),
        slides.stats_slide("Numbers", [{"label": "Goals", "value": 7}] * 6, SIZE, t, "source"),
        slides.text_slide("What he brings", ["one", "two"], SIZE, t),
        slides.card_slide("League", "2025", SIZE, t),
    ]
    for im in imgs:
        assert im.size == SIZE


def test_overlay_is_transparent_outside_boxes(fonts):
    im = overlay.clip_overlay(SIZE, Theme(), tag="vs Team", corner="LEAGUE")
    assert im.mode == "RGBA"
    assert im.getpixel((640, 360))[3] == 0


def test_theme_colour_parsing():
    t = Theme.from_dict({"accent": "#ff0000"})
    assert t.accent == (255, 0, 0)
