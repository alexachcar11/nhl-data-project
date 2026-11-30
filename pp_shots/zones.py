"""Power-play labels and offensive-zone bins for arena-adjusted shot coordinates.

MoneyPuck places the attacking net at x=89, y=0. Positive y is the shooter's
left when facing that net. Distance is feet from the net.
"""

from __future__ import annotations

import math

NET_X = 89.0
NET_Y = 0.0
FACEOFF_X = 69.0
FACEOFF_Y = 22.0
CIRCLE_RADIUS = 15.0
BLUE_LINE_X = 25.0
# Top of the faceoff circle, toward center ice.
CIRCLE_TOP_X = FACEOFF_X - CIRCLE_RADIUS
NET_FRONT_FEET = 15.0
SLOT_FEET = 35.0

ZONE_ORDER = (
    "net_front",
    "slot",
    "left_circle",
    "right_circle",
    "high_slot",
    "left_point",
    "right_point",
    "other",
)

SHOT_LABELS = {
    "WRIST": "Wrist",
    "SNAP": "Snap",
    "SLAP": "Slap",
    "TIP": "Tip-in",
    "BACK": "Backhand",
    "DEFL": "Deflected",
    "WRAP": "Wrap-around",
    "UNKNOWN": "Unknown",
}

ZONE_LABELS = {
    "net_front": "Net front",
    "slot": "Slot",
    "left_circle": "Left circle",
    "right_circle": "Right circle",
    "high_slot": "High slot",
    "left_point": "Left point",
    "right_point": "Right point",
    "other": "Other",
}


def distance_to_net(x: float, y: float) -> float:
    return math.hypot(NET_X - x, NET_Y - y)


def power_play_strength(
    team: str,
    home_skaters: int,
    away_skaters: int,
    shot_on_empty_net: int,
    home_empty_net: int,
    away_empty_net: int,
) -> str | None:
    """Return a strength label such as '5v4', or None when the shot is not a power play.

    Both goalies have to be in the net. A 6-on-5 with an empty net is a
    manpower advantage, not a power play, so skater counts stay between 3 and 5.
    """
    side = (team or "").strip().upper()
    if side == "HOME":
        shooting, defending = home_skaters, away_skaters
    elif side == "AWAY":
        shooting, defending = away_skaters, home_skaters
    else:
        return None
    if shot_on_empty_net or home_empty_net or away_empty_net:
        return None
    if not (3 <= defending < shooting <= 5):
        return None
    return f"{shooting}v{defending}"


def zone_for(x: float, y: float) -> str:
    """Classify one shot. Earlier rules win, so the zones do not overlap."""
    dist = distance_to_net(x, y)
    if dist <= NET_FRONT_FEET:
        return "net_front"
    if abs(y) <= FACEOFF_Y and dist <= SLOT_FEET:
        return "slot"
    if math.hypot(x - FACEOFF_X, y - FACEOFF_Y) <= CIRCLE_RADIUS:
        return "left_circle"
    if math.hypot(x - FACEOFF_X, y + FACEOFF_Y) <= CIRCLE_RADIUS:
        return "right_circle"
    if BLUE_LINE_X <= x <= CIRCLE_TOP_X and y > FACEOFF_Y:
        return "left_point"
    if BLUE_LINE_X <= x <= CIRCLE_TOP_X and y < -FACEOFF_Y:
        return "right_point"
    if x >= BLUE_LINE_X and abs(y) <= FACEOFF_Y and dist > SLOT_FEET:
        return "high_slot"
    return "other"


def pretty_shot_type(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        return "Unknown"
    key = str(raw).strip().upper()
    if key in SHOT_LABELS:
        return SHOT_LABELS[key]
    text = key.lower().replace("_", "-")
    parts = text.split("-")
    return "-".join([parts[0].capitalize(), *parts[1:]])


def _check_zones() -> None:
    assert zone_for(89, 0) == "net_front"
    assert zone_for(80, 0) == "net_front"
    assert zone_for(95, 0) == "net_front"
    assert zone_for(69, 0) == "slot"
    assert zone_for(69, 28) == "left_circle"
    assert zone_for(69, -28) == "right_circle"
    assert zone_for(40, 0) == "high_slot"
    assert zone_for(40, 30) == "left_point"
    assert zone_for(40, -30) == "right_point"
    assert zone_for(75, 40) == "other"
    assert zone_for(10, 0) == "other"
    assert power_play_strength("HOME", 5, 4, 0, 0, 0) == "5v4"
    # Away has 4, home has 5: the away team is short, so this is not an away power play.
    assert power_play_strength("AWAY", 5, 4, 0, 0, 0) is None
    assert power_play_strength("AWAY", 4, 5, 0, 0, 0) == "5v4"
    assert power_play_strength("HOME", 5, 3, 0, 0, 0) == "5v3"
    assert power_play_strength("HOME", 4, 3, 0, 0, 0) == "4v3"
    assert power_play_strength("HOME", 6, 5, 0, 1, 0) is None
    assert power_play_strength("HOME", 6, 5, 0, 0, 0) is None
    assert power_play_strength("HOME", 5, 4, 1, 0, 0) is None
    assert power_play_strength("HOME", 5, 5, 0, 0, 0) is None
    assert pretty_shot_type("WRAP") == "Wrap-around"
    assert pretty_shot_type("TIP") == "Tip-in"
    assert pretty_shot_type("DEFL") == "Deflected"
    assert pretty_shot_type("wrist") == "Wrist"


if __name__ == "__main__":
    _check_zones()
    print("zone checks passed")
