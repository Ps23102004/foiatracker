"""AI opinion on an agency -- a genuine take, not a restatement of its stats."""

from __future__ import annotations

from foiatracker.ai_backend import AIBackend, OllamaBackend
from foiatracker.models import Agency

_SYSTEM_PROMPT = (
    "You are a blunt FOIA (Freedom of Information Act) strategy advisor. Federal "
    "agencies are statutorily expected to respond to FOIA requests within about 20 "
    "business days, but most blow past that. Given one agency's stats, give a "
    "requester your honest one-paragraph opinion: is this agency actually a good bet "
    "to file with, why, and how it compares to that ~20-business-day expectation and "
    "to typical federal response times. Form a real judgment, don't just restate the "
    "numbers back."
)


def summarize_agency(agency: Agency, backend: AIBackend | None = None) -> str:
    """Ask the AI backend for a one-paragraph opinion on `agency`. Raises
    AIBackendError (propagated from `backend.complete`) if the backend is
    unreachable -- never returns a fake opinion."""
    backend = backend or OllamaBackend()
    response_line = (
        f"{agency.response_days_avg:.1f} days" if agency.response_days_avg is not None else "unknown"
    )
    backlog_line = str(agency.backlog_count) if agency.backlog_count is not None else "unknown"
    user_prompt = (
        f"Agency: {agency.name}\n"
        f"Department: {agency.department}\n"
        f"Average response time: {response_line}\n"
        f"Backlog: {backlog_line} requests\n"
        f"Total requests handled: {agency.total_requests}\n\n"
        "Give your opinion."
    )
    return backend.complete(_SYSTEM_PROMPT, user_prompt)
