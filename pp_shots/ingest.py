"""Download MoneyPuck shot files and store the columns this study needs.

Completed seasons stay on disk after the first download. The current season is
checked against MoneyPuck's nightly file and reloaded when that file is newer.

Shot data courtesy of MoneyPuck.com. Free for non-commercial use; credit them
wherever the numbers are shown.
"""

from __future__ import annotations

import csv
import io
import sqlite3
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from pp_shots.catalog import (
    USER_AGENT,
    current_season_start,
    default_seasons,
    first_available_url,
    remote_modified,
    schedule_game_dates,
)
from pp_shots.zones import power_play_strength, zone_for

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "shots.sqlite"

COLUMN_CANDIDATES = {
    "season": ("season",),
    "is_playoff": ("isPlayoffGame",),
    "game_id": ("game_id",),
    "game_date": ("gameDate", "game_date", "gameDateTime"),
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
    "shooter_id": ("shooterPlayerId",),
    "shooter_name": ("shooterName",),
    "shooter_hand": ("shooterLeftRight", "shooterHand", "shooterHandedness"),
    "shooter_position": ("playerPositionThatDidEvent", "shooterPosition", "playerPosition"),
    "shot_rebound": ("shotRebound",),
    "shot_rush": ("shotRush",),
    "time_since_last_event": ("timeSinceLastEvent",),
    "last_event_category": ("lastEventCategory",),
    "last_event_shot": ("lastEventShot",),
    "period": ("period",),
    "period_time": ("time",),
    "time_remaining": ("timeRemaining", "timeLeft"),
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
    season, game_id, game_date, team_code, opponent_code, shooter_id, shooter_name, shooter_hand, shooter_position,
    goal, shot_type, x, y, xg,
    is_power_play, strength, zone, shooting_skaters, defending_skaters,
    shot_rebound, shot_rush, time_since_last_event, last_event_category, last_event_shot,
    period, period_time, time_remaining, sequence_bucket, timing_bucket,
    shot_key, first_seen_at, last_seen_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(shot_key) DO UPDATE SET
    game_date = excluded.game_date,
    team_code = excluded.team_code,
    opponent_code = excluded.opponent_code,
    shooter_name = excluded.shooter_name,
    shooter_hand = excluded.shooter_hand,
    shooter_position = excluded.shooter_position,
    goal = excluded.goal,
    shot_type = excluded.shot_type,
    x = excluded.x,
    y = excluded.y,
    xg = excluded.xg,
    is_power_play = excluded.is_power_play,
    strength = excluded.strength,
    zone = excluded.zone,
    shooting_skaters = excluded.shooting_skaters,
    defending_skaters = excluded.defending_skaters,
    shot_rebound = excluded.shot_rebound,
    shot_rush = excluded.shot_rush,
    time_since_last_event = excluded.time_since_last_event,
    last_event_category = excluded.last_event_category,
    last_event_shot = excluded.last_event_shot,
    period = excluded.period,
    period_time = excluded.period_time,
    time_remaining = excluded.time_remaining,
    sequence_bucket = excluded.sequence_bucket,
    timing_bucket = excluded.timing_bucket,
    last_seen_at = excluded.last_seen_at
"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS shots (
    season INTEGER NOT NULL,
    game_id INTEGER,
    game_date TEXT,
    team_code TEXT,
    opponent_code TEXT,
    shooter_id INTEGER,
    shooter_name TEXT,
    shooter_hand TEXT,
    shooter_position TEXT,
    goal INTEGER NOT NULL,
    shot_type TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    xg REAL,
    is_power_play INTEGER NOT NULL,
    strength TEXT,
    zone TEXT NOT NULL,
    shooting_skaters INTEGER,
    defending_skaters INTEGER,
    shot_rebound INTEGER,
    shot_rush INTEGER,
    time_since_last_event REAL,
    last_event_category TEXT,
    last_event_shot INTEGER,
    period INTEGER,
    period_time REAL,
    time_remaining REAL,
    sequence_bucket TEXT,
    timing_bucket TEXT,
    shot_key TEXT,
    first_seen_at TEXT,
    last_seen_at TEXT
);
CREATE TABLE IF NOT EXISTS ingest_meta (
    season INTEGER PRIMARY KEY,
    source_url TEXT,
    loaded_at TEXT NOT NULL,
    remote_modified TEXT
);
CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS game_dates (
    season INTEGER NOT NULL,
    game_id INTEGER NOT NULL,
    game_date TEXT NOT NULL,
    PRIMARY KEY (season, game_id)
);
CREATE INDEX IF NOT EXISTS idx_pp ON shots (is_power_play, season, strength, team_code);
CREATE INDEX IF NOT EXISTS idx_pp_shooter ON shots (is_power_play, season, shooter_id);
CREATE INDEX IF NOT EXISTS idx_pp_pk ON shots (is_power_play, season, strength, opponent_code);
"""


def download(season: int, refresh: bool) -> tuple[Path, str]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    destination = RAW_DIR / f"shots_{season}.zip"
    url = first_available_url(season)
    if destination.exists() and not refresh:
        print(f"{season}: using {destination.name}")
        return destination, url
    print(f"{season}: downloading {url}")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    temporary = destination.with_suffix(".zip.partial")
    with urlopen(request, timeout=180) as response, temporary.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            handle.write(chunk)
    temporary.replace(destination)
    print(f"{season}: saved {destination.name} ({destination.stat().st_size / 1_000_000:.1f} MB)")
    return destination, url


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
        raise RuntimeError(f"Shot file is missing columns for: {', '.join(missing)}")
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


def opponent_club(row: dict[str, str], columns: dict[str, str], side: str) -> str:
    """Defending club: the other side of a home/away shot."""
    key = "away_code" if side == "HOME" else "home_code"
    if key in columns:
        code = (row.get(columns[key]) or "").strip().upper()
        if code and code not in {"HOME", "AWAY"}:
            return code
    shooter = shooting_club(row, columns, side)
    home = (row.get(columns["home_code"]) or "").strip().upper() if "home_code" in columns else ""
    away = (row.get(columns["away_code"]) or "").strip().upper() if "away_code" in columns else ""
    if shooter and shooter == home:
        return away
    if shooter and shooter == away:
        return home
    return ""


def as_int(value: str | None) -> int:
    if value is None or value == "":
        return 0
    return int(float(value))


def as_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def normalize_game_date(value: str | None) -> str | None:
    """MoneyPuck gameDate is usually YYYYMMDD; store ISO dates for range filters."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    digits = "".join(character for character in text if character.isdigit())
    if len(digits) >= 8:
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    return None


def normalize_hand(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    token = str(value).strip().upper()
    if token in {"L", "LEFT"}:
        return "L"
    if token in {"R", "RIGHT"}:
        return "R"
    return None


def optional_int(row: dict[str, str], columns: dict[str, str], key: str) -> int | None:
    if key not in columns:
        return None
    raw = row.get(columns[key])
    if raw is None or raw == "":
        return None
    return as_int(raw)


def optional_float(row: dict[str, str], columns: dict[str, str], key: str) -> float | None:
    if key not in columns:
        return None
    return as_float(row.get(columns[key]))


def optional_text(row: dict[str, str], columns: dict[str, str], key: str) -> str | None:
    if key not in columns:
        return None
    text = (row.get(columns[key]) or "").strip()
    return text or None


def truthy_flag(value: int | None) -> bool:
    return bool(value)


def make_shot_key(
    season: int | None,
    game_id: int | None,
    period: int | None,
    period_time: float | None,
    shooter_id: int | None,
    x: float,
    y: float,
    shot_type: str,
    goal: int,
) -> str:
    """Stable identity for a MoneyPuck unblocked shot. Used to upsert instead of replacing a season."""
    clock = "" if period_time is None else f"{period_time:.3f}"
    return "|".join(
        (
            str(season or ""),
            str(game_id or ""),
            str(period or ""),
            clock,
            str(shooter_id or ""),
            f"{x:.2f}",
            f"{y:.2f}",
            shot_type or "",
            str(goal),
        )
    )


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_state(connection: sqlite3.Connection, key: str) -> str | None:
    row = connection.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_state(connection: sqlite3.Connection, key: str, value: str | None) -> None:
    if value is None:
        connection.execute("DELETE FROM app_state WHERE key = ?", (key,))
        return
    connection.execute(
        """
        INSERT INTO app_state (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )


def classify_sequence(
    rebound: int | None,
    rush: int | None,
    last_event: str | None,
    gap: float | None,
) -> str:
    """Bucket unblocked shots by how the look developed.

    Priority (MoneyPuck flags first, then a simple last-event fallback):
    1. rebound — shotRebound is 1
    2. rush — shotRush is 1 and the shot is not already a rebound
    3. set — everything else, including faceoffs/passes with a pause to set up
    """
    if truthy_flag(rebound):
        return "rebound"
    if truthy_flag(rush):
        return "rush"
    category = (last_event or "").upper()
    # After a stoppage or a completed pass with time to organize, treat as set play.
    if category in {"FAC", "FACEOFF", "STOP"} and (gap is None or gap >= 3):
        return "set"
    return "set"


def classify_timing(period_time: float | None, time_remaining: float | None) -> str | None:
    """Early vs late in the period. Periods are 20 minutes; OT is ignored as late if clock is short.

    Prefer elapsed `time` (seconds into the period). Fall back to time remaining.
    """
    elapsed = period_time
    if elapsed is None and time_remaining is not None:
        elapsed = 1200.0 - time_remaining
    if elapsed is None:
        return None
    return "early" if elapsed < 600 else "late"


def load_zip(connection: sqlite3.Connection, path: Path, seen_at: str) -> tuple[int, int, int]:
    kept = 0
    power_plays = 0
    inserted = 0
    with zipfile.ZipFile(path) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not names:
            raise RuntimeError(f"{path.name} does not contain a CSV")
        with archive.open(names[0]) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            reader = csv.DictReader(text)
            if reader.fieldnames is None:
                raise RuntimeError(f"{path.name} has no header")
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
                shooter_raw = row.get(columns["shooter_id"]) if "shooter_id" in columns else None
                shooter_id = as_int(shooter_raw) if shooter_raw not in (None, "") else None
                shooter_name = (
                    (row.get(columns["shooter_name"]) or "").strip() if "shooter_name" in columns else ""
                )
                shooter_hand = (
                    normalize_hand(row.get(columns["shooter_hand"])) if "shooter_hand" in columns else None
                )
                shooter_position = None
                if "shooter_position" in columns:
                    raw_pos = (row.get(columns["shooter_position"]) or "").strip().upper()
                    shooter_position = raw_pos or None
                rebound = optional_int(row, columns, "shot_rebound")
                rush = optional_int(row, columns, "shot_rush")
                gap = optional_float(row, columns, "time_since_last_event")
                last_event = optional_text(row, columns, "last_event_category")
                last_shot = optional_int(row, columns, "last_event_shot")
                period = optional_int(row, columns, "period")
                period_time = optional_float(row, columns, "period_time")
                remaining = optional_float(row, columns, "time_remaining")
                season = as_int(row.get(columns["season"]))
                game_id = as_int(row.get(columns["game_id"])) if "game_id" in columns else None
                game_date = normalize_game_date(optional_text(row, columns, "game_date"))
                key = make_shot_key(season, game_id, period, period_time, shooter_id, x, y, shot_type, goal)
                batch.append(
                    (
                        season,
                        game_id,
                        game_date,
                        shooting_club(row, columns, team),
                        opponent_club(row, columns, team),
                        shooter_id,
                        shooter_name or None,
                        shooter_hand,
                        shooter_position,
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
                        rebound,
                        rush,
                        gap,
                        last_event,
                        last_shot,
                        period,
                        period_time,
                        remaining,
                        classify_sequence(rebound, rush, last_event, gap),
                        classify_timing(period_time, remaining),
                        key,
                        seen_at,
                        seen_at,
                    )
                )
                kept += 1
                power_plays += 1 if strength else 0
                if len(batch) >= 5000:
                    inserted += _upsert_batch(connection, batch)
                    batch.clear()
            if batch:
                inserted += _upsert_batch(connection, batch)
    return kept, power_plays, inserted


def _upsert_batch(connection: sqlite3.Connection, batch: list[tuple]) -> int:
    """Insert new keys; updates do not count as new for highlights."""
    keys = [row[-3] for row in batch]
    existing = set()
    for offset in range(0, len(keys), 500):
        chunk = keys[offset : offset + 500]
        placeholders = ", ".join("?" for _ in chunk)
        existing.update(
            row[0]
            for row in connection.execute(
                f"SELECT shot_key FROM shots WHERE shot_key IN ({placeholders})",
                chunk,
            )
        )
    connection.executemany(INSERT_SQL, batch)
    return sum(1 for key in keys if key not in existing)


def connect_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    existing = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'shots'"
    ).fetchone()
    if existing:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
        needed = {"shooter_id", "shooter_hand", "shot_rebound", "sequence_bucket", "opponent_code"}
        if not needed.issubset(columns):
            print("Rebuilding the shot table so it can store handedness, sequence, and defending teams.")
            connection.execute("DROP TABLE shots")
            connection.execute("DELETE FROM ingest_meta")
            connection.commit()
    connection.executescript(SCHEMA)
    _migrate_shot_identity(connection)
    _migrate_game_date(connection)
    return connection


def _migrate_game_date(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
    if "game_date" not in columns:
        connection.execute("ALTER TABLE shots ADD COLUMN game_date TEXT")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_shots_game_date ON shots (game_date)")
    connection.commit()


def fill_game_dates(connection: sqlite3.Connection, seasons: tuple[int, ...]) -> None:
    """Attach NHL schedule dates to shots. MoneyPuck files do not include gameDate."""
    _migrate_game_date(connection)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS game_dates (
            season INTEGER NOT NULL,
            game_id INTEGER NOT NULL,
            game_date TEXT NOT NULL,
            PRIMARY KEY (season, game_id)
        )
        """
    )
    for season in seasons:
        missing = connection.execute(
            """
            SELECT COUNT(*) FROM shots
            WHERE season = ? AND (game_date IS NULL OR game_date = '')
            """,
            (season,),
        ).fetchone()[0]
        stored = connection.execute(
            "SELECT COUNT(*) FROM game_dates WHERE season = ?",
            (season,),
        ).fetchone()[0]
        if missing == 0 and stored:
            continue
        print(f"{season}: fetching NHL schedule dates")
        mapping = schedule_game_dates(season)
        if not mapping:
            print(f"{season}: no schedule dates returned")
            continue
        connection.executemany(
            """
            INSERT INTO game_dates (season, game_id, game_date)
            VALUES (?, ?, ?)
            ON CONFLICT(season, game_id) DO UPDATE SET game_date = excluded.game_date
            """,
            [(season, game_id, game_date) for game_id, game_date in mapping.items()],
        )
        connection.execute(
            """
            UPDATE shots
            SET game_date = (
                SELECT game_date FROM game_dates
                WHERE game_dates.season = shots.season AND game_dates.game_id = shots.game_id
            )
            WHERE season = ? AND (game_date IS NULL OR game_date = '')
            """,
            (season,),
        )
        dated = connection.execute(
            "SELECT COUNT(*) FROM shots WHERE season = ? AND game_date IS NOT NULL AND game_date != ''",
            (season,),
        ).fetchone()[0]
        print(f"{season}: dated {dated:,} shots ({len(mapping):,} scheduled games)")
    connection.commit()


def _migrate_shot_identity(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
    for name, definition in (
        ("shot_key", "TEXT"),
        ("first_seen_at", "TEXT"),
        ("last_seen_at", "TEXT"),
    ):
        if name not in columns:
            connection.execute(f"ALTER TABLE shots ADD COLUMN {name} {definition}")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS app_state (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """
    )
    missing = connection.execute(
        "SELECT COUNT(*) FROM shots WHERE shot_key IS NULL OR shot_key = ''"
    ).fetchone()[0]
    if missing:
        stamp = get_state(connection, "last_refresh_at") or utc_now()
        rows = connection.execute(
            """
            SELECT rowid, season, game_id, period, period_time, shooter_id, x, y, shot_type, goal
            FROM shots
            WHERE shot_key IS NULL OR shot_key = ''
            """
        ).fetchall()
        used: set[str] = {
            row[0]
            for row in connection.execute(
                "SELECT shot_key FROM shots WHERE shot_key IS NOT NULL AND shot_key != ''"
            )
        }
        updates = []
        for row in rows:
            key = make_shot_key(
                row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9]
            )
            if key in used:
                key = f"{key}|{row[0]}"
            used.add(key)
            updates.append((key, stamp, stamp, row[0]))
        connection.executemany(
            "UPDATE shots SET shot_key = ?, first_seen_at = COALESCE(first_seen_at, ?), last_seen_at = ? WHERE rowid = ?",
            updates,
        )
        connection.commit()
        print(f"Backfilled shot keys for {len(updates):,} existing rows.")
        if not get_state(connection, "last_refresh_at"):
            set_state(connection, "last_refresh_at", stamp)
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_shots_key ON shots(shot_key)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_shots_first_seen ON shots (first_seen_at)")
    connection.commit()


def season_loaded(connection: sqlite3.Connection, season: int) -> bool:
    row = connection.execute(
        "SELECT COUNT(*) FROM shots WHERE season = ?",
        (season,),
    ).fetchone()
    return bool(row and row[0])


def stored_remote_modified(connection: sqlite3.Connection, season: int) -> str | None:
    row = connection.execute(
        "SELECT remote_modified FROM ingest_meta WHERE season = ?",
        (season,),
    ).fetchone()
    return row[0] if row else None


def should_refresh_current(connection: sqlite3.Connection, season: int, url: str) -> bool:
    if not season_loaded(connection, season):
        return True
    remote = remote_modified(url)
    stored = stored_remote_modified(connection, season)
    if remote is None:
        zip_path = RAW_DIR / f"shots_{season}.zip"
        if not zip_path.exists():
            return True
        age = datetime.now(timezone.utc).timestamp() - zip_path.stat().st_mtime
        return age > 12 * 3600
    stamp = remote.strftime("%Y-%m-%dT%H:%M:%SZ")
    return stored != stamp


def load_season(connection: sqlite3.Connection, season: int, refresh: bool, seen_at: str) -> int:
    path, url = download(season, refresh=refresh)
    kept, power_plays, inserted = load_zip(connection, path, seen_at)
    remote = remote_modified(url)
    connection.execute(
        """
        INSERT INTO ingest_meta (season, source_url, loaded_at, remote_modified)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(season) DO UPDATE SET
            source_url = excluded.source_url,
            loaded_at = excluded.loaded_at,
            remote_modified = excluded.remote_modified
        """,
        (
            season,
            url,
            seen_at,
            remote.strftime("%Y-%m-%dT%H:%M:%SZ") if remote else None,
        ),
    )
    connection.commit()
    updated = kept - inserted
    print(
        f"{path.name}: {kept:,} regular-season shots ({inserted:,} new, {updated:,} updated), "
        f"{power_plays:,} power-play shots"
    )
    return inserted


def ensure_data(seasons: tuple[int, ...] | None = None) -> tuple[int, ...]:
    requested = seasons or default_seasons()
    current = current_season_start()
    print(f"NHL season start year: {current}. Loading {requested[0]}–{requested[-1]}.")
    connection = connect_db()
    try:
        previous_refresh = get_state(connection, "last_refresh_at")
        seen_at = utc_now()
        new_rows = 0
        for season in requested:
            if season == current:
                url = first_available_url(season)
                if should_refresh_current(connection, season, url):
                    new_rows += load_season(connection, season, refresh=True, seen_at=seen_at)
                else:
                    print(f"{season}: current season is already up to date")
                continue
            if season_loaded(connection, season):
                print(f"{season}: already in the database")
                continue
            new_rows += load_season(connection, season, refresh=False, seen_at=seen_at)
        fill_game_dates(connection, requested)
        if new_rows and previous_refresh:
            set_state(connection, "highlight_since", previous_refresh)
            set_state(connection, "last_refresh_at", seen_at)
            connection.commit()
            print(f"Refresh highlights: {new_rows:,} new shots since {previous_refresh}")
        elif new_rows and not previous_refresh:
            set_state(connection, "last_refresh_at", seen_at)
            set_state(connection, "highlight_since", None)
            connection.commit()
            print(f"Initial load stored {new_rows:,} shots. Later refreshes will highlight only new rows.")
        else:
            print("No new shots; keeping the previous refresh highlights.")
    finally:
        connection.close()
    return requested


def ingest(seasons: tuple[int, ...] | None = None) -> None:
    ensure_data(seasons)
    print(f"wrote {DB_PATH}")


def main() -> None:
    if sys.argv[1:]:
        requested = tuple(int(arg) for arg in sys.argv[1:])
    else:
        requested = default_seasons()
    ingest(requested)


if __name__ == "__main__":
    main()
