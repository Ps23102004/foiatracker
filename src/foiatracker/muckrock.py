"""Where agency records come from.

`FixtureSource` is what runs today — a small, committed set of real federal
agencies with plausible historical FOIA-response stats. `MuckRockSource` is
the live path, once real MuckRock credentials exist.

**Spike finding (2026-08-20, see `spike_muckrock_auth.py` for the full log):**
the build spec assumed a static `MUCKROCK_API_TOKEN` sent as an
`Authorization: Token <value>` header against `api_v2/agency/`. Neither half
of that held up against the real API:

* `api_v2/agency/` (singular) doesn't exist — 404. The real path is
  `api_v2/agencies/` (plural), confirmed by hitting the unauthenticated
  `api_v2/` root, which lists it.
* There is no Cloudflare bot-block anywhere in this path — `api_v2/agencies/`
  comes back as a clean DRF 401 `{"detail": "Authentication credentials were
  not provided."}` with `WWW-Authenticate: Bearer realm="api"`. So the
  Cloudflare risk the spec was worried about isn't real; the actual gap is
  the auth *shape*.
* Per MuckRock's own docs (muckrock.com/api/), auth is short-lived OAuth2
  JWTs: POST a MuckRock account's username+password to
  `https://accounts.muckrock.com/api/token/` for a 5-minute access token +
  refresh token, then refresh via `.../api/refresh/`. A single long-lived
  token in an env var, as `MUCKROCK_API_TOKEN` implied, does not exist in
  this API.

So `MuckRockSource` below implements the *real* mechanism — username/password
login, access-token refresh, `Bearer` auth — gated on `MUCKROCK_USERNAME` and
`MUCKROCK_PASSWORD`, not `MUCKROCK_API_TOKEN`. Like patentpulse's
`EpoOpsSource`, it is NOT yet run against a live account (no MuckRock
credentials were available during this build) — the request/auth shapes are
written to the documented flow and cross-checked against a real, unauthenticated
`api_v2/` root response and a real 401 body, but the `agencies` result schema
itself is unconfirmed. `get_agencies()` uses `FixtureSource` whenever
`MUCKROCK_USERNAME`/`MUCKROCK_PASSWORD` aren't both set, which is the ship
path for this build.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

from foiatracker.models import Agency

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_agencies.json"

MUCKROCK_BASE = "https://www.muckrock.com/api_v2"
MUCKROCK_TOKEN_URL = "https://accounts.muckrock.com/api/token/"
MUCKROCK_REFRESH_URL = "https://accounts.muckrock.com/api/refresh/"
_PAGE_SIZE = 100
_TOKEN_SKEW = 15.0  # seconds; access tokens live 5 min, refresh a little early


class FOIADataError(Exception):
    """Raised when a data source cannot produce agency records."""


class FixtureSource:
    """~30 real federal agencies with plausible historical FOIA stats.

    Not a live MuckRock query — the numbers are illustrative approximations
    of well-known public FOIA-response reputations (e.g. State Department is
    notoriously slow, SSA is notoriously fast), not measured MuckRock
    figures. `source` on every record says "fixture" so nothing downstream
    can mistake it for a live search.
    """

    source_id = "fixture"

    def __init__(self, path: Path = FIXTURE_PATH) -> None:
        self.path = path

    def get_agencies(self) -> list[Agency]:
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError) as exc:
            raise FOIADataError(f"Could not read the sample fixture at {self.path}: {exc}") from exc
        agencies = [Agency.from_dict(a) for a in data]
        if not agencies:
            raise FOIADataError(f"The sample fixture at {self.path} contains no agencies.")
        return agencies


class MuckRockSource:
    """Live agencies from MuckRock's `api_v2/agencies/`, federal jurisdiction only.

    UNVERIFIED against a live account — see the module docstring. Raises
    `FOIADataError` on any network, auth, or parse failure; never falls back
    to the fixture silently.
    """

    source_id = "muckrock"

    def __init__(
        self,
        username: str | None = None,
        password: str | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.username = username or os.environ.get("MUCKROCK_USERNAME", "")
        self.password = password or os.environ.get("MUCKROCK_PASSWORD", "")
        self._session = session or requests.Session()
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._token_expires_at = 0.0

    @staticmethod
    def credentials_present() -> bool:
        return bool(os.environ.get("MUCKROCK_USERNAME") and os.environ.get("MUCKROCK_PASSWORD"))

    # -- auth --------------------------------------------------------------

    def _login(self) -> str:
        if not self.username or not self.password:
            raise FOIADataError(
                "MuckRock credentials are missing. Set MUCKROCK_USERNAME and "
                "MUCKROCK_PASSWORD to a MuckRock account's login (register free at "
                "muckrock.com) — MuckRock's API uses account login, not a static token."
            )
        try:
            resp = self._session.post(
                MUCKROCK_TOKEN_URL,
                json={"username": self.username, "password": self.password},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise FOIADataError(f"Could not reach MuckRock's token endpoint: {exc}") from exc
        if resp.status_code in (400, 401, 403):
            raise FOIADataError(
                f"MuckRock rejected the login (HTTP {resp.status_code}). Check "
                "MUCKROCK_USERNAME and MUCKROCK_PASSWORD."
            )
        try:
            resp.raise_for_status()
            body = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise FOIADataError(f"MuckRock token response was unusable: {exc}") from exc
        access = body.get("access")
        refresh = body.get("refresh")
        if not access:
            raise FOIADataError("MuckRock returned no access token — the auth API may have changed.")
        self._access_token = access
        self._refresh_token = refresh
        self._token_expires_at = time.monotonic() + 300 - _TOKEN_SKEW  # docs: 5-minute access tokens
        return access

    def _authenticate(self) -> str:
        if self._access_token and time.monotonic() < self._token_expires_at:
            return self._access_token
        if self._refresh_token:
            try:
                resp = self._session.post(
                    MUCKROCK_REFRESH_URL, json={"refresh": self._refresh_token}, timeout=30
                )
                resp.raise_for_status()
                body = resp.json()
                access = body.get("access")
                if access:
                    self._access_token = access
                    self._token_expires_at = time.monotonic() + 300 - _TOKEN_SKEW
                    return access
            except (requests.RequestException, ValueError):
                pass  # fall through to a fresh login
        return self._login()

    # -- fetch ---------------------------------------------------------

    def get_agencies(self) -> list[Agency]:
        agencies: list[Agency] = []
        url = f"{MUCKROCK_BASE}/agencies/"
        params = {"jurisdiction__level": "federal", "page_size": _PAGE_SIZE, "format": "json"}
        while url:
            headers = {"Authorization": f"Bearer {self._authenticate()}"}
            try:
                resp = self._session.get(url, params=params, headers=headers, timeout=30)
            except requests.RequestException as exc:
                raise FOIADataError(f"MuckRock agencies request failed: {exc}") from exc
            if resp.status_code in (401, 403):
                raise FOIADataError(f"MuckRock refused the agencies request (HTTP {resp.status_code}).")
            try:
                resp.raise_for_status()
                body = resp.json()
            except (requests.RequestException, ValueError) as exc:
                raise FOIADataError(f"MuckRock agencies response was unusable: {exc}") from exc
            for raw in body.get("results", []):
                agencies.append(self._to_agency(raw))
            url = body.get("next")
            params = None  # `next` is a full URL that already carries the query string

        if not agencies:
            raise FOIADataError("MuckRock returned no federal agencies.")
        return agencies

    @staticmethod
    def _to_agency(raw: dict) -> Agency:
        jurisdiction = raw.get("jurisdiction") or {}
        department = (
            jurisdiction.get("name") if isinstance(jurisdiction, dict) else None
        ) or raw.get("parent") or ""
        return Agency(
            agency_id=str(raw.get("id", "")),
            name=raw.get("name", ""),
            department=str(department),
            response_days_avg=raw.get("average_response_time"),
            backlog_count=raw.get("backlog") if "backlog" in raw else None,
            total_requests=int(raw.get("number_requests") or 0),
            source=MuckRockSource.source_id,
        )


def get_agencies(use_fixture: bool = False) -> list[Agency]:
    """Fixture agencies, or a live MuckRock pull when credentials exist.

    Mirrors patentpulse's `sources.py`: the fixture is used whenever
    `use_fixture` is set, or when live credentials aren't in the environment
    — never a silent fallback after a live attempt fails.
    """
    if use_fixture or not MuckRockSource.credentials_present():
        return FixtureSource().get_agencies()
    return MuckRockSource().get_agencies()
