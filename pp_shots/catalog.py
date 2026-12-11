"""Resolve the current NHL season, MoneyPuck file URLs, and team names."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_AGENT = "pp-shot-study/1.0 (non-commercial)"
NHL_SEASONS = "https://api-web.nhle.com/v1/season"
NHL_STANDINGS = "https://api-web.nhle.com/v1/standings/now"
LIVE_SHOTS = "https://moneypuck.com/moneypuck/playerData/shots/shots_{season}.zip"
HISTORICAL_SHOTS = "https://peter-tanner.com/moneypuck/downloads/shots_{season}.zip"
SEASON_COUNT = 4

# Used when the NHL feed is unreachable. Keys are still filled from standings when possible.
TEAM_NAMES = {
    "ANA": "Anaheim",
    "ARI": "Arizona",
    "BOS": "Boston",
    "BUF": "Buffalo",
    "CAR": "Carolina",
    "CBJ": "Columbus",
    "CGY": "Calgary",
    "CHI": "Chicago",
    "COL": "Colorado",
    "DAL": "Dallas",
    "DET": "Detroit",
    "EDM": "Edmonton",
    "FLA": "Florida",
    "LAK": "Los Angeles",
    "MIN": "Minnesota",
    "MTL": "Montreal",
    "NJD": "New Jersey",
    "NSH": "Nashville",
    "NYI": "Islanders",
    "NYR": "Rangers",
    "OTT": "Ottawa",
    "PHI": "Philadelphia",
    "PIT": "Pittsburgh",
    "SEA": "Seattle",
    "SJS": "San Jose",
    "STL": "St. Louis",
    "TBL": "Tampa Bay",
    "TOR": "Toronto",
    "UTA": "Utah",
    "VAN": "Vancouver",
    "VGK": "Vegas",
    "WPG": "Winnipeg",
    "WSH": "Washington",
}

_season_start: int | None = None
_team_names: dict[str, str] | None = None


def fetch_json(url: str, timeout: int = 30):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def calendar_season_start(today: date | None = None) -> int:
    """NHL regular season starts in October. Before that, the previous start year is current."""
    day = today or date.today()
    return day.year if day.month >= 10 else day.year - 1


def current_season_start() -> int:
    global _season_start
    if _season_start is not None:
        return _season_start
    try:
        seasons = fetch_json(NHL_SEASONS)
        ids = [int(value) for value in seasons if str(value).isdigit()]
        if ids:
            _season_start = max(ids) // 10000
            return _season_start
    except (HTTPError, URLError, TimeoutError, ValueError, TypeError, json.JSONDecodeError) as error:
        print(f"NHL season list unavailable ({error}); using the calendar.")
    _season_start = calendar_season_start()
    return _season_start


def default_seasons(count: int = SEASON_COUNT) -> tuple[int, ...]:
    latest = current_season_start()
    return tuple(range(latest - count + 1, latest + 1))


def shot_urls(season: int) -> list[str]:
    live = LIVE_SHOTS.format(season=season)
    historical = HISTORICAL_SHOTS.format(season=season)
    if season >= current_season_start():
        return [live, historical]
    return [historical, live]


def first_available_url(season: int) -> str:
    last_error: Exception | None = None
    for url in shot_urls(season):
        request = Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=30) as response:
                if 200 <= response.status < 400:
                    return url
        except (HTTPError, URLError, TimeoutError) as error:
            last_error = error
    urls = shot_urls(season)
    if last_error:
        print(f"HEAD failed for {season} ({last_error}); using {urls[0]}")
    return urls[0]


def remote_modified(url: str) -> datetime | None:
    request = Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=30) as response:
            header = response.headers.get("Last-Modified")
            if not header:
                return None
            return datetime.strptime(header, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
    except (HTTPError, URLError, TimeoutError, ValueError):
        return None


def team_names() -> dict[str, str]:
    global _team_names
    if _team_names is not None:
        return _team_names
    names = dict(TEAM_NAMES)
    try:
        payload = fetch_json(NHL_STANDINGS)
        for row in payload.get("standings", []):
            abbrev = (row.get("teamAbbrev") or {}).get("default")
            place = (row.get("placeName") or {}).get("default")
            team = (row.get("teamName") or {}).get("default")
            if abbrev:
                names[str(abbrev).upper()] = place or team or abbrev
    except (HTTPError, URLError, TimeoutError, ValueError, TypeError, json.JSONDecodeError) as error:
        print(f"NHL standings unavailable ({error}); using built-in team names.")
    _team_names = names
    return names
