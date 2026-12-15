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
MIN_PLAYER = 20
MIN_PRIOR = 30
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


def _player_groups(connection: sqlite3.Connection, where: str, params: list) -> list[dict]:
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
        rate = _rate_row(str(shooter), names[shooter], int(attempts), int(goals), xg_sum, int(xg_n))
        rate["player_id"] = shooter
        rate["team"] = codes[0] if codes else ""
        rate["team_label"] = " / ".join(team_name(code) for code in codes[:2]) if codes else "—"
        rate["qualified"] = attempts >= MIN_PLAYER
        rows.append(rate)
    return rows


def _player_headline(rows: list[dict], strength: str, season: int, team: str | None) -> str:
    strength_name = STRENGTH_LABELS.get(strength, strength)
    span = season_label(season)
    club = f" for {team_name(team)}" if team and team != "all" else ""
    qualified = [row for row in rows if row["qualified"]]
    if not qualified:
        return (
            f"No shooter{club} has {MIN_PLAYER} unblocked {strength_name.lower()} shots in {span} yet."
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


def players(seasons: list[int], strength: str, team: str = "all") -> dict:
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
        current_where, current_params = _filters([current_season], strength, team)
        prior_where, prior_params = _filters(prior_seasons, strength) if prior_seasons else ("1 = 0", [])
        current_rows = _player_groups(connection, current_where, current_params)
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
        return {
            "season": current_season,
            "season_label": season_label(current_season),
            "prior_seasons": prior_seasons,
            "prior_label": _season_span(prior_seasons) if prior_seasons else "",
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": MIN_PLAYER,
            "min_prior": MIN_PRIOR,
            "by_player": current_rows,
            "headline": _player_headline(current_rows, strength, current_season, team),
        }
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
) -> str:
    span = _season_span(seasons)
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


def handedness(seasons: list[int], strength: str, team: str = "all") -> dict:
    if strength not in STRENGTH_LABELS:
        raise ValueError(f"Unknown strength: {strength}")
    connection = connect()
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(shots)")}
        if "shooter_hand" not in columns:
            raise ValueError("Restart the server to reload shot files with shooter handedness.")
        where, params = _filters(seasons, strength, team)
        overall = _overall(connection, where, params, "all", "All shots")
        by_hand = _sort_rates(
            [
                _rate_row(
                    row["bucket"] or "",
                    _hand_label(row["bucket"]),
                    row["attempts"],
                    row["goals"],
                    row["xg_sum"],
                    row["xg_n"],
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

        players = _handedness_players(connection, where, params)
        return {
            "seasons": seasons,
            "strength": strength,
            "strength_label": STRENGTH_LABELS[strength],
            "team": team,
            "min_attempts": MIN_ATTEMPTS,
            "min_hex": MIN_HEX,
            "min_player": MIN_HAND_PLAYER,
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
                by_hand_zone, by_hand, overall, strength, seasons, team
            ),
        }
    finally:
        connection.close()


def _handedness_players(connection: sqlite3.Connection, where: str, params: list) -> list[dict]:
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
        rate = _rate_row(str(shooter), names[shooter], int(attempts), int(goals), xg_sum, int(xg_n))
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
        rate["qualified"] = attempts >= MIN_HAND_PLAYER
        rows.append(rate)
    rows.sort(
        key=lambda row: (
            0 if row["qualified"] else 1,
            -(row["off_hand_share"] if row["off_hand_share"] is not None else -1),
            -row["attempts"],
        )
    )
    return rows
