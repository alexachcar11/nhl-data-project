"""Replay upsert + highlight behavior on a copy of the local SQLite file.

Does not change data/shots.sqlite. Run from the project folder:

    python -m pp_shots.verify_refresh
"""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from pp_shots.analyze import DB_PATH, connect
from pp_shots.highlights import with_highlights
from pp_shots.ingest import INSERT_SQL, make_shot_key, utc_now


VIEWS = (
    ("league", "is_power_play = 1 AND strength = '5v4'", []),
    ("types", "is_power_play = 1 AND strength = '5v4'", []),
    ("identity", "is_power_play = 1 AND strength = '5v4'", []),
    ("handedness", "is_power_play = 1 AND strength = '5v4'", []),
    ("sequence", "is_power_play = 1 AND strength = '5v4'", []),
    ("players", "is_power_play = 1 AND strength = '5v4'", []),
    ("regress", "is_power_play = 1 AND strength = '5v4'", []),
    ("pk", "is_power_play = 1 AND strength = '5v4'", []),
    ("compare", "is_power_play = 1 AND strength = '5v4' AND team_code IN ('BOS', 'TOR')", []),
    ("matchup", "is_power_play = 1 AND strength = '5v4' AND team_code = 'BOS' AND opponent_code = 'TOR'", []),
)


def copy_db(source: Path) -> Path:
    if not source.exists():
        raise FileNotFoundError(f"No database at {source}. Start the server once to ingest.")
    handle = tempfile.NamedTemporaryFile(prefix="shots-verify-", suffix=".sqlite", delete=False)
    handle.close()
    dest = Path(handle.name)
    src = sqlite3.connect(source)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest


def counts(connection: sqlite3.Connection) -> tuple[int, int]:
    shots = connection.execute("SELECT COUNT(*) FROM shots").fetchone()[0]
    keys = connection.execute("SELECT COUNT(DISTINCT shot_key) FROM shots").fetchone()[0]
    return int(shots), int(keys)


def reupsert_sample(connection: sqlite3.Connection, seen_at: str) -> int:
    """Write existing rows back through INSERT ... ON CONFLICT. Count must not grow."""
    rows = connection.execute(
        """
        SELECT season, game_id, game_date, team_code, opponent_code, shooter_id, shooter_name, shooter_hand,
               shooter_position, goal, shot_type, x, y, xg, is_power_play, strength, zone,
               shooting_skaters, defending_skaters, shot_rebound, shot_rush, time_since_last_event,
               last_event_category, last_event_shot, period, period_time, time_remaining,
               sequence_bucket, timing_bucket, shot_key
        FROM shots
        WHERE is_power_play = 1
        LIMIT 25
        """
    ).fetchall()
    batch = []
    for row in rows:
        values = list(row[:-1]) + [row[-1], seen_at, seen_at]
        batch.append(tuple(values))
    connection.executemany(INSERT_SQL, batch)
    connection.commit()
    return len(batch)


def insert_fake_game(connection: sqlite3.Connection, seen_at: str) -> None:
    """Three PP goals for Boston vs Toronto in a game_id that should not already exist."""
    season = connection.execute("SELECT MAX(season) FROM shots").fetchone()[0]
    game_id = 9_000_001
    shots = (
        (1, 120.0, 78.0, 5.0, 1, "SNAP", "slot"),
        (1, 185.0, 82.0, -8.0, 1, "WRIST", "net_front"),
        (2, 40.0, 69.0, 22.0, 1, "SLAP", "right_circle"),
        (2, 90.0, 40.0, 15.0, 0, "WRIST", "left_point"),
    )
    batch = []
    for period, clock, x, y, goal, shot_type, zone in shots:
        key = make_shot_key(season, game_id, period, clock, 8470000, x, y, shot_type, goal)
        batch.append(
            (
                season,
                game_id,
                f"{season}-10-15" if season else "2024-10-15",
                "BOS",
                "TOR",
                8470000,
                "Test Bruins",
                "L",
                "C",
                goal,
                shot_type,
                x,
                y,
                0.12 if goal else 0.04,
                1,
                "5v4",
                zone,
                5,
                4,
                0,
                0,
                8.0,
                "FAC",
                0,
                period,
                clock,
                1200 - clock,
                "set",
                "early" if clock < 600 else "late",
                key,
                seen_at,
                seen_at,
            )
        )
    connection.executemany(INSERT_SQL, batch)
    connection.execute(
        "INSERT OR REPLACE INTO app_state (key, value) VALUES ('highlight_since', ?)",
        ("2000-01-01T00:00:00Z",),
    )
    # Only the fake rows should count: set every other PP 5v4 first_seen_at to the since stamp.
    connection.execute(
        """
        UPDATE shots SET first_seen_at = '2000-01-01T00:00:00Z'
        WHERE shot_key NOT IN (SELECT shot_key FROM shots WHERE game_id = ?)
        """,
        (game_id,),
    )
    connection.commit()


def main() -> None:
    dest = copy_db(DB_PATH)
    print(f"Working on a copy: {dest}")
    # Point analyze.connect at the copy for this process.
    import pp_shots.analyze as analyze

    analyze.DB_PATH = dest
    connection = sqlite3.connect(dest)
    connection.row_factory = sqlite3.Row
    try:
        before_shots, before_keys = counts(connection)
        print(f"Before: {before_shots:,} rows, {before_keys:,} keys")
        touched = reupsert_sample(connection, utc_now())
        after_upsert_shots, after_upsert_keys = counts(connection)
        if after_upsert_shots != before_shots or after_upsert_keys != before_keys:
            raise SystemExit(
                f"Upsert grew the table ({after_upsert_shots} rows / {after_upsert_keys} keys). Expected no growth."
            )
        print(f"Re-upserted {touched} existing shots; row count unchanged.")
        insert_fake_game(connection, utc_now())
        after_shots, after_keys = counts(connection)
        added = after_shots - before_shots
        print(f"After fake game: {after_shots:,} rows ({added} new).")
        if added != 4:
            raise SystemExit(f"Expected 4 new shots, got {added}.")
        analyze_connection = connect()
        try:
            for view, where, params in VIEWS:
                payload = with_highlights(analyze_connection, {}, where, params, view)
                titles = [item["title"] for item in payload.get("highlights") or []]
                print(f"\n{view}:")
                if not titles:
                    print("  (no highlights)")
                for title in titles:
                    print(f"  • {title}")
            league = with_highlights(
                analyze_connection, {}, "is_power_play = 1 AND strength = '5v4'", [], "league"
            )
            titles = " ".join(item["title"] for item in league.get("highlights") or [])
            if "Boston scored 3 on the PP" not in titles:
                raise SystemExit(f"League highlights missed the 3-goal game: {titles!r}")
            print("\nChecks passed: upsert is stable, and the fake Bruins 3-goal PP game is highlighted.")
        finally:
            analyze_connection.close()
    finally:
        connection.close()
        dest.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
