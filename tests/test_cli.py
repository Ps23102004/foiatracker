"""CLI commands against the fixture only -- never the real API."""

import json

from typer.testing import CliRunner

from foiatracker.cli import app, find_matching_agencies
from foiatracker.muckrock import FixtureSource

runner = CliRunner()


def _seed_snapshot(tmp_path, monkeypatch):
    import foiatracker.cli as cli_mod
    import foiatracker.server as server_mod

    snapshot_path = tmp_path / "snapshot.json"
    agencies = FixtureSource().get_agencies()
    snapshot_path.write_text(json.dumps([a.to_dict() for a in agencies], indent=1))
    monkeypatch.setattr(cli_mod, "SNAPSHOT_PATH", snapshot_path)
    monkeypatch.setattr(server_mod, "SNAPSHOT_PATH", snapshot_path)
    return snapshot_path


def test_list_renders_table(tmp_path, monkeypatch):
    import foiatracker.cli as cli_mod

    _seed_snapshot(tmp_path, monkeypatch)
    monkeypatch.setattr(cli_mod.console, "width", 200)  # avoid column-wrap under pytest's no-tty width
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert "U.S. Patent and Trademark Office" in result.output


def test_list_json_is_valid_and_has_30_plus_rows(tmp_path, monkeypatch):
    _seed_snapshot(tmp_path, monkeypatch)
    result = runner.invoke(app, ["list", "--json"])
    assert result.exit_code == 0
    rows = json.loads(result.output)
    assert len(rows) >= 30
    assert set(rows[0]) >= {"name", "department", "response_days_avg", "backlog_count", "total_requests"}


def test_list_department_filter(tmp_path, monkeypatch):
    _seed_snapshot(tmp_path, monkeypatch)
    result = runner.invoke(app, ["list", "--json", "--department", "Justice"])
    rows = json.loads(result.output)
    assert rows
    assert all("justice" in r["department"].lower() for r in rows)


def test_pick_patent_returns_matching_agency(tmp_path, monkeypatch):
    _seed_snapshot(tmp_path, monkeypatch)
    result = runner.invoke(app, ["pick", "patent"])
    assert result.exit_code == 0
    assert "patent" in result.output.lower()


def test_find_matching_agencies_overlap_scoring():
    agencies = FixtureSource().get_agencies()
    matches = find_matching_agencies(agencies, "patent trademark")
    assert matches
    assert matches[0].name == "U.S. Patent and Trademark Office"
