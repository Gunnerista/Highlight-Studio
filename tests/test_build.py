import subprocess

from hstudio.build import build
from hstudio.common import probe


def test_end_to_end(tmp_path, fonts, ffmpeg):
    src = tmp_path / "m.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    (tmp_path / "p.yaml").write_text(
        "output: out/x.mp4\nsize: [640, 360]\nkeep_clip_audio: true\n"
        "player: {name: Test Player, number: 7}\n"
        "timeline:\n"
        "  - {slide: title, duration: 1}\n"
        "  - {slide: card, title: Clips, duration: 0.5}\n"
        "  - {clip: m.mp4, start: 1, end: 3, tag: test}\n", encoding="utf-8")
    out = build(tmp_path / "p.yaml")
    info = probe(out)
    assert abs(info["duration"] - 3.5) < 0.15
    assert info["width"] == 640 and info["has_audio"]


def test_yaml_cannot_run_code(tmp_path):
    import pytest
    from hstudio.common import HStudioError
    (tmp_path / "p.yaml").write_text("!!python/object/apply:os.system ['echo pwned']\n", encoding="utf-8")
    import yaml
    with pytest.raises(yaml.YAMLError):
        build(tmp_path / "p.yaml")


def test_paths_with_quotes_and_spaces(tmp_path, fonts, ffmpeg):
    d = tmp_path / "O'Neil & Co; x"
    d.mkdir()
    (d / "p.yaml").write_text("output: out/x.mp4\nsize: [320, 180]\nplayer: {name: A}\n"
                              "timeline:\n  - {slide: title, duration: 0.5}\n  - {slide: card, title: B, duration: 0.5}\n",
                              encoding="utf-8")
    out = build(d / "p.yaml")
    assert out.exists() and abs(probe(out)["duration"] - 1.0) < 0.1


def test_remote_inputs_refused(tmp_path, ffmpeg):
    import pytest
    from hstudio.common import HStudioError
    with pytest.raises(HStudioError):
        probe("http://127.0.0.1:9/x.mp4")


def test_output_must_be_mp4(tmp_path):
    import pytest
    from hstudio.common import HStudioError
    (tmp_path / "p.yaml").write_text("output: ../../.bashrc\ntimeline: []\n", encoding="utf-8")
    with pytest.raises(HStudioError):
        build(tmp_path / "p.yaml")
