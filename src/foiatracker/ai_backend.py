"""Stub AI backend. Real implementation (vendored OllamaBackend, like permitpulse's
ai_backend.py) is a step-2 item if time allows — not required for the CLI/server to work.
"""

from __future__ import annotations


class AIBackendError(Exception):
    """Raised when the AI backend cannot produce a completion."""


class AIBackend:
    model: str = "stub"

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise AIBackendError("AI backend not implemented yet.")
