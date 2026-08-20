# FOIATracker

Ranks federal agencies by FOIA response speed so a filer picks the
fastest-responding agency for their topic instead of guessing.

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

```bash
foiatracker fetch                          # cache agency data (fixture unless MuckRock creds are set)
foiatracker list                            # table of agencies
foiatracker list --department Justice       # substring filter
foiatracker list --sort response --json     # sorted, machine-readable
foiatracker pick "patent"                   # fastest-responding agency matching a topic
foiatracker serve                           # http://localhost:8472, GET /api/list, GET /api/pick?topic=
```

## Data source

`fetch` uses a bundled fixture of ~30 real federal agencies with plausible
historical FOIA-response stats by default. Live MuckRock data switches on
automatically once `MUCKROCK_USERNAME` and `MUCKROCK_PASSWORD` (a free
MuckRock account's login) are both set — MuckRock's API authenticates via
account login, not a static API key.

**Spike note:** the original plan assumed a static `MUCKROCK_API_TOKEN`
header. Testing the live API found that path doesn't exist — no Cloudflare
block, but the auth is short-lived OAuth2 JWTs requiring a real account login.
`src/foiatracker/muckrock.py`'s module docstring and
`src/foiatracker/spike_muckrock_auth.py` have the full trace. The live path in
`MuckRockSource` is written to MuckRock's documented API but has not been run
against a live account (no credentials were available during this build) —
same "documented but unverified" discipline as the sibling repos' EPO OPS
client.

Every record's `source` field says `"fixture"` or `"muckrock"` so it's never
ambiguous which one produced a given number. Fields are `None` rather than a
guess when MuckRock (or the fixture) has no stat for an agency.

## AI feature

`src/foiatracker/ai.py` / `ai_backend.py` are stubbed (`summarize_agency`
returns `"No summarize yet"`). The CLI and server work fully without them;
wiring a real local-Ollama summarizer (matching permitpulse's
`ai_backend.py`) is a follow-up if time allows.

## Web UI

`foiatracker serve` serves a static dashboard from `web/` (`app.html` +
`app.js` + `web/lib`, `web/sections`) that calls `/api/list` and
`/api/pick?topic=` from the browser — a sortable leaderboard table with a
department filter, and a topic search box that renders the recommended
agency. It only ever renders what those two endpoints return (fixture data
until real MuckRock credentials are set); errors and empty results render
honest states rather than sample/mock data.

## Tests

```bash
pytest
```

All tests run against the bundled fixture — no network access required.
