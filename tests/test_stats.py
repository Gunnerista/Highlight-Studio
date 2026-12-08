import os

import pytest

from hstudio import stats
from hstudio.common import HStudioError

BUNDLE = {"stats": {"position": "F", "appearances": 20, "minutes_played": 1500, "rating": 7.1,
                    "scoring": {"goals": 8, "assists": 2, "expected_goals": 6.4},
                    "shooting": {"shots_on_target": 19}, "duels": {"successful_dribbles": 11}}}


def test_tiles_from_bundle():
    tiles = stats.to_tiles(BUNDLE)
    labels = [t["label"] for t in tiles]
    assert labels[:4] == ["Apps", "Minutes", "Goals", "Assists"]
    assert {"label": "xG", "value": "6.40"} in tiles


@pytest.mark.parametrize("bad", ["pl_1/../../x", "pl_1?x=1", "1234", "pl_"])
def test_bad_ids_rejected(bad):
    with pytest.raises(HStudioError):
        stats.fetch(bad, "sn_1")


def test_missing_key_message(monkeypatch):
    monkeypatch.delenv("THESTATSAPI_KEY", raising=False)
    with pytest.raises(HStudioError, match="THESTATSAPI_KEY is not set"):
        stats._key()


def test_key_never_in_error(monkeypatch):
    secret = "sk_test_DO_NOT_LEAK_123"  # pragma: allowlist secret (fake value)
    monkeypatch.setenv("THESTATSAPI_KEY", secret)

    class Resp:
        status_code = 500

    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    with pytest.raises(HStudioError) as e:
        stats._get("/football/players/pl_1")
    assert secret not in str(e.value)


def test_env_file_does_not_override(tmp_path, monkeypatch):
    monkeypatch.setenv("THESTATSAPI_KEY", "from_env")
    f = tmp_path / ".env"
    f.write_text("THESTATSAPI_KEY=from_file\n")  # pragma: allowlist secret (fake value)
    stats.load_env_file(f)
    assert os.environ["THESTATSAPI_KEY"] == "from_env"  # pragma: allowlist secret (fake value)
