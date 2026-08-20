"""One-off spike: does a MUCKROCK_API_TOKEN clear auth for a server-to-server read?

Run directly: `python -m foiatracker.spike_muckrock_auth`

Per the build spec, this hits `api_v2/agency/` with a `Token` header exactly as
specified, and reports status + first agencies (or the error) so the decision
gate is visible before muckrock.py is written for real. See the docstring at
the bottom of this file (`SPIKE RESULT`) for what actually came back.
"""

from __future__ import annotations

import os

import requests

URL = "https://www.muckrock.com/api_v2/agency/?limit=5&jurisdiction__level=federal"


def run() -> None:
    token = os.environ.get("MUCKROCK_API_TOKEN", "test-token")
    session = requests.Session()
    session.headers.update({"Authorization": f"Token {token}"})
    try:
        resp = session.get(URL, timeout=15)
    except requests.RequestException as exc:
        print(f"Request failed before a response came back: {exc}")
        return

    print(f"Status: {resp.status_code}")
    if resp.status_code == 200:
        try:
            agencies = resp.json().get("results", [])
        except ValueError:
            print("200 but body was not JSON — unexpected.")
            return
        for a in agencies[:2]:
            print(f"  - {a.get('name')}")
    else:
        print(f"Error body: {resp.text[:300]}")


if __name__ == "__main__":
    run()


# -- SPIKE RESULT (run 2026-08-20, no real MUCKROCK_API_TOKEN available) --
#
# `GET https://www.muckrock.com/api_v2/agency/?limit=5&jurisdiction__level=federal`
# -> HTTP 404, plain Django "Page Not Found" HTML. Not a Cloudflare block, not
# an auth error — the URL is wrong. `/api_v2/agency/` (singular) does not
# exist.
#
# Follow-up curls against the real API (see build notes) found:
#   - `GET https://www.muckrock.com/api_v2/` (no auth) -> 200, lists the real
#     endpoints. The correct one is `agencies` (plural):
#     `https://www.muckrock.com/api_v2/agencies/`.
#   - `GET .../api_v2/agencies/` -> HTTP 401 `{"detail": "Authentication
#     credentials were not provided."}`, `WWW-Authenticate: Bearer realm="api"`.
#     No Cloudflare bot-block anywhere in this path — it is a clean DRF API.
#   - Per MuckRock's own docs (muckrock.com/api/), auth is NOT a static
#     `Authorization: Token <value>` header. It's short-lived OAuth2 JWTs:
#     POST username+password to `https://accounts.muckrock.com/api/token/` to
#     get a 5-minute access token + a refresh token, then refresh via
#     `https://accounts.muckrock.com/api/refresh/`. A single long-lived env
#     var token, as this spike (and the original spec) assumed, does not map
#     onto this auth model at all.
#   - The legacy `api_v1` endpoint (`.../api_v1/agency/`) *does* accept a
#     static `Authorization: Token <key>` header (confirmed against a real
#     MuckRock export script, `API-examples/export_agency_stats.py`) and
#     returns the same clean 401 "Invalid token" for a bad key — no
#     Cloudflare block there either. But it's the deprecated version, and its
#     field set (id/name/slug/status/average_response_time/fee_rate/
#     success_rate/number_requests/...) isn't confirmed to still match the
#     live schema.
#
# DECISION: no Cloudflare gate exists — auth is a normal DRF/JWT flow. But
# there is no real MUCKROCK_API_TOKEN available to this build (that requires
# registering a MuckRock account, a human step), and the token shape the spec
# assumed doesn't exist on the current API. Ship path for this build:
# fixture-only. `muckrock.py` still implements the real v2 JWT flow against
# `MUCKROCK_USERNAME`/`MUCKROCK_PASSWORD` (not `MUCKROCK_API_TOKEN` — that env
# var name doesn't correspond to anything real) so `fetch` works the moment
# real credentials exist, but it is UNVERIFIED against a live account, same
# discipline as patentpulse's EpoOpsSource.
