"""Fixture fallback path -- no network needed."""

from foiatracker.muckrock import FixtureSource, get_agencies


def test_get_agencies_fixture_returns_agencies():
    agencies = get_agencies(use_fixture=True)
    assert len(agencies) >= 30
    assert all(a.source == "fixture" for a in agencies)


def test_fixture_source_directly():
    agencies = FixtureSource().get_agencies()
    assert len(agencies) > 0
    assert all(a.name and a.department for a in agencies)


def test_get_agencies_defaults_to_fixture_without_credentials(monkeypatch):
    monkeypatch.delenv("MUCKROCK_USERNAME", raising=False)
    monkeypatch.delenv("MUCKROCK_PASSWORD", raising=False)
    agencies = get_agencies()
    assert len(agencies) > 0
    assert agencies[0].source == "fixture"
