"""Local stdlib HTTP server for the FOIATracker web app."""

from __future__ import annotations

import json
import mimetypes
import sys
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from foiatracker.cli import SNAPSHOT_PATH, find_matching_agencies
from foiatracker.models import Agency
from foiatracker.muckrock import FOIADataError

DEFAULT_PORT = 8472
WEB_DIR = (Path(__file__).resolve().parent.parent.parent / "web").resolve()
_STATIC_ROUTES = {"/": "app.html", "/app.html": "app.html"}


def _load_snapshot() -> list[Agency]:
    if not SNAPSHOT_PATH.is_file():
        raise FOIADataError("snapshot not found: run `foiatracker fetch` first")
    try:
        data = json.loads(SNAPSHOT_PATH.read_text())
    except (OSError, ValueError) as exc:
        raise FOIADataError(f"snapshot at {SNAPSHOT_PATH} is unreadable: {exc}") from exc
    return [Agency.from_dict(a) for a in data]


class Handler(BaseHTTPRequestHandler):
    server_version = "foiatracker/0.1"

    def _send_json(self, status: HTTPStatus, payload) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, path: str) -> None:
        relative = _STATIC_ROUTES.get(path, unquote(path).lstrip("/"))
        target = (WEB_DIR / relative).resolve()
        if WEB_DIR not in target.parents or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        body = target.read_bytes()
        content_type, _ = mimetypes.guess_type(str(target))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._route_get()
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal server error"})

    def _route_get(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path == "/api/list":
            self._handle_list()
        elif parsed.path == "/api/pick":
            self._handle_pick(parse_qs(parsed.query))
        elif parsed.path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        else:
            self._serve_static(parsed.path)

    def _handle_list(self) -> None:
        try:
            agencies = _load_snapshot()
        except FOIADataError as exc:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, [a.to_dict() for a in agencies])

    def _handle_pick(self, params: dict[str, list[str]]) -> None:
        topic = (params.get("topic", [""])[0] or "").strip()
        if not topic:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing ?topic=<subject>"})
            return
        try:
            agencies = _load_snapshot()
        except FOIADataError as exc:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
            return
        matches = find_matching_agencies(agencies, topic)
        ranked = [a for a in matches if a.response_days_avg is not None]
        ranked.sort(key=lambda a: (a.response_days_avg, a.backlog_count if a.backlog_count is not None else 0))
        if not ranked:
            self._send_json(HTTPStatus.OK, {"agency": None, "reasoning": f"No agencies matched '{topic}'."})
            return
        best = ranked[0]
        reasoning = (
            f"{len(matches)} agenc{'y' if len(matches) == 1 else 'ies'} match '{topic}' — "
            f"{best.name} is fastest at {best.response_days_avg:.0f} days."
        )
        self._send_json(HTTPStatus.OK, {"agency": best.to_dict(), "reasoning": reasoning})

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main(port: int = DEFAULT_PORT) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Serving on http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
