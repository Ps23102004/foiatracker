"""Stub AI summary — not wired into the CLI or server. A real prompt-backed
implementation is a follow-up if time allows; nothing here is called by
`cli.py` or `server.py` today.
"""

from __future__ import annotations

from foiatracker.ai_backend import AIBackend
from foiatracker.models import Agency


def summarize_agency(agency: Agency, backend: AIBackend) -> str:
    return "No summarize yet"
