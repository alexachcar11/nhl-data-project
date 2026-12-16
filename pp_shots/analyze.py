"""Aggregate power-play shooting percentage and expected goals."""

from __future__ import annotations

import math
import re
import sqlite3
from datetime import date as date_cls
from pathlib import Path

from pp_shots.catalog import team_names
from pp_shots.highlights import with_highlights
from pp_shots.zones import ZONE_LABELS, ZONE_ORDER, pretty_shot_type

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "shots.sqlite"

MIN_ATTEMPTS = 50
MIN_PLAYER = 20
MIN_PRIOR = 30
MIN_HEX = 30
HEX_SIZE = 7.5
LEAGUE_SHOTS_REF = 20000
MIN_QUALIFIED = 3
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

STRENGTH_LABELS = {
    "5v4": "5-on-4",
    "5v3": "5-on-3",
    "4v3": "4-on-3",
    "all": "All power plays",
}

SEQUENCE_ORDER = ("rebound", "rush", "set")
SEQUENCE_LABELS = {
    "rebound": "Rebound",
    "rush": "Rush",
    "set": "Set play",
}
TIMING_ORDER = ("early", "late")
TIMING_LABELS = {
    "early": "Early in period",
    "late": "Late in period",
}

def team_name(code: str | None) -> str:
    if not code:
        return "Unknown"
    return team_names().get(code, code)


def season_label(season: int) -> str:
    return f"{season}–{str(season + 1)[-2:]}"


def connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            "No shot database yet. Starting the server loads it: python -m pp_shots.server"
        )
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def meta(connection: sqlite3.Connection) -> dict:
    seasons = [
        {
            "id": row["season"],
            "label": season_label(row["season"]),
            "shots": row["shots"],
            "power_play": row["power_play"],
            "min_date": row["min_date"],
            "max_date": row["max_date"],
        }
        for row in connection.execute(
            """
            SELECT season,
                   COUNT(*) AS shots,
                   SUM(is_power_play) AS power_play,
                   MIN(game_date) AS min_date,
                   MAX(game_date) AS max_date
            FROM shots
            GROUP BY season
            ORDER BY season
            """
        )
    ]
    strengths = [
        {
            "id": row["strength"],
            "label": STRENGTH_LABELS.get(row["strength"], row["strength"]),
            "shots": row["shots"],
        }
        for row in connection.execute(
            """
            SELECT strength, COUNT(*) AS shots
            FROM shots
            WHERE is_power_play = 1 AND strength IS NOT NULL
            GROUP BY strength
            ORDER BY shots DESC
            """
        )
    ]
    teams = sorted(
        (
            {"id": row["team_code"], "label": team_name(row["team_code"])}
            for row in connection.execute(
                """
                SELECT DISTINCT team_code
                FROM shots
                WHERE is_power_play = 1 AND team_code IS NOT NULL AND team_code != ''
                """
            )
        ),
        key=lambda team: team["label"],
    )
    dated = [row for row in seasons if row.get("min_date") and row.get("max_date")]
    return {
        "seasons": seasons,
        "strengths": strengths,
        "teams": teams,
        "min_attempts": MIN_ATTEMPTS,
        "date_range": {
            "min": min((row["min_date"] for row in dated), default=None),
            "max": max((row["max_date"] for row in dated), default=None),
        },
    }


def _require_opponent_code(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
    if "opponent_code" not in columns:
        raise ValueError("Restart the server to reload shot files with defending teams.")


def parse_iso_date(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if not ISO_DATE.match(text):
        raise ValueError("Dates must be YYYY-MM-DD")
    try:
        date_cls.fromisoformat(text)
    except ValueError as error:
        raise ValueError("Dates must be YYYY-MM-DD") from error
    return text


def _date_bounds(start_date: str | None, end_date: str | None) -> tuple[str | None, str | None]:
    start = parse_iso_date(start_date)
    end = parse_iso_date(end_date)
    if start and end and start > end:
        raise ValueError("Start date must be on or before end date")
    return start, end


def _apply_dates(sql: str, params: list, start_date: str | None, end_date: str | None) -> tuple[str, list]:
    start, end = _date_bounds(start_date, end_date)
    if start:
        sql += " AND game_date IS NOT NULL AND game_date >= ?"
        params.append(start)
    if end:
        sql += " AND game_date IS NOT NULL AND game_date <= ?"
        params.append(end)
    return sql, params


def _filters(
    seasons: list[int],
    strength: str,
    team: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[str, list]:
    if not seasons:
        raise ValueError("Choose at least one season")
    placeholders = ", ".join("?" for _ in seasons)
    sql = f"is_power_play = 1 AND season IN ({placeholders})"
    params: list = list(seasons)
    if strength != "all":
        sql += " AND strength = ?"
        params.append(strength)
    if team and team != "all":
        sql += " AND team_code = ?"
        params.append(team)
    return _apply_dates(sql, params, start_date, end_date)


def _pk_filters(
    seasons: list[int],
    strength: str,
    team: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[str, list]:
    if not seasons:
        raise ValueError("Choose at least one season")
    placeholders = ", ".join("?" for _ in seasons)
    sql = f"is_power_play = 1 AND season IN ({placeholders})"
    params: list = list(seasons)
    if strength != "all":
        sql += " AND strength = ?"
        params.append(strength)
    if team and team != "all":
        sql += " AND opponent_code = ?"
        params.append(team)
    return _apply_dates(sql, params, start_date, end_date)


def relative_min(total_shots: int, floor: int, hard_floor: int = MIN_QUALIFIED) -> int:
    """Scale a full-league sample cutoff down when the current view is smaller.

    Same rule as rink hexes: floor at `hard_floor`, never above the original cutoff.
    """
    if total_shots <= 0:
        return floor
    scaled = floor * min(1.0, total_shots / LEAGUE_SHOTS_REF)
    return max(hard_floor, int(scaled + 0.5))


def _zone_rows(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_ATTEMPTS,
) -> list[dict]:
    by_zone = []
    zone_map = {row["bucket"]: row for row in _grouped(connection, where, params, "zone")}
    for zone in ZONE_ORDER:
        row = zone_map.get(zone)
        if row is None:
            continue
        by_zone.append(
            _rate_row(
                zone,
                ZONE_LABELS[zone],
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                min_attempts=min_attempts,
            )
        )
    return by_zone


def _rate_row(
    key: str,
    label: str,
    attempts: int,
    goals: int,
    xg_sum: float,
    xg_n: int,
    share_of: int | None = None,
    min_attempts: int = MIN_ATTEMPTS,
) -> dict:
    mean_xg = (xg_sum / xg_n) if xg_n else None
    gax = (goals - xg_sum) if xg_n else None
    return {
        "key": key,
        "label": label,
        "attempts": attempts,
        "goals": goals,
        "sh_pct": (goals / attempts) if attempts else None,
        "mean_xg": mean_xg,
        "gax": gax,
        "share": (attempts / share_of) if share_of else None,
        "qualified": attempts >= min_attempts,
    }


def _sort_rates(rows: list[dict]) -> list[dict]:
    def key(row: dict) -> tuple:
        unknown = row["key"] in {"UNKNOWN", "Unknown"}
        percentage = row["sh_pct"] if row["sh_pct"] is not None else -1
        return (1 if unknown else 0, 0 if row["qualified"] else 1, -percentage, -row["attempts"])

    return sorted(rows, key=key)


def _grouped(connection: sqlite3.Connection, where: str, params: list, group: str) -> list[sqlite3.Row]:
    return list(
        connection.execute(
            f"""
            SELECT {group} AS bucket,
                   COUNT(*) AS attempts,
                   SUM(goal) AS goals,
                   COALESCE(SUM(xg), 0) AS xg_sum,
                   SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
            FROM shots
            WHERE {where}
            GROUP BY {group}
            """,
            params,
        )
    )


def hex_bins(connection: sqlite3.Connection, where: str, params: list) -> list[dict]:
    totals: dict[tuple[int, int], list[float]] = {}
    for x, y, goal, xg in connection.execute(
        f"SELECT x, y, goal, xg FROM shots WHERE {where}",
        params,
    ):
        if x < 0 or x > 100 or abs(y) > 42.5:
            continue
        q, r = _axial(x, y, HEX_SIZE)
        cell = totals.get((q, r))
        if cell is None:
            cell = [0, 0, 0.0, 0]
            totals[(q, r)] = cell
        cell[0] += 1
        cell[1] += goal
        if xg is not None:
            cell[2] += xg
            cell[3] += 1
    hexes = []
    for (q, r), (attempts, goals, xg_sum, xg_n) in totals.items():
        hexes.append(
            {
                "corners": [[round(px, 2), round(py, 2)] for px, py in _hex_corners(q, r, HEX_SIZE)],
                "attempts": attempts,
                "goals": goals,
                "sh_pct": goals / attempts,
                "mean_xg": (xg_sum / xg_n) if xg_n else None,
            }
        )
    return hexes


def _axial(x: float, y: float, size: float) -> tuple[int, int]:
    q = (2 / 3 * x) / size
    r = (-1 / 3 * x + math.sqrt(3) / 3 * y) / size
    return _axial_round(q, r)


def _axial_round(q: float, r: float) -> tuple[int, int]:
    s = -q - r
    rq, rr, rs = round(q), round(r), round(s)
    q_diff, r_diff, s_diff = abs(rq - q), abs(rr - r), abs(rs - s)
    if q_diff > r_diff and q_diff > s_diff:
        rq = -rr - rs
    elif r_diff > s_diff:
        rr = -rq - rs
    return int(rq), int(rr)


def _hex_corners(q: int, r: int, size: float) -> list[tuple[float, float]]:
    cx = size * (3 / 2 * q)
    cy = size * (math.sqrt(3) / 2 * q + math.sqrt(3) * r)
    return [
        (
            cx + size * math.cos(math.radians(60 * i)),
            cy + size * math.sin(math.radians(60 * i)),
        )
        for i in range(6)
    ]


def _headline(
    by_type: list[dict],
    by_type_zone: list[dict],
    overall: dict,
    strength: str,
    seasons: list[int],
    team: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    min_attempts: int = MIN_ATTEMPTS,
) -> str:
    span = _season_span(seasons, start_date, end_date)
    strength_name = STRENGTH_LABELS.get(strength, strength)
    club = f"For {team_name(team)}, " if team and team != "all" else ""
    if overall["attempts"] == 0:
        subject = f"for {team_name(team)} " if team and team != "all" else ""
        return f"No {strength_name.lower()} shots {subject}in {span}."
    overall_pct = _pct(overall["sh_pct"])
    qualified_types = [
        row for row in by_type if row["qualified"] and row["key"] not in {"UNKNOWN", ""}
    ]
    qualified_cells = [
        row
        for row in by_type_zone
        if row["qualified"] and row["zone"] != "other" and row["shot_type"] not in {"UNKNOWN", ""}
    ]
    if not qualified_types:
        return (
            f"{span}, {strength_name.lower()}: {overall['attempts']:,} unblocked shots "
            f"scored at {overall_pct}. No shot type has {min_attempts} attempts yet."
        )
    best_type = max(qualified_types, key=lambda row: row["sh_pct"])
    lead = "on" if club else "On"
    sentence = (
        f"{club}{lead} the {strength_name.lower()} in {span}, {best_type['label'].lower()} shots "
        f"score on {_pct(best_type['sh_pct'])} of unblocked attempts "
        f"(n={best_type['attempts']:,}), against the {strength_name.lower()} average of {overall_pct}."
    )
    if qualified_cells:
        best_cell = max(qualified_cells, key=lambda row: row["sh_pct"])
        sentence += (
            f" The highest qualified combination is a {best_cell['shot_label'].lower()} "
            f"from the {best_cell['zone_label'].lower()}, at {_pct(best_cell['sh_pct'])} "
            f"(n={best_cell['attempts']:,}"
        )
        if best_cell["mean_xg"] is not None:
            sentence += f", {best_cell['mean_xg'] * 100:.1f} expected goals per 100 shots"
        sentence += ")."
    sentence += " Blocked shots are not in this file, so these are shots that reached or missed the net."
    return sentence


def _season_span(
    seasons: list[int],
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    ordered = sorted(seasons)
    if len(ordered) == 1:
        span = season_label(ordered[0])
    else:
        span = f"{season_label(ordered[0])} through {season_label(ordered[-1])}"
    if start_date and end_date:
        if start_date == end_date:
            return f"{span}, {start_date}"
        return f"{span}, {start_date} to {end_date}"
    if start_date:
        return f"{span}, from {start_date}"
    if end_date:
        return f"{span}, through {end_date}"
    return span


def _pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.1f}%"


def _overall(connection: sqlite3.Connection, where: str, params: list, key: str, label: str) -> dict:
    row = connection.execute(
        f"""
        SELECT COUNT(*) AS attempts,
               COALESCE(SUM(goal), 0) AS goals,
               COALESCE(SUM(xg), 0) AS xg_sum,
               SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
        FROM shots
        WHERE {where}
        """,
        params,
    ).fetchone()
    return _rate_row(key, label, row["attempts"], row["goals"], row["xg_sum"], row["xg_n"])


def compare(
    seasons: list[int],
    strength: str,
    team_a: str,
    team_b: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Shot maps for two clubs, each in its own attacking end of a full rink."""
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    if not team_a or team_a == "all" or not team_b or team_b == "all":
        raise ValueError("Choose two teams")
    if team_a == team_b:
        raise ValueError("Choose two different teams")
    connection = connect()
    try:
        sides = []
        for code, side in ((team_a, "left"), (team_b, "right")):
            where, params = _filters(seasons, strength, code, start_date, end_date)
            label = team_name(code)
            sides.append(
                {
                    "side": side,
                    "team": code,
                    "label": label,
                    "overall": _overall(connection, where, params, code, label),
                    "hexes": hex_bins(connection, where, params),
                }
            )
        where, params = _filters(seasons, strength, start_date=start_date, end_date=end_date)
        where = f"{where} AND team_code IN (?, ?)"
        params.extend([team_a, team_b])
        payload = {
            "min_hex": MIN_HEX,
            "strength_label": STRENGTH_LABELS[strength],
            "teams": sides,
        }
        return with_highlights(connection, payload, where, params, "compare")
    finally:
        connection.close()


def _team_rates(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_ATTEMPTS,
) -> list[dict]:
    return _sort_rates(
        [
            _rate_row(
                row["bucket"] or "",
                team_name(row["bucket"]),
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                min_attempts=min_attempts,
            )
            for row in _grouped(connection, where, params, "team_code")
        ]
    )


def _type_rates(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_ATTEMPTS,
) -> list[dict]:
    return _sort_rates(
        [
            _rate_row(
                row["bucket"] or "UNKNOWN",
                pretty_shot_type(row["bucket"]),
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                min_attempts=min_attempts,
            )
            for row in _grouped(connection, where, params, "shot_type")
        ]
    )


def _zone_rates(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_ATTEMPTS,
) -> list[dict]:
    by_zone = []
    zone_rows = {row["bucket"]: row for row in _grouped(connection, where, params, "zone")}
    for zone in ZONE_ORDER:
        row = zone_rows.get(zone)
        if row is None:
            continue
        by_zone.append(
            _rate_row(
                zone,
                ZONE_LABELS[zone],
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                min_attempts=min_attempts,
            )
        )
    return by_zone


def summary(
    seasons: list[int],
    strength: str,
    team: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        league_where, league_params = _filters(seasons, strength, start_date=start_date, end_date=end_date)
        where, params = _filters(seasons, strength, team, start_date, end_date)
        league_n = _overall(connection, league_where, league_params, "league", "League")["attempts"]
        overall = _overall(connection, where, params, "all", "All shots")
        min_league = relative_min(league_n, MIN_ATTEMPTS)
        min_view = relative_min(overall["attempts"], MIN_ATTEMPTS)
        by_team = _team_rates(connection, league_where, league_params, min_league)
        by_type = _type_rates(connection, where, params, min_view)
        by_zone = _zone_rates(connection, where, params, min_view)
        by_type_zone = []
        for row in connection.execute(
            f"""
            SELECT shot_type, zone,
                   COUNT(*) AS attempts,
                   SUM(goal) AS goals,
                   COALESCE(SUM(xg), 0) AS xg_sum,
                   SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
            FROM shots
            WHERE {where}
            GROUP BY shot_type, zone
            """,
            params,
        ):
            rate = _rate_row(
                f"{row['shot_type']}|{row['zone']}",
                pretty_shot_type(row["shot_type"]),
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                min_attempts=min_view,
            )
            rate["shot_type"] = row["shot_type"]
            rate["shot_label"] = pretty_shot_type(row["shot_type"])
            rate["zone"] = row["zone"]
            rate["zone_label"] = ZONE_LABELS.get(row["zone"], row["zone"])
            by_type_zone.append(rate)
        payload = {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": min_view,
            "min_hex": MIN_HEX,
            "zones": [{"id": zone, "label": ZONE_LABELS[zone]} for zone in ZONE_ORDER],
            "overall": overall,
            "by_team": by_team,
            "by_type": by_type,
            "by_zone": by_zone,
            "by_type_zone": by_type_zone,
            "hexes": hex_bins(connection, where, params),
            "headline": _headline(
                by_type, by_type_zone, overall, strength, seasons, team, start_date, end_date, min_view
            ),
        }
        with_highlights(connection, payload, where, params, "league")
        types_only = with_highlights(connection, {}, where, params, "types")
        payload["type_highlights"] = types_only.get("highlights") or []
        payload["type_highlight_keys"] = types_only.get("highlight_keys") or []
        return payload
    finally:
        connection.close()


def _sequence_headline(
    by_sequence: list[dict],
    overall: dict,
    strength: str,
    seasons: list[int],
    team: str | None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    span = _season_span(seasons, start_date, end_date)
    strength_name = STRENGTH_LABELS.get(strength, strength)
    club = f"For {team_name(team)}, " if team and team != "all" else ""
    if overall["attempts"] == 0:
        subject = f"for {team_name(team)} " if team and team != "all" else ""
        return f"No {strength_name.lower()} shots {subject}in {span}."
    by_key = {row["key"]: row for row in by_sequence}
    rebound = by_key.get("rebound")
    set_play = by_key.get("set")
    rush = by_key.get("rush")
    if rebound and set_play and rebound["attempts"] and set_play["attempts"]:
        lead = "on" if club else "On"
        sentence = (
            f"{club}{lead} the {strength_name.lower()} in {span}, rebound looks convert at "
            f"{_pct(rebound['sh_pct'])} (n={rebound['attempts']:,}) versus set plays at "
            f"{_pct(set_play['sh_pct'])} (n={set_play['attempts']:,})."
        )
        if rush and rush["attempts"]:
            sentence += f" Rush-ish shots are {_pct(rush['sh_pct'])} on {rush['attempts']:,} attempts."
        sentence += " Blocked shots are not in this file, so these are shots that reached or missed the net."
        return sentence
    return (
        f"{span}, {strength_name.lower()}: {overall['attempts']:,} unblocked shots scored at "
        f"{_pct(overall['sh_pct'])}. Sequence flags are missing or too thin to split rebound vs set play."
    )


def sequence(
    seasons: list[int],
    strength: str,
    team: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
        if "sequence_bucket" not in columns:
            raise ValueError("Restart the server to reload shot files with sequence fields.")
        where, params = _filters(seasons, strength, team, start_date, end_date)
        overall = _overall(connection, where, params, "all", "All shots")
        total = overall["attempts"]
        min_view = relative_min(total, MIN_ATTEMPTS)
        seq_rows = {
            row["bucket"]: row for row in _grouped(connection, where, params, "sequence_bucket")
        }
        by_sequence = []
        for key in SEQUENCE_ORDER:
            row = seq_rows.get(key)
            if row is None:
                continue
            by_sequence.append(
                _rate_row(
                    key,
                    SEQUENCE_LABELS.get(key, key),
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
                    share_of=total,
                    min_attempts=min_view,
                )
            )
        for key, row in seq_rows.items():
            if key in SEQUENCE_ORDER or not key:
                continue
            by_sequence.append(
                _rate_row(
                    key,
                    key,
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
                    share_of=total,
                    min_attempts=min_view,
                )
            )
        by_sequence_zone = []
        for row in connection.execute(
            f"""
            SELECT sequence_bucket, zone,
                   COUNT(*) AS attempts,
                   SUM(goal) AS goals,
                   COALESCE(SUM(xg), 0) AS xg_sum,
                   SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
            FROM shots
            WHERE {where}
            GROUP BY sequence_bucket, zone
            """,
            params,
        ):
            rate = _rate_row(
                f"{row['sequence_bucket']}|{row['zone']}",
                SEQUENCE_LABELS.get(row["sequence_bucket"], row["sequence_bucket"] or ""),
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                share_of=total,
                min_attempts=min_view,
            )
            rate["sequence"] = row["sequence_bucket"]
            rate["sequence_label"] = SEQUENCE_LABELS.get(row["sequence_bucket"], row["sequence_bucket"])
            rate["zone"] = row["zone"]
            rate["zone_label"] = ZONE_LABELS.get(row["zone"], row["zone"])
            by_sequence_zone.append(rate)
        by_timing = []
        if "timing_bucket" in columns:
            timing_rows = {
                row["bucket"]: row for row in _grouped(connection, where, params, "timing_bucket")
            }
            for key in TIMING_ORDER:
                row = timing_rows.get(key)
                if row is None:
                    continue
                by_timing.append(
                    _rate_row(
                        key,
                        TIMING_LABELS[key],
                        row["attempts"],
                        row["goals"],
                        row["xg_sum"],
                        row["xg_n"],
                        share_of=total,
                        min_attempts=min_view,
                    )
                )
        payload = {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": min_view,
            "zones": [{"id": zone, "label": ZONE_LABELS[zone]} for zone in ZONE_ORDER],
            "overall": overall,
            "by_sequence": by_sequence,
            "by_sequence_zone": by_sequence_zone,
            "by_timing": by_timing,
            "headline": _sequence_headline(by_sequence, overall, strength, seasons, team, start_date, end_date),
        }
        return with_highlights(connection, payload, where, params, "sequence")
    finally:
        connection.close()


def _player_groups(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_PLAYER,
) -> list[dict]:
    teams: dict[int, dict[str, int]] = {}
    names: dict[int, str] = {}
    totals: dict[int, list[float]] = {}
    for row in connection.execute(
        f"""
        SELECT shooter_id, shooter_name, team_code,
               COUNT(*) AS attempts,
               SUM(goal) AS goals,
               COALESCE(SUM(xg), 0) AS xg_sum,
               SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
        FROM shots
        WHERE {where} AND shooter_id IS NOT NULL
        GROUP BY shooter_id, shooter_name, team_code
        """,
        params,
    ):
        shooter = int(row["shooter_id"])
        names[shooter] = row["shooter_name"] or names.get(shooter) or f"Player {shooter}"
        club = row["team_code"] or ""
        team_counts = teams.setdefault(shooter, {})
        team_counts[club] = team_counts.get(club, 0) + row["attempts"]
        cell = totals.get(shooter)
        if cell is None:
            cell = [0, 0, 0.0, 0]
            totals[shooter] = cell
        cell[0] += row["attempts"]
        cell[1] += row["goals"] or 0
        cell[2] += row["xg_sum"] or 0
        cell[3] += row["xg_n"] or 0
    rows = []
    for shooter, (attempts, goals, xg_sum, xg_n) in totals.items():
        clubs = sorted(teams.get(shooter, {}).items(), key=lambda item: (-item[1], item[0]))
        codes = [code for code, _ in clubs if code]
        rate = _rate_row(
            str(shooter),
            names[shooter],
            int(attempts),
            int(goals),
            xg_sum,
            int(xg_n),
            min_attempts=min_attempts,
        )
        rate["player_id"] = shooter
        rate["team"] = codes[0] if codes else ""
        rate["team_label"] = " / ".join(team_name(code) for code in codes[:2]) if codes else "—"
        rate["qualified"] = attempts >= min_attempts
        rows.append(rate)
    return rows


def _player_headline(
    rows: list[dict],
    strength: str,
    season: int,
    team: str | None,
    start_date: str | None = None,
    end_date: str | None = None,
    min_attempts: int = MIN_PLAYER,
) -> str:
    strength_name = STRENGTH_LABELS.get(strength, strength)
    span = _season_span([season], start_date, end_date)
    club = f" for {team_name(team)}" if team and team != "all" else ""
    qualified = [row for row in rows if row["qualified"]]
    if not qualified:
        return (
            f"No shooter{club} has {min_attempts} unblocked {strength_name.lower()} shots in {span} yet."
        )
    best = max(qualified, key=lambda row: row["gax"] if row["gax"] is not None else float("-inf"))
    sentence = (
        f"On the {strength_name.lower()} in {span}{club}, {best['label']} is "
        f"{_signed(best['gax'])} goals above expected on {best['attempts']:,} unblocked shots "
        f"({_pct(best['sh_pct'])} shooting)."
    )
    drops = [
        row
        for row in qualified
        if row.get("gax_rate_delta") is not None and row["gax_rate_delta"] < 0
    ]
    if drops:
        worst = min(drops, key=lambda row: row["gax_rate_delta"])
        sentence += (
            f" The steepest drop versus prior seasons is {worst['label']}, "
            f"{_signed(worst['gax_rate_delta'] * 100)} GAx per 100 shots."
        )
    return sentence


def _signed(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.1f}"


def _possessive(name: str) -> str:
    if not name:
        return "This team's"
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _identity_slug(label: str) -> str:
    return label.lower().replace(" ", "-")


def _share_map(rows: list[dict], total: int) -> dict[str, float]:
    if not total:
        return {row["key"]: 0.0 for row in rows}
    return {row["key"]: row["attempts"] / total for row in rows}


def _annotate_shares(rows: list[dict], total: int, league: dict[str, float]) -> list[dict]:
    annotated = []
    for row in rows:
        item = dict(row)
        share = (row["attempts"] / total) if total else None
        league_share = league.get(row["key"], 0.0)
        item["share"] = share
        item["league_share"] = league_share
        item["share_delta"] = (share - league_share) if share is not None else None
        annotated.append(item)
    return annotated


def _primary_row(rows: list[dict], skip: set[str]) -> dict | None:
    usable = [row for row in rows if row["attempts"] and row["key"] not in skip]
    if not usable:
        usable = [row for row in rows if row["attempts"]]
    if not usable:
        return None
    return max(usable, key=lambda row: (row["share"] if row["share"] is not None else -1, row["attempts"]))


def _identity_sentence(
    subject: str,
    strength: str,
    zone_row: dict | None,
    type_row: dict | None,
    overall: dict,
) -> str:
    strength_name = STRENGTH_LABELS.get(strength, strength)
    if not overall["attempts"]:
        return f"{subject} has no unblocked {strength_name.lower()} shots in this sample."
    if zone_row is None or type_row is None:
        return (
            f"{_possessive(subject)} {strength_name.lower()} mix is too thin to label "
            f"({overall['attempts']:,} unblocked shots)."
        )
    zone_slug = _identity_slug(zone_row["label"])
    type_slug = _identity_slug(type_row["label"])
    gax_text = _signed(zone_row["gax"]) if zone_row["gax"] is not None else "n/a"
    return (
        f"{_possessive(subject)} {strength_name.lower()} is a {zone_slug} / {type_slug} unit; "
        f"they take {_pct(zone_row['share'])} of unblocked PP shots from the {zone_row['label'].lower()} "
        f"(league {_pct(zone_row['league_share'])}) and finish {gax_text} GAx there."
    )


def _fingerprint(
    key: str,
    label: str,
    overall: dict,
    zones: list[dict],
    types: list[dict],
    strength: str,
    min_attempts: int,
) -> dict:
    zone_row = _primary_row(zones, {"other", "UNKNOWN", ""})
    type_row = _primary_row(types, {"UNKNOWN", ""})
    row = {
        "key": key,
        "label": label,
        "attempts": overall["attempts"],
        "goals": overall["goals"],
        "sh_pct": overall["sh_pct"],
        "mean_xg": overall["mean_xg"],
        "gax": overall["gax"],
        "qualified": overall["attempts"] >= min_attempts,
        "primary_zone": zone_row["key"] if zone_row else None,
        "primary_zone_label": zone_row["label"] if zone_row else None,
        "zone_share": zone_row["share"] if zone_row else None,
        "zone_league_share": zone_row["league_share"] if zone_row else None,
        "zone_share_delta": zone_row["share_delta"] if zone_row else None,
        "zone_sh_pct": zone_row["sh_pct"] if zone_row else None,
        "zone_gax": zone_row["gax"] if zone_row else None,
        "primary_type": type_row["key"] if type_row else None,
        "primary_type_label": type_row["label"] if type_row else None,
        "type_share": type_row["share"] if type_row else None,
        "type_league_share": type_row["league_share"] if type_row else None,
        "type_share_delta": type_row["share_delta"] if type_row else None,
        "type_sh_pct": type_row["sh_pct"] if type_row else None,
        "type_gax": type_row["gax"] if type_row else None,
        "identity": _identity_sentence(label, strength, zone_row, type_row, overall),
    }
    return row


def identity(
    seasons: list[int],
    strength: str,
    team: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Where clubs shoot from and what they shoot, versus the league mix."""
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        league_where, league_params = _filters(seasons, strength, start_date=start_date, end_date=end_date)
        league_overall = _overall(connection, league_where, league_params, "league", "League")
        league_total = league_overall["attempts"]
        min_league = relative_min(league_total, MIN_ATTEMPTS)
        league_zones = _annotate_shares(
            _zone_rates(connection, league_where, league_params, min_league),
            league_total,
            {},
        )
        league_types = _annotate_shares(
            _type_rates(connection, league_where, league_params, min_league),
            league_total,
            {},
        )
        zone_league = _share_map(league_zones, league_total)
        type_league = _share_map(league_types, league_total)
        for row in league_zones:
            row["league_share"] = zone_league.get(row["key"], 0.0)
            row["share_delta"] = 0.0 if row["share"] is not None else None
        for row in league_types:
            row["league_share"] = type_league.get(row["key"], 0.0)
            row["share_delta"] = 0.0 if row["share"] is not None else None

        by_team = []
        for club in _team_rates(connection, league_where, league_params, min_league):
            if not club["key"]:
                continue
            where, params = _filters(seasons, strength, club["key"], start_date, end_date)
            zones = _annotate_shares(
                _zone_rates(connection, where, params, min_league), club["attempts"], zone_league
            )
            types = _annotate_shares(
                _type_rates(connection, where, params, min_league), club["attempts"], type_league
            )
            by_team.append(
                _fingerprint(club["key"], club["label"], club, zones, types, strength, min_league)
            )
        by_team.sort(
            key=lambda row: (
                0 if row["qualified"] else 1,
                -(row["zone_share_delta"] if row["zone_share_delta"] is not None else float("-inf")),
                -row["attempts"],
            )
        )

        picked = next((row for row in by_team if team != "all" and row["key"] == team), None)
        if picked:
            headline = picked["identity"]
        else:
            zone_row = _primary_row(league_zones, {"other", "UNKNOWN", ""})
            type_row = _primary_row(league_types, {"UNKNOWN", ""})
            strength_name = STRENGTH_LABELS.get(strength, strength)
            if zone_row and type_row and league_overall["attempts"]:
                headline = (
                    f"League {strength_name.lower()} is a {_identity_slug(zone_row['label'])} / "
                    f"{_identity_slug(type_row['label'])} mix; clubs take {_pct(zone_row['share'])} of "
                    f"unblocked PP shots from the {zone_row['label'].lower()} and "
                    f"{_pct(type_row['share'])} are {type_row['label'].lower()}s."
                )
            else:
                headline = _identity_sentence("The league", strength, zone_row, type_row, league_overall)

        payload = {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": min_league,
            "league": {
                "overall": league_overall,
                "by_zone": league_zones,
                "by_type": league_types,
            },
            "by_team": by_team,
            "headline": headline,
        }
        id_where, id_params = (
            _filters(seasons, strength, team, start_date, end_date)
            if team and team != "all"
            else (league_where, league_params)
        )
        return with_highlights(connection, payload, id_where, id_params, "identity")
    finally:
        connection.close()


def players(
    seasons: list[int],
    strength: str,
    team: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
        if "shooter_id" not in columns:
            raise ValueError("Restart the server to reload shot files with shooter names.")
        current_season = max(seasons)
        prior_seasons = [season for season in seasons if season < current_season]
        if not prior_seasons:
            prior_seasons = [
                row["season"]
                for row in connection.execute(
                    "SELECT DISTINCT season FROM shots WHERE season < ? ORDER BY season",
                    (current_season,),
                )
            ]
        current_where, current_params = _filters(
            [current_season], strength, team, start_date, end_date
        )
        prior_where, prior_params = _filters(prior_seasons, strength) if prior_seasons else ("1 = 0", [])
        view_n = _overall(connection, current_where, current_params, "current", "Current")["attempts"]
        min_player = relative_min(view_n, MIN_PLAYER)
        current_rows = _player_groups(connection, current_where, current_params, min_player)
        prior_map = {
            row["player_id"]: row
            for row in (_player_groups(connection, prior_where, prior_params) if prior_seasons else [])
        }
        for row in current_rows:
            prior = prior_map.get(row["player_id"])
            row["prior_attempts"] = prior["attempts"] if prior else 0
            row["prior_sh_pct"] = prior["sh_pct"] if prior else None
            row["prior_gax"] = prior["gax"] if prior else None
            prior_ok = prior is not None and prior["attempts"] >= MIN_PRIOR
            if prior_ok and row["sh_pct"] is not None and prior["sh_pct"] is not None:
                row["sh_pct_delta"] = row["sh_pct"] - prior["sh_pct"]
            else:
                row["sh_pct_delta"] = None
            current_rate = (row["gax"] / row["attempts"]) if row["gax"] is not None and row["attempts"] else None
            prior_rate = (prior["gax"] / prior["attempts"]) if prior_ok and prior["gax"] is not None else None
            row["gax_rate_delta"] = (
                current_rate - prior_rate if current_rate is not None and prior_rate is not None else None
            )
        current_rows.sort(
            key=lambda row: (
                0 if row["qualified"] else 1,
                -(row["gax"] if row["gax"] is not None else float("-inf")),
                -(row["attempts"]),
            )
        )
        payload = {
            "season": current_season,
            "season_label": season_label(current_season),
            "prior_seasons": prior_seasons,
            "prior_label": _season_span(prior_seasons) if prior_seasons else "",
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": min_player,
            "min_prior": MIN_PRIOR,
            "by_player": current_rows,
            "headline": _player_headline(
                current_rows, strength, current_season, team, start_date, end_date, min_player
            ),
        }
        return with_highlights(connection, payload, current_where, current_params, "players")
    finally:
        connection.close()


def _cell_rate(attempts: int, goals: int) -> float | None:
    if not attempts:
        return None
    return goals / attempts


def _type_zone_lookup(
    type_zone: dict[tuple[str, str], tuple[int, int]],
    zones: dict[str, tuple[int, int]],
    overall: tuple[int, int],
    shot_type: str,
    zone: str,
) -> float | None:
    cell = type_zone.get((shot_type or "UNKNOWN", zone or "other"))
    if cell and cell[0] >= MIN_ATTEMPTS:
        return _cell_rate(*cell)
    zone_cell = zones.get(zone or "other")
    if zone_cell and zone_cell[0] >= MIN_PLAYER:
        return _cell_rate(*zone_cell)
    return _cell_rate(*overall)


def _league_type_zone_priors(
    connection: sqlite3.Connection, where: str, params: list
) -> tuple[dict[tuple[str, str], tuple[int, int]], dict[str, tuple[int, int]], tuple[int, int]]:
    type_zone: dict[tuple[str, str], tuple[int, int]] = {}
    zones: dict[str, tuple[int, int]] = {}
    overall_attempts = 0
    overall_goals = 0
    for row in connection.execute(
        f"""
        SELECT shot_type, zone,
               COUNT(*) AS attempts,
               COALESCE(SUM(goal), 0) AS goals
        FROM shots
        WHERE {where}
        GROUP BY shot_type, zone
        """,
        params,
    ):
        shot_type = row["shot_type"] or "UNKNOWN"
        zone = row["zone"] or "other"
        attempts = int(row["attempts"])
        goals = int(row["goals"] or 0)
        type_zone[(shot_type, zone)] = (attempts, goals)
        z_attempts, z_goals = zones.get(zone, (0, 0))
        zones[zone] = (z_attempts + attempts, z_goals + goals)
        overall_attempts += attempts
        overall_goals += goals
    return type_zone, zones, (overall_attempts, overall_goals)


def _current_shooter_mix(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_PLAYER,
) -> list[dict]:
    teams: dict[int, dict[str, int]] = {}
    names: dict[int, str] = {}
    totals: dict[int, list[float]] = {}
    for row in connection.execute(
        f"""
        SELECT shooter_id, shooter_name, team_code, shot_type, zone,
               COUNT(*) AS attempts,
               COALESCE(SUM(goal), 0) AS goals,
               COALESCE(SUM(xg), 0) AS xg_sum,
               SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
        FROM shots
        WHERE {where} AND shooter_id IS NOT NULL
        GROUP BY shooter_id, shooter_name, team_code, shot_type, zone
        """,
        params,
    ):
        shooter = int(row["shooter_id"])
        names[shooter] = row["shooter_name"] or names.get(shooter) or f"Player {shooter}"
        club = row["team_code"] or ""
        team_counts = teams.setdefault(shooter, {})
        team_counts[club] = team_counts.get(club, 0) + row["attempts"]
        cell = totals.get(shooter)
        if cell is None:
            # attempts, goals, xg_sum, xg_n, mix cells
            cell = [0, 0, 0.0, 0, []]
            totals[shooter] = cell
        cell[0] += row["attempts"]
        cell[1] += row["goals"] or 0
        cell[2] += row["xg_sum"] or 0
        cell[3] += row["xg_n"] or 0
        cell[4].append((row["shot_type"] or "UNKNOWN", row["zone"] or "other", int(row["attempts"])))
    rows = []
    for shooter, (attempts, goals, xg_sum, xg_n, mix) in totals.items():
        clubs = sorted(teams.get(shooter, {}).items(), key=lambda item: (-item[1], item[0]))
        codes = [code for code, _ in clubs if code]
        rate = _rate_row(
            str(shooter),
            names[shooter],
            int(attempts),
            int(goals),
            xg_sum,
            int(xg_n),
            min_attempts=min_attempts,
        )
        rate["player_id"] = shooter
        rate["team"] = codes[0] if codes else ""
        rate["team_label"] = " / ".join(team_name(code) for code in codes[:2]) if codes else "—"
        rate["qualified"] = attempts >= min_attempts
        rate["_mix"] = mix
        rows.append(rate)
    return rows


def _regress_headline(
    rows: list[dict],
    strength: str,
    season: int,
    team: str | None,
    mode: str,
    start_date: str | None = None,
    end_date: str | None = None,
    min_attempts: int = MIN_PLAYER,
) -> str:
    strength_name = STRENGTH_LABELS.get(strength, strength)
    span = _season_span([season], start_date, end_date)
    club = f" for {team_name(team)}" if team and team != "all" else ""
    qualified = [row for row in rows if row["qualified"] and row.get("shrunken_residual") is not None]
    if not qualified:
        return (
            f"No shooter{club} has {min_attempts} unblocked {strength_name.lower()} shots in {span} yet."
        )
    hottest = max(qualified, key=lambda row: row["shrunken_residual"])
    coldest = min(qualified, key=lambda row: row["shrunken_residual"])
    if mode == "coldest":
        return (
            f"On the {strength_name.lower()} in {span}{club}, {coldest['label']} is the coldest qualified "
            f"shooter versus type×zone league rates: {coldest['residual']:+.1f} goals on "
            f"{coldest['attempts']:,} unblocked shots ({_pct(coldest['sh_pct'])} vs "
            f"{_pct(coldest['tz_sh_pct'])} mix expected). Hottest: {hottest['label']} "
            f"({hottest['residual']:+.1f})."
        )
    return (
        f"On the {strength_name.lower()} in {span}{club}, {hottest['label']} is the hottest qualified "
        f"shooter versus type×zone league rates: {hottest['residual']:+.1f} goals on "
        f"{hottest['attempts']:,} unblocked shots ({_pct(hottest['sh_pct'])} vs "
        f"{_pct(hottest['tz_sh_pct'])} mix expected). Coldest: {coldest['label']} "
        f"({coldest['residual']:+.1f})."
    )


def regress(
    seasons: list[int],
    strength: str,
    team: str = "all",
    mode: str = "hottest",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    if mode not in {"hottest", "coldest"}:
        raise ValueError("mode must be hottest or coldest")
    connection = connect()
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
        if "shooter_id" not in columns:
            raise ValueError("Restart the server to reload shot files with shooter names.")
        current_season = max(seasons)
        prior_seasons = [season for season in seasons if season < current_season]
        if not prior_seasons:
            prior_seasons = [
                row["season"]
                for row in connection.execute(
                    "SELECT DISTINCT season FROM shots WHERE season < ? ORDER BY season",
                    (current_season,),
                )
            ]
        league_where, league_params = _filters(seasons, strength, start_date=start_date, end_date=end_date)
        type_zone, zones, overall = _league_type_zone_priors(connection, league_where, league_params)
        current_where, current_params = _filters(
            [current_season], strength, team, start_date, end_date
        )
        prior_where, prior_params = _filters(prior_seasons, strength) if prior_seasons else ("1 = 0", [])
        view_n = _overall(connection, current_where, current_params, "current", "Current")["attempts"]
        min_player = relative_min(view_n, MIN_PLAYER)
        current_rows = _current_shooter_mix(connection, current_where, current_params, min_player)
        prior_map = {
            row["player_id"]: row
            for row in (_player_groups(connection, prior_where, prior_params) if prior_seasons else [])
        }
        kappa = MIN_PLAYER
        for row in current_rows:
            mix_expected = 0.0
            mix_n = 0
            for shot_type, zone, n in row.pop("_mix"):
                rate = _type_zone_lookup(type_zone, zones, overall, shot_type, zone)
                if rate is None:
                    continue
                mix_expected += rate * n
                mix_n += n
            attempts = row["attempts"]
            tz_sh = (mix_expected / mix_n) if mix_n else None
            row["tz_expected_goals"] = mix_expected if mix_n else None
            row["tz_sh_pct"] = tz_sh
            row["residual"] = (row["goals"] - mix_expected) if mix_n else None
            # EB / James-Stein: shrunken_sh = (n * sh_pct + κ * mix_prior) / (n + κ),
            # with κ = MIN_PLAYER so n is the weight on the observed rate and low-n
            # shooters collapse toward their type×zone mix prior (not a talent estimate).
            if tz_sh is not None and attempts:
                sh_pct = row["sh_pct"] if row["sh_pct"] is not None else 0.0
                shrunken = (attempts * sh_pct + kappa * tz_sh) / (attempts + kappa)
                row["shrunken_sh_pct"] = shrunken
                row["shrunken_residual"] = (shrunken - tz_sh) * attempts
            else:
                row["shrunken_sh_pct"] = None
                row["shrunken_residual"] = None
            prior = prior_map.get(row["player_id"])
            row["prior_attempts"] = prior["attempts"] if prior else 0
            prior_ok = prior is not None and prior["attempts"] >= MIN_PRIOR
            current_rate = (row["gax"] / attempts) if row["gax"] is not None and attempts else None
            prior_rate = (prior["gax"] / prior["attempts"]) if prior_ok and prior["gax"] is not None else None
            row["gax_rate_delta"] = (
                current_rate - prior_rate if current_rate is not None and prior_rate is not None else None
            )
        reverse = mode == "hottest"
        current_rows.sort(
            key=lambda row: (
                0 if row["qualified"] else 1,
                (row["shrunken_residual"] if row["shrunken_residual"] is not None else 0) * (-1 if reverse else 1),
                -row["attempts"],
            )
        )
        payload = {
            "season": current_season,
            "season_label": season_label(current_season),
            "prior_seasons": prior_seasons,
            "prior_label": _season_span(prior_seasons) if prior_seasons else "",
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "mode": mode,
            "min_attempts": min_player,
            "min_cell": MIN_ATTEMPTS,
            "kappa": kappa,
            "by_player": current_rows,
            "headline": _regress_headline(
                current_rows, strength, current_season, team, mode, start_date, end_date, min_player
            ),
        }
        return with_highlights(connection, payload, current_where, current_params, "regress")
    finally:
        connection.close()

HAND_LABELS = {"L": "Left shot", "R": "Right shot"}
FLANK_ZONES = ("left_circle", "right_circle", "left_point", "right_point")
OFF_HAND_CIRCLE = {"L": "right_circle", "R": "left_circle"}
STRONG_CIRCLE = {"L": "left_circle", "R": "right_circle"}
MIN_HAND_PLAYER = 15


def _hand_label(code: str | None) -> str:
    if not code:
        return "Unknown"
    return HAND_LABELS.get(code, code)


def _handedness_headline(
    by_hand_zone: list[dict],
    by_hand: list[dict],
    overall: dict,
    strength: str,
    seasons: list[int],
    team: str | None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    span = _season_span(seasons, start_date, end_date)
    strength_name = STRENGTH_LABELS.get(strength, strength)
    club = f" for {team_name(team)}" if team and team != "all" else ""
    if overall["attempts"] == 0:
        return f"No {strength_name.lower()} shots{club} in {span}."
    lookup = {(row["hand"], row["zone"]): row for row in by_hand_zone}
    parts = []
    for hand in ("L", "R"):
        totals = next((row for row in by_hand if row["key"] == hand), None)
        if not totals or not totals["attempts"]:
            continue
        off_zone = OFF_HAND_CIRCLE[hand]
        strong_zone = STRONG_CIRCLE[hand]
        off_row = lookup.get((hand, off_zone))
        strong_row = lookup.get((hand, strong_zone))
        off_share = off_row["share"] if off_row else 0
        strong_share = strong_row["share"] if strong_row else 0
        off_pct = _pct(off_row["sh_pct"]) if off_row else "n/a"
        parts.append(
            f"{HAND_LABELS[hand].lower()} players take {_pct(off_share)} of their unblocked shots "
            f"from the {ZONE_LABELS[off_zone].lower()} (off-hand one-timer flank) versus "
            f"{_pct(strong_share)} from the {ZONE_LABELS[strong_zone].lower()} (strong side)"
            + (f", shooting {off_pct} from the off-hand circle" if off_row else "")
        )
    if not parts:
        return (
            f"{span}{club}, {strength_name.lower()}: {overall['attempts']:,} unblocked shots, "
            "but no recorded shooter handedness."
        )
    lead = f"On the {strength_name.lower()} in {span}{club}, "
    return lead + "; ".join(parts) + ". Positive y is the shooter's left when facing the attacking net."


def handedness(
    seasons: list[int],
    strength: str,
    team: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
        if "shooter_hand" not in columns:
            raise ValueError("Restart the server to reload shot files with shooter handedness.")
        where, params = _filters(seasons, strength, team, start_date, end_date)
        overall = _overall(connection, where, params, "all", "All shots")
        min_view = relative_min(overall["attempts"], MIN_ATTEMPTS)
        min_player = relative_min(overall["attempts"], MIN_HAND_PLAYER)
        by_hand = _sort_rates(
            [
                _rate_row(
                    row["bucket"] or "",
                    _hand_label(row["bucket"]),
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
                    min_attempts=min_view,
                )
                for row in _grouped(connection, where, params, "shooter_hand")
            ]
        )
        hand_totals = {row["key"]: row["attempts"] for row in by_hand}
        by_hand_zone = []
        for row in connection.execute(
            f"""
            SELECT shooter_hand, zone,
                   COUNT(*) AS attempts,
                   SUM(goal) AS goals,
                   COALESCE(SUM(xg), 0) AS xg_sum,
                   SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
            FROM shots
            WHERE {where}
            GROUP BY shooter_hand, zone
            """,
            params,
        ):
            hand = row["shooter_hand"] or ""
            zone = row["zone"]
            rate = _rate_row(
                f"{hand}|{zone}",
                f"{_hand_label(hand)} · {ZONE_LABELS.get(zone, zone)}",
                row["attempts"],
                row["goals"],
                row["xg_sum"],
                row["xg_n"],
                min_attempts=min_view,
            )
            rate["hand"] = hand
            rate["hand_label"] = _hand_label(hand)
            rate["zone"] = zone
            rate["zone_label"] = ZONE_LABELS.get(zone, zone)
            total = hand_totals.get(hand) or 0
            rate["share"] = (row["attempts"] / total) if total else None
            rate["off_hand"] = bool(hand and zone == OFF_HAND_CIRCLE.get(hand))
            rate["strong_side"] = bool(hand and zone == STRONG_CIRCLE.get(hand))
            by_hand_zone.append(rate)

        def zone_sort(row: dict) -> tuple:
            zone_rank = ZONE_ORDER.index(row["zone"]) if row["zone"] in ZONE_ORDER else 99
            hand_rank = 0 if row["hand"] == "L" else 1 if row["hand"] == "R" else 2
            return (hand_rank, zone_rank)

        by_hand_zone.sort(key=zone_sort)
        flank_rows = [row for row in by_hand_zone if row["zone"] in FLANK_ZONES]

        hex_left = hex_bins(connection, f"{where} AND shooter_hand = 'L'", params)
        hex_right = hex_bins(connection, f"{where} AND shooter_hand = 'R'", params)
        left_overall = next((row for row in by_hand if row["key"] == "L"), None) or _rate_row(
            "L", "Left shot", 0, 0, 0, 0
        )
        right_overall = next((row for row in by_hand if row["key"] == "R"), None) or _rate_row(
            "R", "Right shot", 0, 0, 0, 0
        )

        players = _handedness_players(connection, where, params, min_player)
        payload = {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": min_view,
            "min_hex": MIN_HEX,
            "min_player": min_player,
            "zones": [{"id": zone, "label": ZONE_LABELS[zone]} for zone in ZONE_ORDER],
            "flank_zones": [{"id": zone, "label": ZONE_LABELS[zone]} for zone in FLANK_ZONES],
            "overall": overall,
            "by_hand": by_hand,
            "by_hand_zone": by_hand_zone,
            "by_flank": flank_rows,
            "left": {"overall": left_overall, "hexes": hex_left, "min_hex": MIN_HEX},
            "right": {"overall": right_overall, "hexes": hex_right, "min_hex": MIN_HEX},
            "by_player": players,
            "headline": _handedness_headline(
                by_hand_zone, by_hand, overall, strength, seasons, team, start_date, end_date
            ),
        }
        return with_highlights(connection, payload, where, params, "handedness")
    finally:
        connection.close()


def _handedness_players(
    connection: sqlite3.Connection,
    where: str,
    params: list,
    min_attempts: int = MIN_HAND_PLAYER,
) -> list[dict]:
    teams: dict[int, dict[str, int]] = {}
    names: dict[int, str] = {}
    hands: dict[int, str] = {}
    totals: dict[int, list[float]] = {}
    flanks: dict[int, dict[str, int]] = {}
    for row in connection.execute(
        f"""
        SELECT shooter_id, shooter_name, team_code, shooter_hand, zone,
               COUNT(*) AS attempts,
               SUM(goal) AS goals,
               COALESCE(SUM(xg), 0) AS xg_sum,
               SUM(CASE WHEN xg IS NULL THEN 0 ELSE 1 END) AS xg_n
        FROM shots
        WHERE {where} AND shooter_id IS NOT NULL
        GROUP BY shooter_id, shooter_name, team_code, shooter_hand, zone
        """,
        params,
    ):
        shooter = int(row["shooter_id"])
        names[shooter] = row["shooter_name"] or names.get(shooter) or f"Player {shooter}"
        if row["shooter_hand"]:
            hands[shooter] = row["shooter_hand"]
        club = row["team_code"] or ""
        team_counts = teams.setdefault(shooter, {})
        team_counts[club] = team_counts.get(club, 0) + row["attempts"]
        cell = totals.get(shooter)
        if cell is None:
            cell = [0, 0, 0.0, 0]
            totals[shooter] = cell
        cell[0] += row["attempts"]
        cell[1] += row["goals"] or 0
        cell[2] += row["xg_sum"] or 0
        cell[3] += row["xg_n"] or 0
        zone = row["zone"]
        if zone in FLANK_ZONES:
            zone_counts = flanks.setdefault(shooter, {})
            zone_counts[zone] = zone_counts.get(zone, 0) + row["attempts"]
    rows = []
    for shooter, (attempts, goals, xg_sum, xg_n) in totals.items():
        clubs = sorted(teams.get(shooter, {}).items(), key=lambda item: (-item[1], item[0]))
        codes = [code for code, _ in clubs if code]
        hand = hands.get(shooter, "")
        zone_counts = flanks.get(shooter, {})
        dominant = max(zone_counts, key=zone_counts.get) if zone_counts else ""
        off_zone = OFF_HAND_CIRCLE.get(hand)
        strong_zone = STRONG_CIRCLE.get(hand)
        flank_total = sum(zone_counts.values())
        rate = _rate_row(
            str(shooter),
            names[shooter],
            int(attempts),
            int(goals),
            xg_sum,
            int(xg_n),
            min_attempts=min_attempts,
        )
        rate["player_id"] = shooter
        rate["team"] = codes[0] if codes else ""
        rate["team_label"] = " / ".join(team_name(code) for code in codes[:2]) if codes else "—"
        rate["hand"] = hand
        rate["hand_label"] = _hand_label(hand) if hand else "Unknown"
        rate["dominant_flank"] = dominant
        rate["dominant_flank_label"] = ZONE_LABELS.get(dominant, "—") if dominant else "—"
        rate["off_hand_share"] = (
            (zone_counts.get(off_zone, 0) / attempts) if off_zone and attempts else None
        )
        rate["strong_share"] = (
            (zone_counts.get(strong_zone, 0) / attempts) if strong_zone and attempts else None
        )
        rate["flank_attempts"] = flank_total
        rate["geometry"] = (
            "off-hand"
            if dominant and off_zone and dominant == off_zone
            else "strong side"
            if dominant and strong_zone and dominant == strong_zone
            else "other flank"
            if dominant
            else "—"
        )
        rate["qualified"] = attempts >= min_attempts
        rows.append(rate)
    rows.sort(
        key=lambda row: (
            0 if row["qualified"] else 1,
            -(row["off_hand_share"] if row["off_hand_share"] is not None else -1),
            -row["attempts"],
        )
    )
    return rows

def _pk_headline(
    overall: dict,
    by_zone: list[dict],
    strength: str,
    seasons: list[int],
    team: str | None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    span = _season_span(seasons, start_date, end_date)
    strength_name = STRENGTH_LABELS.get(strength, strength)
    if overall["attempts"] == 0:
        subject = f"against {team_name(team)} " if team and team != "all" else ""
        return f"No unblocked {strength_name.lower()} shots {subject}in {span}."
    prefix = f"Against {team_name(team)}, o" if team and team != "all" else "O"
    sentence = (
        f"{prefix}n the {strength_name.lower()} in {span}, penalty kills allowed "
        f"{overall['attempts']:,} unblocked shots at {_pct(overall['sh_pct'])} shooting against. "
        "This is unblocked shots against, not true PK%."
    )
    volume = sorted(
        [row for row in by_zone if row["key"] != "other"],
        key=lambda row: row["attempts"],
        reverse=True,
    )
    if volume:
        top = volume[0]
        share = top["attempts"] / overall["attempts"] if overall["attempts"] else 0
        sentence += (
            f" The most common allowed origin is the {top['label'].lower()} "
            f"({_pct(share)} of unblocked attempts against, {_pct(top['sh_pct'])} shooting against)."
        )
    sentence += " Blocked shots are missing from this file, so these are shots that reached or missed the net."
    return sentence


def pk(
    seasons: list[int],
    strength: str,
    team: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        _require_opponent_code(connection)
        league_where, league_params = _pk_filters(seasons, strength, start_date=start_date, end_date=end_date)
        where, params = _pk_filters(seasons, strength, team, start_date, end_date)
        league_n = _overall(connection, league_where, league_params, "league", "League")["attempts"]
        overall = _overall(connection, where, params, "all", "Allowed shots")
        min_league = relative_min(league_n, MIN_ATTEMPTS)
        min_view = relative_min(overall["attempts"], MIN_ATTEMPTS)
        by_team = _sort_rates(
            [
                _rate_row(
                    row["bucket"] or "",
                    team_name(row["bucket"]),
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
                    min_attempts=min_league,
                )
                for row in _grouped(connection, league_where, league_params, "opponent_code")
            ]
        )
        by_zone = _zone_rows(connection, where, params, min_view)
        payload = {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": min_view,
            "min_hex": MIN_HEX,
            "zones": [{"id": zone, "label": ZONE_LABELS[zone]} for zone in ZONE_ORDER],
            "overall": overall,
            "by_team": by_team,
            "by_zone": by_zone,
            "hexes": hex_bins(connection, where, params),
            "headline": _pk_headline(overall, by_zone, strength, seasons, team, start_date, end_date),
        }
        return with_highlights(connection, payload, where, params, "pk")
    finally:
        connection.close()


def _shares_for_zones(rows: list[dict], total: int) -> list[dict]:
    lookup = {row["key"]: row for row in rows}
    out = []
    for zone in ZONE_ORDER:
        row = lookup.get(zone)
        attempts = row["attempts"] if row else 0
        share = (attempts / total) if total else 0.0
        item = {
            "key": zone,
            "label": ZONE_LABELS[zone],
            "attempts": attempts,
            "share": share,
            "goals": row["goals"] if row else 0,
            "sh_pct": row["sh_pct"] if row else None,
            "mean_xg": row["mean_xg"] if row else None,
            "gax": row["gax"] if row else None,
        }
        out.append(item)
    return out


def _matchup_headline(
    team_a: str,
    team_b: str,
    zones: list[dict],
    strength: str,
    seasons: list[int],
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    span = _season_span(seasons, start_date, end_date)
    strength_name = STRENGTH_LABELS.get(strength, strength)
    pp_name = team_name(team_a)
    pk_name = team_name(team_b)
    interesting = [row for row in zones if row["key"] != "other"]
    if not interesting or all(row["pp_share"] == 0 and row["pk_share"] == 0 for row in interesting):
        return (
            f"No unblocked {strength_name.lower()} shots to compare for {pp_name} "
            f"versus the {pk_name} penalty kill in {span}."
        )
    best = max(interesting, key=lambda row: row["overlap"])
    return (
        f"On the {strength_name.lower()} in {span}, the {pp_name} power play takes "
        f"{_pct(best['pp_share'])} of unblocked attempts from the {best['label'].lower()}; "
        f"the {pk_name} penalty kill allows {_pct(best['pk_share'])} from there, "
        f"the largest zone overlap. These are unblocked shots against, not true PK%. "
        "Blocked shots are missing."
    )


def matchup(
    seasons: list[int],
    strength: str,
    team_a: str,
    team_b: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Compare one PP's shot origins to one PK's allowed origins."""
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    if not team_a or team_a == "all" or not team_b or team_b == "all":
        raise ValueError("Choose a power-play team and a penalty-kill team")
    connection = connect()
    try:
        _require_opponent_code(connection)
        pp_where, pp_params = _filters(seasons, strength, team_a, start_date, end_date)
        pk_where, pk_params = _pk_filters(seasons, strength, team_b, start_date, end_date)
        pp_overall = _overall(connection, pp_where, pp_params, team_a, team_name(team_a))
        pk_overall = _overall(connection, pk_where, pk_params, team_b, team_name(team_b))
        pp_zones = _shares_for_zones(_zone_rows(connection, pp_where, pp_params), pp_overall["attempts"])
        pk_zones = _shares_for_zones(_zone_rows(connection, pk_where, pk_params), pk_overall["attempts"])
        pk_lookup = {row["key"]: row for row in pk_zones}
        combined = []
        for pp_row in pp_zones:
            pk_row = pk_lookup[pp_row["key"]]
            overlap = min(pp_row["share"], pk_row["share"])
            combined.append(
                {
                    "key": pp_row["key"],
                    "label": pp_row["label"],
                    "pp_attempts": pp_row["attempts"],
                    "pp_share": pp_row["share"],
                    "pk_attempts": pk_row["attempts"],
                    "pk_share": pk_row["share"],
                    "overlap": overlap,
                    "highlight": False,
                }
            )
        interesting = [row for row in combined if row["key"] != "other"]
        if interesting:
            top_overlap = max(row["overlap"] for row in interesting)
            for row in combined:
                row["highlight"] = row["key"] != "other" and row["overlap"] == top_overlap and top_overlap > 0
        payload = {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team_a": team_a,
            "team_b": team_b,
            "pp_label": team_name(team_a),
            "pk_label": team_name(team_b),
            "pp_overall": pp_overall,
            "pk_overall": pk_overall,
            "by_zone": combined,
            "headline": _matchup_headline(
                team_a, team_b, combined, strength, seasons, start_date, end_date
            ),
        }
        meet_where = f"{pp_where} AND opponent_code = ?"
        meet_params = list(pp_params) + [team_b]
        return with_highlights(connection, payload, meet_where, meet_params, "matchup")
    finally:
        connection.close()
