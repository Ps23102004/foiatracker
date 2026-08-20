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

from foiatracker.ai import summarize_agency
from foiatracker.ai_backend import AIBackendError
from foiatracker.cli import SNAPSHOT_PATH, _resolve_agency, find_matching_agencies
from foiatracker.models import Agency
from foiatracker.muckrock import FOIADataError
from foiatracker.requests_store import RequestStoreError, add_request, list_requests, update_status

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

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._route_post()
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal server error"})

    def do_PATCH(self) -> None:  # noqa: N802
        try:
            self._route_patch()
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal server error"})

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        return json.loads(raw) if raw else {}

    def _route_get(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path == "/api/list":
            self._handle_list()
        elif parsed.path == "/api/pick":
            self._handle_pick(parse_qs(parsed.query))
        elif parsed.path == "/api/opinion":
            self._handle_opinion(parse_qs(parsed.query))
        elif parsed.path == "/api/requests":
            self._handle_requests_list()
        elif parsed.path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        else:
            self._serve_static(parsed.path)

    def _route_post(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path == "/api/requests":
            self._handle_requests_create()
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _route_patch(self) -> None:
        parsed = urlsplit(self.path)
        prefix = "/api/requests/"
        if parsed.path.startswith(prefix) and len(parsed.path) > len(prefix):
            self._handle_requests_update(unquote(parsed.path[len(prefix) :]))
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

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

    def _handle_opinion(self, params: dict[str, list[str]]) -> None:
        agency_id = (params.get("agency_id", [""])[0] or "").strip()
        if not agency_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing ?agency_id=<id>"})
            return
        try:
            agencies = _load_snapshot()
            target = _resolve_agency(agencies, agency_id)
        except FOIADataError as exc:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})
            return
        try:
            text = summarize_agency(target)
        except AIBackendError as exc:
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": f"Ollama isn't running at localhost:11434. Start it with `ollama serve`. ({exc})"},
            )
            return
        self._send_json(HTTPStatus.OK, {"opinion": text})

    def _handle_requests_list(self) -> None:
        self._send_json(HTTPStatus.OK, [r.to_dict() for r in list_requests()])

    def _handle_requests_create(self) -> None:
        try:
            body = self._read_json_body()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"invalid JSON body: {exc}"})
            return
        missing = [f for f in ("agency_id", "agency_name", "topic") if not body.get(f)]
        if missing:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"missing required field(s): {', '.join(missing)}"})
            return
        record = add_request(
            agency_id=body["agency_id"],
            agency_name=body["agency_name"],
            topic=body["topic"],
            filed_date=body.get("filed_date"),
            notes=body.get("notes", ""),
        )
        self._send_json(HTTPStatus.OK, record.to_dict())

    def _handle_requests_update(self, request_id: str) -> None:
        try:
            body = self._read_json_body()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"invalid JSON body: {exc}"})
            return
        new_status = body.get("status")
        if not new_status:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing required field: status"})
            return
        try:
            record = update_status(request_id, new_status, notes=body.get("notes"))
        except RequestStoreError as exc:
            status = HTTPStatus.NOT_FOUND if "No request found" in str(exc) else HTTPStatus.BAD_REQUEST
            self._send_json(status, {"error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, record.to_dict())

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
