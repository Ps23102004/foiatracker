"""Command-line interface for FOIATracker."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from foiatracker.models import Agency
from foiatracker.muckrock import FOIADataError, MuckRockSource, get_agencies

app = typer.Typer(help="Ranks federal agencies by FOIA response speed so you pick the fastest one.")
console = Console()
error_console = Console(stderr=True)

SNAPSHOT_PATH = Path.home() / ".cache" / "foiatracker" / "snapshot.json"


def _fail(exc: Exception) -> None:
    error_console.print(f"[bold red]Error:[/bold red] {exc}")
    raise typer.Exit(1)


def _tokens(text: str | None) -> set[str]:
    """Lowercase, punctuation-stripped whitespace split — same approach as
    permitpulse's advisor._tokens, just also splitting on punctuation."""
    import re

    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _load_snapshot() -> list[Agency]:
    if not SNAPSHOT_PATH.is_file():
        _fail(FOIADataError("No snapshot cached yet. Run `foiatracker fetch` first."))
    try:
        data = json.loads(SNAPSHOT_PATH.read_text())
    except (OSError, ValueError) as exc:
        _fail(FOIADataError(f"The snapshot at {SNAPSHOT_PATH} is unreadable ({exc}). Delete it and re-fetch."))
    return [Agency.from_dict(a) for a in data]


def find_matching_agencies(agencies: list[Agency], topic: str) -> list[Agency]:
    """Agencies whose name/department share words with `topic`, ranked by overlap count."""
    topic_words = _tokens(topic)
    if not topic_words:
        return []
    scored = []
    for agency in agencies:
        agency_words = _tokens(agency.name) | _tokens(agency.department)
        overlap = len(topic_words & agency_words)
        if overlap > 0:
            scored.append((overlap, agency))
    scored.sort(key=lambda pair: -pair[0])
    return [agency for _, agency in scored]


@app.command()
def fetch() -> None:
    """Pull agencies (live MuckRock if credentials exist, fixture otherwise) and cache them."""
    if not MuckRockSource.credentials_present():
        console.print(
            "[yellow]MUCKROCK_USERNAME/MUCKROCK_PASSWORD not set[/yellow] — loading the "
            "committed sample fixture instead. Real federal agencies, plausible stats, "
            "not a live query."
        )
    try:
        agencies = get_agencies()
    except FOIADataError as exc:
        _fail(exc)
        return
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps([a.to_dict() for a in agencies], indent=1))
    source = agencies[0].source if agencies else "unknown"
    console.print(f"Fetched [bold]{len(agencies)}[/bold] agencies from {source}")


@app.command(name="list")
def list_agencies(
    department: str = typer.Option(None, "--department", help="Substring filter on department"),
    sort: str = typer.Option(None, "--sort", help="Sort column: response|backlog"),
    json_out: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
) -> None:
    """List cached agencies as a table."""
    agencies = _load_snapshot()
    if department:
        needle = department.lower()
        agencies = [a for a in agencies if needle in a.department.lower()]
    if sort == "response":
        agencies = sorted(agencies, key=lambda a: (a.response_days_avg is None, a.response_days_avg))
    elif sort == "backlog":
        agencies = sorted(agencies, key=lambda a: (a.backlog_count is None, a.backlog_count))

    if json_out:
        print(json.dumps([a.to_dict() for a in agencies], indent=2))
        return

    table = Table(title="FOIA agencies")
    table.add_column("Name", style="bold")
    table.add_column("Department", max_width=36)
    table.add_column("Avg response (days)", justify="right")
    table.add_column("Backlog", justify="right")
    table.add_column("Total requests", justify="right")
    for a in agencies:
        table.add_row(
            a.name,
            a.department,
            f"{a.response_days_avg:.1f}" if a.response_days_avg is not None else "—",
            str(a.backlog_count) if a.backlog_count is not None else "—",
            str(a.total_requests),
        )
    console.print(table)


@app.command()
def pick(topic: str = typer.Argument(..., help="Topic to match against agency name/department")) -> None:
    """Recommend the fastest-responding agency whose name/department matches `topic`."""
    agencies = _load_snapshot()
    matches = find_matching_agencies(agencies, topic)
    if not matches:
        _fail(FOIADataError(f"No agencies matched '{topic}'."))
        return

    ranked = [a for a in matches if a.response_days_avg is not None]
    if not ranked:
        console.print(
            f"{len(matches)} agencies match '{topic}', but none have a known average "
            f"response time. Closest name match: {matches[0].name}."
        )
        return
    ranked.sort(key=lambda a: (a.response_days_avg, a.backlog_count if a.backlog_count is not None else 0))
    best = ranked[0]
    console.print(f"[bold]{best.name}[/bold] ({best.department})")
    if len(matches) > 1:
        runner_up = ranked[1] if len(ranked) > 1 else None
        runner_up_note = (
            f" vs {runner_up.name} avg {runner_up.response_days_avg:.0f} days" if runner_up else ""
        )
        console.print(
            f"{len(matches)} agencies match '{topic}' — {best.name} is fastest at "
            f"{best.response_days_avg:.0f} days{runner_up_note}."
        )
    else:
        console.print(f"1 agency matches '{topic}' — {best.name}, avg {best.response_days_avg:.0f} days.")


@app.command()
def serve(port: int = typer.Option(8472, "--port", help="Port to listen on")) -> None:
    """Serve the local web app and GET /api/list, /api/pick."""
    from foiatracker.server import main as serve_main

    serve_main(port=port)


if __name__ == "__main__":
    app()
