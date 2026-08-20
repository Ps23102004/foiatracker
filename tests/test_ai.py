"""AI opinion tests. Ollama's HTTP call is mocked -- CI never needs a live Ollama."""

from __future__ import annotations

import socket
from unittest.mock import MagicMock

import pytest
import requests

from foiatracker.ai import summarize_agency
from foiatracker.ai_backend import AIBackendError, OllamaBackend
from foiatracker.models import Agency

AGENCY = Agency(
    agency_id="1",
    name="U.S. Patent and Trademark Office",
    department="Department of Commerce",
    response_days_avg=12.0,
    backlog_count=40,
    total_requests=500,
    source="fixture",
)


def _fake_session(status_code=200, json_body=None, raise_exc=None):
    session = MagicMock(spec=requests.Session)
    if raise_exc:
        session.post.side_effect = raise_exc
        return session
    resp = MagicMock()
    resp.status_code = status_code
    resp.raise_for_status = MagicMock()
    resp.json.return_value = json_body
    session.post.return_value = resp
    return session


def test_summarize_agency_returns_text_on_success():
    session = _fake_session(json_body={"message": {"content": "This agency is a solid bet."}})
    backend = OllamaBackend(session=session)
    text = summarize_agency(AGENCY, backend)
    assert text == "This agency is a solid bet."
    # prompt should carry real stats, not just be a fixed template
    _, kwargs = session.post.call_args
    user_content = kwargs["json"]["messages"][1]["content"]
    assert AGENCY.name in user_content
    assert "12.0" in user_content


def test_summarize_agency_raises_on_connection_failure():
    session = _fake_session(raise_exc=requests.ConnectionError("connection refused"))
    backend = OllamaBackend(session=session)
    with pytest.raises(AIBackendError):
        summarize_agency(AGENCY, backend)


def test_summarize_agency_raises_on_timeout():
    session = _fake_session(raise_exc=requests.Timeout("timed out"))
    backend = OllamaBackend(session=session)
    with pytest.raises(AIBackendError):
        summarize_agency(AGENCY, backend)


def test_ollama_backend_raises_on_empty_content():
    session = _fake_session(json_body={"message": {}})
    backend = OllamaBackend(session=session)
    with pytest.raises(AIBackendError):
        backend.complete("system", "user")


def test_model_defaults_and_env_override(monkeypatch):
    monkeypatch.delenv("FOIATRACKER_AI_MODEL", raising=False)
    assert OllamaBackend().model == "gemma4:e2b-mlx"
    monkeypatch.setenv("FOIATRACKER_AI_MODEL", "gemma4:e4b-mlx")
    assert OllamaBackend().model == "gemma4:e4b-mlx"


def _ollama_reachable() -> bool:
    try:
        with socket.create_connection(("localhost", 11434), timeout=1):
            return True
    except OSError:
        return False


@pytest.mark.network
@pytest.mark.skipif(not _ollama_reachable(), reason="Ollama isn't running at localhost:11434")
def test_live_ollama_summarize_agency():
    """Optional real-Ollama integration test -- skips cleanly if Ollama's down."""
    text = summarize_agency(AGENCY)
    assert isinstance(text, str)
    assert len(text) > 0
