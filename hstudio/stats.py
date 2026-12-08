"""Fetch a player's season numbers from TheStatsAPI and turn them into stats-slide tiles.

Security notes
* The API key is read only from the THESTATSAPI_KEY environment variable (or a local .env file
  that you point to). It is never written to disk, logged, or included in error messages.
* IDs are validated before they are placed in a URL, so a crafted value cannot change the path.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .common import HStudioError

API_BASE = "https://api.thestatsapi.com/api"
_ID = {"player": r"pl_[A-Za-z0-9]+", "season": r"sn_[A-Za-z0-9]+", "competition": r"comp_[A-Za-z0-9]+"}


def _check_id(kind: str, value: str | None) -> str | None:
    if value is None:
        return None
    if not re.fullmatch(_ID[kind], value):
        raise HStudioError(f"{kind} id looks wrong: {value!r} (expected {_ID[kind]})")
    return value


def load_env_file(path: str | Path) -> None:
    """Read KEY=VALUE lines into os.environ without overriding existing values. Values are not printed."""
    p = Path(path)
    if not p.is_file():
        raise HStudioError(f".env file not found: {p}")
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _key() -> str:
    key = os.environ.get("THESTATSAPI_KEY", "").strip()
    if not key:
        raise HStudioError("THESTATSAPI_KEY is not set. Export it or pass --env-file path/to/.env")
    return key


def _get(path: str, params: dict | None = None) -> dict:
    import requests  # imported lazily so the rest of the tool works without it

    try:
        r = requests.get(API_BASE + path, params={k: v for k, v in (params or {}).items() if v is not None},
                         headers={"Authorization": f"Bearer {_key()}", "Accept": "application/json"}, timeout=30)
    except requests.RequestException as e:  # message never contains the header
        raise HStudioError(f"TheStatsAPI request failed: {type(e).__name__}") from None
    if r.status_code == 401:
        raise HStudioError("TheStatsAPI rejected the key (401). Check THESTATSAPI_KEY.")
    if r.status_code >= 400:
        raise HStudioError(f"TheStatsAPI error {r.status_code} for {path}")
    return r.json()


def search_players(name: str) -> list[dict]:
    data = _get("/football/players", {"search": name}).get("data") or []
    return [{"id": p.get("id"), "name": p.get("name"), "team": (p.get("team") or {}).get("name")
             if isinstance(p.get("team"), dict) else p.get("team"), "position": p.get("position")} for p in data]


def fetch(player_id: str, season_id: str, competition_id: str | None = None) -> dict:
    _check_id("player", player_id)
    _check_id("season", season_id)
    _check_id("competition", competition_id)
    profile = _get(f"/football/players/{player_id}").get("data") or {}
    stats = _get(f"/football/players/{player_id}/stats",
                 {"season_id": season_id, "competition_id": competition_id}).get("data") or {}
    return {"source": "TheStatsAPI", "player_id": player_id, "season_id": season_id,
            "competition_id": competition_id, "profile": profile, "stats": stats}


# Tiles chosen per position group. Each entry: (label, dotted path, formatter)
_PCT = lambda v: f"{round(float(v))}%"  # noqa: E731
_INT = lambda v: f"{int(v)}"  # noqa: E731
_ONE = lambda v: f"{float(v):.1f}"  # noqa: E731
_TWO = lambda v: f"{float(v):.2f}"  # noqa: E731
TILES = {
    "F": [("Apps", "appearances", _INT), ("Minutes", "minutes_played", _INT), ("Goals", "scoring.goals", _INT),
          ("Assists", "scoring.assists", _INT), ("xG", "scoring.expected_goals", _TWO),
          ("Shots on target", "shooting.shots_on_target", _INT), ("Dribbles won", "duels.successful_dribbles", _INT),
          ("Rating", "rating", _TWO)],
    "M": [("Apps", "appearances", _INT), ("Minutes", "minutes_played", _INT), ("Goals", "scoring.goals", _INT),
          ("Assists", "scoring.assists", _INT), ("Key passes", "passing.key_passes", _INT),
          ("Pass accuracy", "passing.pass_accuracy", _PCT), ("Duels won", "duels.total_duels_won_percentage", _PCT),
          ("Rating", "rating", _TWO)],
    "D": [("Apps", "appearances", _INT), ("Minutes", "minutes_played", _INT), ("Tackles", "defending.tackles", _INT),
          ("Interceptions", "defending.interceptions", _INT), ("Aerials won", "duels.aerial_duels_won_percentage", _PCT),
          ("Pass accuracy", "passing.pass_accuracy", _PCT), ("Duels won", "duels.total_duels_won_percentage", _PCT),
          ("Rating", "rating", _TWO)],
}


def _dig(d: dict, path: str):
    for part in path.split("."):
        if not isinstance(d, dict) or d.get(part) is None:
            return None
        d = d[part]
    return d


def to_tiles(bundle: dict, position: str | None = None, limit: int = 8) -> list[dict]:
    st = bundle.get("stats") or {}
    pos = (position or st.get("position") or "F")[:1].upper()
    pos = "D" if pos == "G" else pos
    tiles = []
    for label, path, fmt in TILES.get(pos, TILES["F"]):
        v = _dig(st, path)
        if v is None:
            continue
        try:
            tiles.append({"label": label, "value": fmt(v)})
        except (TypeError, ValueError):
            continue
    return tiles[:limit]


def save_bundle(bundle: dict, out: str | Path) -> Path:
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    return p
