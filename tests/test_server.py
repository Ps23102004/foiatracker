"""Route tests against a real ThreadingHTTPServer instance, fixture data only."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from foiatracker.ai_backend import AIBackendError
from foiatracker.muckrock import FixtureSource


@pytest.fixture
def running_server(tmp_path, monkeypatch):
    import foiatracker.cli as cli_mod
    import foiatracker.requests_store as requests_store_mod
    import foiatracker.server as server_mod
    from http.server import ThreadingHTTPServer

    snapshot_path = tmp_path / "snapshot.json"
    agencies = FixtureSource().get_agencies()
    snapshot_path.write_text(json.dumps([a.to_dict() for a in agencies], indent=1))
    monkeypatch.setattr(cli_mod, "SNAPSHOT_PATH", snapshot_path)
    monkeypatch.setattr(server_mod, "SNAPSHOT_PATH", snapshot_path)
    monkeypatch.setattr(requests_store_mod, "STORE_PATH", tmp_path / "my_requests.json")

    server = ThreadingHTTPServer(("127.0.0.1", 0), server_mod.Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def _get(url: str):
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.read()


def _request(url: str, method: str, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def test_api_list(running_server):
    status, body = _get(f"{running_server}/api/list")
    assert status == 200
    rows = json.loads(body)
    assert len(rows) >= 30


def test_api_pick(running_server):
    status, body = _get(f"{running_server}/api/pick?topic=patent")
    assert status == 200
    payload = json.loads(body)
    assert "agency" in payload and "reasoning" in payload
    assert payload["agency"]["name"] == "U.S. Patent and Trademark Office"


def test_root_returns_html_or_404_not_error(running_server):
    try:
        status, body = _get(f"{running_server}/")
        assert status == 200
    except urllib.error.HTTPError as exc:
        assert exc.code == 404


def test_api_opinion_success(running_server, monkeypatch):
    import foiatracker.server as server_mod

    monkeypatch.setattr(server_mod, "summarize_agency", lambda agency: f"Opinion on {agency.name}.")
    status, body = _get(f"{running_server}/api/opinion?agency_id=1")
    assert status == 200
    payload = json.loads(body)
    assert "Opinion on" in payload["opinion"]


def test_api_opinion_ollama_unreachable_returns_503(running_server, monkeypatch):
    import foiatracker.server as server_mod

    def _boom(agency):
        raise AIBackendError("connection refused")

    monkeypatch.setattr(server_mod, "summarize_agency", _boom)
    status, body = _request(f"{running_server}/api/opinion?agency_id=1", "GET")
    assert status == 503
    payload = json.loads(body)
    assert "error" in payload


def test_api_opinion_missing_agency_id_is_400(running_server):
    status, body = _request(f"{running_server}/api/opinion", "GET")
    assert status == 400


def test_api_requests_post_then_get(running_server):
    status, body = _request(
        f"{running_server}/api/requests",
        "POST",
        {"agency_id": "1", "agency_name": "USPTO", "topic": "patents"},
    )
    assert status == 200
    created = json.loads(body)
    assert created["agency_id"] == "1"
    assert created["status"] == "filed"

    status, body = _get(f"{running_server}/api/requests")
    assert status == 200
    rows = json.loads(body)
    assert len(rows) == 1
    assert rows[0]["request_id"] == created["request_id"]


def test_api_requests_post_missing_field_is_400(running_server):
    status, body = _request(f"{running_server}/api/requests", "POST", {"agency_id": "1"})
    assert status == 400
    payload = json.loads(body)
    assert "error" in payload


def test_api_requests_patch_updates_status(running_server):
    _, body = _request(
        f"{running_server}/api/requests",
        "POST",
        {"agency_id": "1", "agency_name": "USPTO", "topic": "patents"},
    )
    created = json.loads(body)

    status, body = _request(
        f"{running_server}/api/requests/{created['request_id']}", "PATCH", {"status": "completed"}
    )
    assert status == 200
    updated = json.loads(body)
    assert updated["status"] == "completed"


def test_api_requests_patch_unknown_id_is_404(running_server):
    status, body = _request(f"{running_server}/api/requests/does-not-exist", "PATCH", {"status": "completed"})
    assert status == 404
