"""What changed in SQLite since the last ingest that inserted new shots."""

from __future__ import annotations

import sqlite3

from pp_shots.catalog import team_names
from pp_shots.zones import ZONE_LABELS, pretty_shot_type

SEQUENCE_LABELS = {
    "rebound": "Rebound",
    "rush": "Rush",
    "set": "Set play",
}
HAND_LABELS = {"L": "Left shot", "R": "Right shot"}
OFF_HAND_CIRCLE = {"L": "right_circle", "R": "left_circle"}


def team_name(code: str | None) -> str:
    if not code:
        return "Unknown"
    return team_names().get(code, code)


def refresh_window(connection: sqlite3.Connection) -> dict:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
    since = _state(connection, "highlight_since")
    refreshed_at = _state(connection, "last_refresh_at")
    ready = "first_seen_at" in columns and bool(since)
    new_shots = 0
    new_goals = 0
    if ready:
        row = connection.execute(
            """
            SELECT COUNT(*) AS shots, COALESCE(SUM(goal), 0) AS goals
            FROM shots
            WHERE is_power_play = 1 AND first_seen_at > ?
            """,
            (since,),
        ).fetchone()
        new_shots = int(row["shots"] if row["shots"] is not None else row[0])
        new_goals = int(row["goals"] if hasattr(row, "keys") and "goals" in row.keys() else row[1])
    return {
        "since": since,
        "refreshed_at": refreshed_at,
        "available": bool(ready and new_shots),
        "new_shots": new_shots,
        "new_goals": new_goals,
    }


def with_highlights(
    connection: sqlite3.Connection,
    payload: dict,
    where: str,
    params: list,
    view: str,
    extra_where: str | None = None,
    extra_params: list | None = None,
) -> dict:
    window = refresh_window(connection)
    payload["refresh"] = window
    if not window["available"]:
        payload["highlights"] = []
        payload["highlight_keys"] = []
        return payload
    delta_where = f"{where} AND first_seen_at > ?"
    delta_params = list(params) + [window["since"]]
    if extra_where:
        delta_where = f"{delta_where} AND {extra_where}"
        delta_params.extend(extra_params or [])
    items, keys = _build(connection, view, delta_where, delta_params, window)
    payload["highlights"] = items
    payload["highlight_keys"] = keys
    return payload


def _state(connection: sqlite3.Connection, key: str) -> str | None:
    tables = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    if "app_state" not in tables:
        return None
    row = connection.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    return row["value"] if hasattr(row, "keys") else row[0]


def _item(kicker: str, title: str, detail: str, row_key: str | None = None) -> dict:
    return {"kicker": kicker, "title": title, "detail": detail, "key": row_key}


def _build(
    connection: sqlite3.Connection,
    view: str,
    where: str,
    params: list,
    window: dict,
) -> tuple[list[dict], list[str]]:
    builders = {
        "league": _league,
        "types": _types,
        "identity": _identity,
        "handedness": _handedness,
        "sequence": _sequence,
        "players": _players,
        "regress": _players,
        "compare": _compare,
        "pk": _pk,
        "matchup": _matchup,
    }
    builder = builders.get(view, _league)
    return builder(connection, where, params, window)


def _totals(connection: sqlite3.Connection, where: str, params: list) -> tuple[int, int]:
    row = connection.execute(
        f"SELECT COUNT(*) AS shots, COALESCE(SUM(goal), 0) AS goals FROM shots WHERE {where}",
        params,
    ).fetchone()
    return int(row["shots"]), int(row["goals"])


def _league(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    keys: list[str] = []
    shots, goals = _totals(connection, where, params)
    if not shots:
        return items, keys
    items.append(
        _item(
            "Since last refresh",
            f"{goals} PP goal{'s' if goals != 1 else ''}",
            f"{shots:,} new unblocked power-play shots in this view.",
        )
    )
    for row in connection.execute(
        f"""
        SELECT team_code, game_id,
               COUNT(*) AS shots, COALESCE(SUM(goal), 0) AS goals
        FROM shots
        WHERE {where} AND team_code IS NOT NULL AND team_code != ''
        GROUP BY team_code, game_id
        HAVING SUM(goal) >= 2
        ORDER BY goals DESC, shots DESC
        LIMIT 4
        """,
        params,
    ):
        club = team_name(row["team_code"])
        items.append(
            _item(
                "Latest games",
                f"{club} scored {row['goals']} on the PP",
                f"{row['shots']} unblocked shots in game {row['game_id']}.",
                row["team_code"],
            )
        )
        keys.append(row["team_code"])
    if not keys:
        for row in connection.execute(
            f"""
            SELECT team_code, COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
            FROM shots
            WHERE {where} AND team_code IS NOT NULL AND team_code != ''
            GROUP BY team_code
            HAVING SUM(goal) >= 1
            ORDER BY goals DESC, shots DESC
            LIMIT 3
            """,
            params,
        ):
            club = team_name(row["team_code"])
            items.append(
                _item(
                    "New finishing",
                    f"{club}: {row['goals']} PP goal{'s' if row['goals'] != 1 else ''}",
                    f"On {row['shots']} new unblocked shots.",
                    row["team_code"],
                )
            )
            keys.append(row["team_code"])
    return items[:6], keys


def _types(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    shots, goals = _totals(connection, where, params)
    if not shots:
        return items, keys
    items.append(
        _item("Since last refresh", f"{shots:,} new shots", f"{goals} of them were goals.")
    )
    for row in connection.execute(
        f"""
        SELECT shot_type, zone, COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
        FROM shots
        WHERE {where}
        GROUP BY shot_type, zone
        HAVING SUM(goal) >= 1
        ORDER BY goals DESC, shots DESC
        LIMIT 4
        """,
        params,
    ):
        shot = pretty_shot_type(row["shot_type"])
        zone = ZONE_LABELS.get(row["zone"], row["zone"])
        items.append(
            _item(
                "Type × zone",
                f"{row['goals']} {shot.lower()} goal{'s' if row['goals'] != 1 else ''}",
                f"From the {zone.lower()} on {row['shots']} new shots.",
                f"{row['shot_type']}|{row['zone']}",
            )
        )
        keys.append(f"{row['shot_type']}|{row['zone']}")
    return items, keys


def _identity(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    for row in connection.execute(
        f"""
        SELECT team_code, zone, COUNT(*) AS shots, COALESCE(SUM(goal), 0) AS goals
        FROM shots
        WHERE {where} AND team_code IS NOT NULL AND team_code != ''
        GROUP BY team_code, zone
        ORDER BY shots DESC
        LIMIT 5
        """,
        params,
    ):
        club = team_name(row["team_code"])
        zone = ZONE_LABELS.get(row["zone"], row["zone"])
        items.append(
            _item(
                "New mix",
                f"{club} from the {zone.lower()}",
                f"{row['shots']} new shots, {row['goals']} goals.",
                row["team_code"],
            )
        )
        keys.append(row["team_code"])
    return items[:5], keys


def _handedness(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    for row in connection.execute(
        f"""
        SELECT shooter_hand, zone, COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
        FROM shots
        WHERE {where}
        GROUP BY shooter_hand, zone
        HAVING SUM(goal) >= 1
        ORDER BY goals DESC
        LIMIT 4
        """,
        params,
    ):
        hand = HAND_LABELS.get(row["shooter_hand"] or "", row["shooter_hand"] or "Unknown")
        zone = ZONE_LABELS.get(row["zone"], row["zone"])
        off_hand = OFF_HAND_CIRCLE.get(row["shooter_hand"] or "") == row["zone"]
        kicker = "Off-hand circle" if off_hand else "New by hand"
        items.append(
            _item(
                kicker,
                f"{row['goals']} {hand.lower()} goal{'s' if row['goals'] != 1 else ''}",
                f"{zone} · {row['shots']} new shots.",
                row["shooter_hand"] or "",
            )
        )
        keys.append(row["shooter_hand"] or "")
    return items, keys


def _sequence(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    for row in connection.execute(
        f"""
        SELECT sequence_bucket, COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
        FROM shots
        WHERE {where}
        GROUP BY sequence_bucket
        ORDER BY goals DESC, shots DESC
        """,
        params,
    ):
        label = SEQUENCE_LABELS.get(row["sequence_bucket"], row["sequence_bucket"] or "Unknown")
        items.append(
            _item(
                "New looks",
                f"{row['goals']} {label.lower()} goal{'s' if row['goals'] != 1 else ''}",
                f"{row['shots']} new unblocked shots.",
                row["sequence_bucket"],
            )
        )
        keys.append(row["sequence_bucket"])
    return items[:4], keys


def _players(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    for row in connection.execute(
        f"""
        SELECT shooter_id, shooter_name, team_code,
               COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
        FROM shots
        WHERE {where} AND shooter_id IS NOT NULL
        GROUP BY shooter_id, shooter_name, team_code
        HAVING SUM(goal) >= 1
        ORDER BY goals DESC, shots DESC
        LIMIT 5
        """,
        params,
    ):
        name = row["shooter_name"] or f"Player {row['shooter_id']}"
        items.append(
            _item(
                "New goals",
                f"{name}: {row['goals']}",
                f"{team_name(row['team_code'])} · {row['shots']} new shots.",
                str(row["shooter_id"]),
            )
        )
        keys.append(str(row["shooter_id"]))
    return items, keys


def _compare(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    for row in connection.execute(
        f"""
        SELECT team_code, COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots,
               COALESCE(SUM(xg), 0) AS xg_sum
        FROM shots
        WHERE {where} AND team_code IS NOT NULL
        GROUP BY team_code
        ORDER BY goals DESC
        """,
        params,
    ):
        gax = (row["goals"] or 0) - (row["xg_sum"] or 0)
        items.append(
            _item(
                "New vs xG",
                f"{team_name(row['team_code'])}: {row['goals']} goals",
                f"{row['shots']} new shots, {gax:+.1f} GAx in the refresh.",
                row["team_code"],
            )
        )
        keys.append(row["team_code"])
    return items, keys


def _pk(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    shots, goals = _totals(connection, where, params)
    if shots:
        items.append(
            _item(
                "Since last refresh",
                f"{goals} goal{'s' if goals != 1 else ''} allowed",
                f"{shots:,} new unblocked shots against in this view.",
            )
        )
    for row in connection.execute(
        f"""
        SELECT opponent_code, game_id,
               COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
        FROM shots
        WHERE {where} AND opponent_code IS NOT NULL AND opponent_code != ''
        GROUP BY opponent_code, game_id
        HAVING SUM(goal) >= 2
        ORDER BY goals DESC
        LIMIT 4
        """,
        params,
    ):
        club = team_name(row["opponent_code"])
        items.append(
            _item(
                "Latest games",
                f"{club} allowed {row['goals']} PP goals",
                f"{row['shots']} unblocked shots against in game {row['game_id']}.",
                row["opponent_code"],
            )
        )
        keys.append(row["opponent_code"])
    return items[:6], keys


def _matchup(connection, where, params, window) -> tuple[list[dict], list[str]]:
    items, keys = [], []
    shots, goals = _totals(connection, where, params)
    if not shots:
        items.append(
            _item(
                "Since last refresh",
                "No new meetings",
                "These two clubs have no new unblocked PP shots against each other.",
            )
        )
        return items, keys
    items.append(
        _item(
            "New meetings",
            f"{goals} goal{'s' if goals != 1 else ''} in this matchup",
            f"{shots} new unblocked shots of this power play against this penalty kill.",
        )
    )
    for row in connection.execute(
        f"""
        SELECT zone, COALESCE(SUM(goal), 0) AS goals, COUNT(*) AS shots
        FROM shots
        WHERE {where}
        GROUP BY zone
        ORDER BY shots DESC
        LIMIT 3
        """,
        params,
    ):
        zone = ZONE_LABELS.get(row["zone"], row["zone"])
        items.append(
            _item(
                "New locations",
                zone,
                f"{row['shots']} shots, {row['goals']} goals.",
                row["zone"],
            )
        )
        keys.append(row["zone"])
    return items, keys
