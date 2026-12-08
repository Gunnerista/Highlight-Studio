import shutil

import pytest

from hstudio.common import HStudioError, font_path


@pytest.fixture(scope="session")
def fonts():
    try:
        for k in ("inter", "rajdhani-bold", "rajdhani-semibold"):
            font_path(k)
    except (HStudioError, OSError) as e:
        pytest.skip(f"fonts unavailable (offline?): {e}")


@pytest.fixture(scope="session")
def ffmpeg():
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
