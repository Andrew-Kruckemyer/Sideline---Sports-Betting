"""Only download published CC BY 4.0 release artifacts; no direct ESPN access."""
import csv
import hashlib
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

BASE_URL = "https://github.com/nflverse/nflverse-data/releases/download"
SCHEDULE_URL = f"{BASE_URL}/schedules/games.csv"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
DEFAULT_DATA = Path(__file__).resolve().parents[2] / "data" / "nflverse"


def data_dir() -> Path:
    return Path(os.getenv("NFL_DATA_DIR", str(DEFAULT_DATA)))


def read_csv(content: str, required: set[str]) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content))
    if not required.issubset(reader.fieldnames or []):
        raise ValueError(f"Dataset is missing columns: {sorted(required - set(reader.fieldnames or []))}")
    rows = list(reader)
    if not rows:
        raise ValueError("Dataset is empty")
    return rows


def download(name: str, url: str, required: set[str]) -> list[dict]:
    root = data_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / name
    metadata_path = root / f"{name}.metadata.json"
    previous = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    headers = {"User-Agent": "Sideline-Portfolio/0.3"}
    if previous.get("etag") and path.exists():
        headers["If-None-Match"] = previous["etag"]
    with httpx.Client(timeout=45, follow_redirects=True) as client:
        response = client.get(url, headers=headers)
        if response.status_code == 304 and path.exists():
            content = path.read_text()
        else:
            response.raise_for_status()
            content = response.text
        rows = read_csv(content, required)
        # Validate before replacing a cached snapshot. Each file has its own metadata.
        temp = path.with_suffix(".tmp")
        temp.write_text(content)
        temp.replace(path)
        metadata = {
            "source": url, "license": LICENSE_URL, "attribution": "nflverse and its credited data providers",
            "sha256": hashlib.sha256(content.encode()).hexdigest(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "etag": response.headers.get("etag", previous.get("etag")),
            "last_modified": response.headers.get("last-modified", previous.get("last_modified")),
        }
        metadata_path.write_text(json.dumps(metadata, indent=2))
    return rows


SCHEDULE_COLUMNS = {"game_id", "season", "game_type", "week", "gameday", "gametime", "away_team", "home_team", "away_score", "home_score"}
STAT_COLUMNS = {"game_id", "team", "attempts", "carries", "passing_epa", "rushing_epa", "passing_cpoe", "sacks_suffered", "passing_interceptions", "fumbles_lost_total"}
INJURY_COLUMNS = {"season", "team", "week", "position", "report_status"}


def schedules(refresh: bool = True) -> list[dict]:
    if refresh:
        return download("games.csv", SCHEDULE_URL, SCHEDULE_COLUMNS)
    return read_csv((data_dir() / "games.csv").read_text(), SCHEDULE_COLUMNS)


def team_stats(seasons: list[int], refresh: bool = True) -> list[dict]:
    def load(season):
        name = f"stats_team_week_{season}.csv"
        path = data_dir() / name
        if path.exists() and (not refresh or season < max(seasons)):
            return read_csv(path.read_text(), STAT_COLUMNS)
        return download(name, f"{BASE_URL}/stats_team/{name}", STAT_COLUMNS)

    # Historical seasons are cached; only the newest season is refreshed repeatedly.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return [row for rows in pool.map(load, seasons) for row in rows]


def injury_reports(seasons: list[int], refresh: bool = True) -> list[dict]:
    """Published weekly reports; statuses are pregame reports, not confirmed starters."""
    def load(season):
        name = f"injuries_{season}.csv"
        path = data_dir() / name
        if path.exists() and (not refresh or season < max(seasons)):
            return read_csv(path.read_text(), INJURY_COLUMNS)
        return download(name, f"{BASE_URL}/injuries/{name}", INJURY_COLUMNS)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [row for rows in pool.map(load, seasons) for row in rows]


ALIASES = {"LA": "LAR", "STL": "LAR", "SD": "LAC", "OAK": "LV", "WAS": "WSH", "AZ": "ARI"}


def canonical(team: str) -> str:
    return ALIASES.get(team, team)
