"""Local page for power-play shot type and location.

Run from the project folder:

    python -m pp_shots.server

The server resolves the current NHL season, then loads or refreshes
MoneyPuck shot files before serving the built React app from web/dist.

For UI work, run the API and Vite together:

    python -m pp_shots.server
    npm run dev

"""

from __future__ import annotations

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from pp_shots.analyze import (
    DB_PATH,
    compare,
    connect,
    handedness,
    identity,
    matchup,
    meta,
    pk,
    players,
    regress,
    sequence,
    summary,
)
from pp_shots.catalog import default_seasons
from pp_shots.ingest import ensure_data

ROOT = DB_PATH.parent.parent
DIST = ROOT / "web" / "dist"
STATIC = ROOT / "static"
HOST = "127.0.0.1"
PORT = 8765


def _query_dates(query: dict[str, list[str]]) -> tuple[str | None, str | None]:
    start = (query.get("start_date", [""])[0] or "").strip() or None
    end = (query.get("end_date", [""])[0] or "").strip() or None
    return start, end


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/meta":
            self._meta()
            return
        if parsed.path == "/api/summary":
            self._summary(parse_qs(parsed.query))
            return
        if parsed.path == "/api/compare":
            self._compare(parse_qs(parsed.query))
            return
        if parsed.path == "/api/players":
            self._players(parse_qs(parsed.query))
            return
        if parsed.path == "/api/identity":
            self._identity(parse_qs(parsed.query))
            return
        if parsed.path == "/api/regress":
            self._regress(parse_qs(parsed.query))
            return
        if parsed.path == "/api/handedness":
            self._handedness(parse_qs(parsed.query))
            return
        if parsed.path == "/api/sequence":
            self._sequence(parse_qs(parsed.query))
            return
        if parsed.path == "/api/pk":
            self._pk(parse_qs(parsed.query))
            return
        if parsed.path == "/api/matchup":
            self._matchup(parse_qs(parsed.query))
            return
        if parsed.path in {"/", "/index.html"}:
            self._file(DIST / "index.html", "text/html; charset=utf-8")
            return
        relative = parsed.path.lstrip("/")
        dist_file = (DIST / relative).resolve()
        if DIST.resolve() in dist_file.parents and dist_file.is_file():
            content_type = {
                ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".html": "text/html; charset=utf-8",
                ".map": "application/json; charset=utf-8",
                ".svg": "image/svg+xml",
                ".ico": "image/x-icon",
            }.get(dist_file.suffix, "application/octet-stream")
            self._file(dist_file, content_type)
            return
        if parsed.path.startswith("/static/"):
            relative = parsed.path.removeprefix("/static/")
            path = (STATIC / relative).resolve()
            if STATIC.resolve() not in path.parents and path != STATIC.resolve():
                self.send_error(404)
                return
            content_type = {
                ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".html": "text/html; charset=utf-8",
            }.get(path.suffix, "application/octet-stream")
            self._file(path, content_type)
            return
        self.send_error(404)

    def log_message(self, format: str, *args) -> None:
        print(f"{self.address_string()} {format % args}")

    def _meta(self) -> None:
        try:
            connection = connect()
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        try:
            self._json(meta(connection))
        finally:
            connection.close()

    def _summary(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = summary(seasons, strength, team, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _compare(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team_a = query.get("team_a", [""])[0].strip().upper()
        team_b = query.get("team_b", [""])[0].strip().upper()
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = compare(seasons, strength, team_a, team_b, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _sequence(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = sequence(seasons, strength, team, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _players(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = players(seasons, strength, team, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _handedness(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = handedness(seasons, strength, team, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _identity(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = identity(seasons, strength, team, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _regress(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        mode = query.get("mode", ["hottest"])[0].strip().lower() or "hottest"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = regress(seasons, strength, team, mode, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)


    def _pk(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team = query.get("team", ["all"])[0].strip().upper() or "ALL"
        if team == "ALL":
            team = "all"
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = pk(seasons, strength, team, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _matchup(self, query: dict[str, list[str]]) -> None:
        raw_seasons = query.get("seasons", [",".join(str(season) for season in default_seasons())])[0]
        strength = query.get("strength", ["5v4"])[0]
        team_a = query.get("team_a", [""])[0].strip().upper()
        team_b = query.get("team_b", [""])[0].strip().upper()
        try:
            seasons = [int(part) for part in raw_seasons.split(",") if part]
            start_date, end_date = _query_dates(query)
            payload = matchup(seasons, strength, team_a, team_b, start_date, end_date)
        except FileNotFoundError as error:
            self._json({"error": str(error)}, status=503)
            return
        except (ValueError, sqlite3.Error) as error:
            self._json({"error": str(error)}, status=400)
            return
        self._json(payload)

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, content_type: str) -> None:
        if not path.is_file():
            self.send_error(404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    ensure_data()
    server = ThreadingHTTPServer((HOST, PORT), AppHandler)
    print(f"Power-play shots: http://{HOST}:{PORT}")
    if not (DIST / "index.html").is_file():
        print("No web/dist build yet. Run npm install && npm run build, or use npm run dev.")
    server.serve_forever()


if __name__ == "__main__":
    main()
