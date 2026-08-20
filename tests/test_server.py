"""Route tests against a real ThreadingHTTPServer instance, fixture data only."""

import json
import threading
import urllib.request

import pytest

from foiatracker.muckrock import FixtureSource


@pytest.fixture
def running_server(tmp_path, monkeypatch):
    import foiatracker.cli as cli_mod
    import foiatracker.server as server_mod
    from http.server import ThreadingHTTPServer

    snapshot_path = tmp_path / "snapshot.json"
    agencies = FixtureSource().get_agencies()
    snapshot_path.write_text(json.dumps([a.to_dict() for a in agencies], indent=1))
    monkeypatch.setattr(cli_mod, "SNAPSHOT_PATH", snapshot_path)
    monkeypatch.setattr(server_mod, "SNAPSHOT_PATH", snapshot_path)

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
    import urllib.error

    try:
        status, body = _get(f"{running_server}/")
        assert status == 200
    except urllib.error.HTTPError as exc:
        assert exc.code == 404
