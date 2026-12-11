"""Aggregate power-play shooting percentage and expected goals."""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path

from pp_shots.catalog import team_names
from pp_shots.zones import ZONE_LABELS, ZONE_ORDER, pretty_shot_type

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "shots.sqlite"

MIN_ATTEMPTS = 50
MIN_HEX = 30
HEX_SIZE = 7.5

STRENGTH_LABELS = {
    "5v4": "5-on-4",
    "5v3": "5-on-3",
    "4v3": "4-on-3",
    "all": "All power plays",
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
        }
        for row in connection.execute(
            """
            SELECT season,
                   COUNT(*) AS shots,
                   SUM(is_power_play) AS power_play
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
    return {
        "seasons": seasons,
        "strengths": strengths,
        "teams": teams,
        "min_attempts": MIN_ATTEMPTS,
    }


def _filters(seasons: list[int], strength: str, team: str | None = None) -> tuple[str, list]:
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
    return sql, params


def _rate_row(key: str, label: str, attempts: int, goals: int, xg_sum: float, xg_n: int) -> dict:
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
        "qualified": attempts >= MIN_ATTEMPTS,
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
) -> str:
    span = _season_span(seasons)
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
            f"scored at {overall_pct}. No shot type has {MIN_ATTEMPTS} attempts yet."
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


def _season_span(seasons: list[int]) -> str:
    ordered = sorted(seasons)
    if len(ordered) == 1:
        return season_label(ordered[0])
    return f"{season_label(ordered[0])} through {season_label(ordered[-1])}"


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


def compare(seasons: list[int], strength: str, team_a: str, team_b: str) -> dict:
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
            where, params = _filters(seasons, strength, code)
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
        return {
            "min_hex": MIN_HEX,
            "strength_label": STRENGTH_LABELS[strength],
            "teams": sides,
        }
    finally:
        connection.close()


def summary(seasons: list[int], strength: str, team: str = "all") -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        league_where, league_params = _filters(seasons, strength)
        where, params = _filters(seasons, strength, team)
        by_team = _sort_rates(
            [
                _rate_row(
                    row["bucket"] or "",
                    team_name(row["bucket"]),
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
                )
                for row in _grouped(connection, league_where, league_params, "team_code")
            ]
        )
        overall = _overall(connection, where, params, "all", "All shots")
        by_type = _sort_rates(
            [
                _rate_row(
                    row["bucket"] or "UNKNOWN",
                    pretty_shot_type(row["bucket"]),
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
                )
                for row in _grouped(connection, where, params, "shot_type")
            ]
        )
        by_zone = []
        zone_rows = {
            row["bucket"]: row for row in _grouped(connection, where, params, "zone")
        }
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
                )
            )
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
            )
            rate["shot_type"] = row["shot_type"]
            rate["shot_label"] = pretty_shot_type(row["shot_type"])
            rate["zone"] = row["zone"]
            rate["zone_label"] = ZONE_LABELS.get(row["zone"], row["zone"])
            by_type_zone.append(rate)
        return {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": MIN_ATTEMPTS,
            "min_hex": MIN_HEX,
            "zones": [{"id": zone, "label": ZONE_LABELS[zone]} for zone in ZONE_ORDER],
            "overall": overall,
            "by_team": by_team,
            "by_type": by_type,
            "by_zone": by_zone,
            "by_type_zone": by_type_zone,
            "hexes": hex_bins(connection, where, params),
            "headline": _headline(by_type, by_type_zone, overall, strength, seasons, team),
        }
    finally:
        connection.close()
