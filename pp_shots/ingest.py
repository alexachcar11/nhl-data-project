"""Download MoneyPuck shot files and store the columns this study needs.

Completed seasons are kept after the first download. The newest season is
fetched again on every run, because MoneyPuck updates it nightly.

Shot data courtesy of MoneyPuck.com. Free for non-commercial use; credit them
wherever the numbers are shown.
"""

from __future__ import annotations

import csv
import io
import sqlite3
import sys
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from pp_shots.zones import power_play_strength, zone_for

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "shots.sqlite"

# MoneyPuck's `season` column is the year the season starts.
# 2023–24, 2024–25, and 2025–26 are complete. 2026–27 is in progress.
DEFAULT_SEASONS = (2023, 2024, 2025, 2026)

SOURCES = {
    2023: "https://peter-tanner.com/moneypuck/downloads/shots_2023.zip",
    2024: "https://peter-tanner.com/moneypuck/downloads/shots_2024.zip",
    2025: "https://peter-tanner.com/moneypuck/downloads/shots_2025.zip",
    2026: "https://moneypuck.com/moneypuck/playerData/shots/shots_2026.zip",
}

COLUMN_CANDIDATES = {
    "season": ("season",),
    "is_playoff": ("isPlayoffGame",),
    "game_id": ("game_id",),
    "team": ("team",),
    "is_home": ("isHomeTeam",),
    "goal": ("goal",),
    "event": ("event",),
    "shot_type": ("shotType",),
    "x": ("xCordAdjusted", "arenaAdjustedXCord"),
    "y": ("yCordAdjusted", "arenaAdjustedYCord"),
    "xg": ("xGoal", "shotGoalProbability"),
    "shot_on_empty": ("shotOnEmptyNet",),
    "home_empty": ("homeEmptyNet",),
    "away_empty": ("awayEmptyNet",),
    "home_skaters": ("homeSkatersOnIce",),
    "away_skaters": ("awaySkatersOnIce",),
    "team_code": ("teamCode",),
    "home_code": ("homeTeamCode",),
    "away_code": ("awayTeamCode",),
}

REQUIRED = (
    "season",
    "is_playoff",
    "team",
    "goal",
    "shot_type",
    "x",
    "y",
    "xg",
    "shot_on_empty",
    "home_empty",
    "away_empty",
    "home_skaters",
    "away_skaters",
)

SHOT_EVENTS = {"SHOT", "GOAL", "MISS"}
INSERT_SQL = """
INSERT INTO shots (
    season, game_id, team_code, goal, shot_type, x, y, xg,
    is_power_play, strength, zone, shooting_skaters, defending_skaters
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def download(season: int, refresh: bool) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    destination = RAW_DIR / f"shots_{season}.zip"
    if destination.exists() and not refresh:
        print(f"{season}: using {destination.name}")
        return destination
    url = SOURCES[season]
    print(f"{season}: downloading {url}")
    request = Request(url, headers={"User-Agent": "pp-shot-study/1.0 (non-commercial)"})
    temporary = destination.with_suffix(".zip.partial")
    with urlopen(request, timeout=180) as response, temporary.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            handle.write(chunk)
    temporary.replace(destination)
    print(f"{season}: saved {destination.name} ({destination.stat().st_size / 1_000_000:.1f} MB)")
    return destination


def resolve_columns(fieldnames: list[str]) -> dict[str, str]:
    available = set(fieldnames)
    resolved: dict[str, str] = {}
    for key, candidates in COLUMN_CANDIDATES.items():
        for candidate in candidates:
            if candidate in available:
                resolved[key] = candidate
                break
    missing = [key for key in REQUIRED if key not in resolved]
    if missing:
        raise SystemExit(f"Shot file is missing columns for: {', '.join(missing)}")
    return resolved


def side_of_shot(row: dict[str, str], columns: dict[str, str]) -> str:
    team = (row.get(columns["team"]) or "").strip().upper()
    if team in {"HOME", "AWAY"}:
        return team
    if "is_home" in columns:
        flag = (row.get(columns["is_home"]) or "").strip().lower()
        if flag in {"1", "true", "home"}:
            return "HOME"
        if flag in {"0", "false", "away"}:
            return "AWAY"
    return team


def shooting_club(row: dict[str, str], columns: dict[str, str], side: str) -> str:
    if "team_code" in columns:
        code = (row.get(columns["team_code"]) or "").strip().upper()
        if code and code not in {"HOME", "AWAY"}:
            return code
    key = "home_code" if side == "HOME" else "away_code"
    if key in columns:
        return (row.get(columns[key]) or "").strip().upper()
    return ""


def as_int(value: str | None) -> int:
    if value is None or value == "":
        return 0
    return int(float(value))


def as_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def load_zip(connection: sqlite3.Connection, path: Path) -> tuple[int, int]:
    kept = 0
    power_plays = 0
    with zipfile.ZipFile(path) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not names:
            raise SystemExit(f"{path.name} does not contain a CSV")
        with archive.open(names[0]) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            reader = csv.DictReader(text)
            if reader.fieldnames is None:
                raise SystemExit(f"{path.name} has no header")
            columns = resolve_columns(list(reader.fieldnames))
            batch: list[tuple] = []
            for row in reader:
                event = (row.get(columns["event"]) or "SHOT").strip().upper() if "event" in columns else "SHOT"
                if event not in SHOT_EVENTS:
                    continue
                if as_int(row.get(columns["is_playoff"])):
                    continue
                x = as_float(row.get(columns["x"]))
                y = as_float(row.get(columns["y"]))
                if x is None or y is None:
                    continue
                team = side_of_shot(row, columns)
                home_skaters = as_int(row.get(columns["home_skaters"]))
                away_skaters = as_int(row.get(columns["away_skaters"]))
                strength = power_play_strength(
                    team,
                    home_skaters,
                    away_skaters,
                    as_int(row.get(columns["shot_on_empty"])),
                    as_int(row.get(columns["home_empty"])),
                    as_int(row.get(columns["away_empty"])),
                )
                shooting, defending = (home_skaters, away_skaters) if team == "HOME" else (away_skaters, home_skaters)
                shot_type = (row.get(columns["shot_type"]) or "").strip().upper() or "UNKNOWN"
                goal = 1 if as_int(row.get(columns["goal"])) or event == "GOAL" else 0
                batch.append(
                    (
                        as_int(row.get(columns["season"])),
                        as_int(row.get(columns["game_id"])) if "game_id" in columns else None,
                        shooting_club(row, columns, team),
                        goal,
                        shot_type,
                        x,
                        y,
                        as_float(row.get(columns["xg"])),
                        1 if strength else 0,
                        strength,
                        zone_for(x, y),
                        shooting,
                        defending,
                    )
                )
                kept += 1
                power_plays += 1 if strength else 0
                if len(batch) >= 5000:
                    connection.executemany(INSERT_SQL, batch)
                    batch.clear()
            if batch:
                connection.executemany(INSERT_SQL, batch)
    return kept, power_plays


def create_database() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    for extra in ("", "-wal", "-shm"):
        leftover = Path(str(DB_PATH) + extra)
        if leftover.exists():
            leftover.unlink()
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute(
        """
        CREATE TABLE shots (
            season INTEGER NOT NULL,
            game_id INTEGER,
            team_code TEXT,
            goal INTEGER NOT NULL,
            shot_type TEXT NOT NULL,
            x REAL NOT NULL,
            y REAL NOT NULL,
            xg REAL,
            is_power_play INTEGER NOT NULL,
            strength TEXT,
            zone TEXT NOT NULL,
            shooting_skaters INTEGER,
            defending_skaters INTEGER
        )
        """
    )
    return connection


def ingest(seasons: tuple[int, ...] = DEFAULT_SEASONS) -> None:
    newest = max(seasons)
    paths = [download(season, refresh=season == newest) for season in seasons]
    connection = create_database()
    try:
        for path in paths:
            kept, power_plays = load_zip(connection, path)
            connection.commit()
            print(f"{path.name}: {kept:,} regular-season shots, {power_plays:,} power-play shots")
        connection.execute(
            "CREATE INDEX idx_pp ON shots (is_power_play, season, strength, team_code)"
        )
        connection.commit()
        print("power-play shots by strength:")
        for strength, count, scoring in connection.execute(
            """
            SELECT strength, COUNT(*), ROUND(AVG(goal), 3)
            FROM shots
            WHERE is_power_play = 1
            GROUP BY strength
            ORDER BY COUNT(*) DESC
            """
        ):
            print(f"  {strength}: {count:,} shots, shooting {scoring:.1%}")
        x_min, x_max, x_avg = connection.execute(
            "SELECT MIN(x), MAX(x), AVG(x) FROM shots WHERE is_power_play = 1"
        ).fetchone()
        print(f"power-play x coordinates: min {x_min:.1f}, avg {x_avg:.1f}, max {x_max:.1f}")
    finally:
        connection.close()
    print(f"wrote {DB_PATH}")


def main() -> None:
    requested = tuple(int(arg) for arg in sys.argv[1:]) or DEFAULT_SEASONS
    unknown = [season for season in requested if season not in SOURCES]
    if unknown:
        raise SystemExit(f"No download URL for season(s): {', '.join(map(str, unknown))}")
    ingest(requested)


if __name__ == "__main__":
    main()
