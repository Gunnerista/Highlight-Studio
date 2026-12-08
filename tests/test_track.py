import numpy as np

from hstudio import track


def _box(cx, cy, h=100):
    return np.array([cx - 20, cy - h / 2, cx + 20, cy + h / 2], float)


def test_follow_survives_id_switch():
    # Player A walks right; at frame 10 the tracker gives A a new id. Player B stands still.
    tracks = []
    for i in range(20):
        a_id = 1 if i < 10 else 7
        tracks.append([(a_id, _box(100 + 5 * i, 300)), (2, _box(600, 300))])
    path = track.follow(tracks, seed_frame=2, seed_xy=(110, 300))
    xs = [(b[0] + b[2]) / 2 for b in path]
    assert all(x < 300 for x in xs), "must stay on player A, not jump to B"
    assert xs[-1] > xs[0]


def test_follow_drops_when_lost():
    tracks = [[(1, _box(100, 300))]] * 5 + [[]] * 40
    path = track.follow(tracks, seed_frame=0, seed_xy=(100, 300), max_gap=5)
    assert path[0] is not None and path[-1] is None


def test_draw_spotlight_shape(fonts):
    fr = np.zeros((360, 640, 3), np.uint8) + 120
    from hstudio.theme import Theme
    out = track.draw_spotlight(fr, _box(320, 200, 120), Theme(), "9 TEST", 1.0)
    assert out.shape == fr.shape
