"""Local-only tracker for FOIA requests the user personally files -- not
MuckRock's aggregate data. Single-user, no accounts: a JSON list on disk,
same snapshot-caching pattern as `cli.py`'s `fetch` command.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path

STORE_PATH = Path.home() / ".cache" / "foiatracker" / "my_requests.json"

VALID_STATUSES = {"filed", "acknowledged", "in_progress", "completed", "denied", "appealed"}


class RequestStoreError(Exception):
    """Raised on a bad request_id, an invalid status, or an unreadable store."""


@dataclass
class MyRequest:
    request_id: str
    agency_id: str
    agency_name: str
    topic: str
    status: str
    filed_date: str
    notes: str
    created_at: str
    updated_at: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> MyRequest:
        known = {f: data.get(f) for f in cls.__dataclass_fields__}
        return cls(**known)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load(path: Path | None = None) -> list[MyRequest]:
    path = path or STORE_PATH
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise RequestStoreError(f"The request store at {path} is unreadable ({exc}).") from exc
    return [MyRequest.from_dict(r) for r in data]


def _save(requests_: list[MyRequest], path: Path | None = None) -> None:
    path = path or STORE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([r.to_dict() for r in requests_], indent=1))


def add_request(
    agency_id: str,
    agency_name: str,
    topic: str,
    filed_date: str | None = None,
    notes: str = "",
    path: Path | None = None,
) -> MyRequest:
    now = _now()
    record = MyRequest(
        request_id=str(uuid.uuid4()),
        agency_id=agency_id,
        agency_name=agency_name,
        topic=topic,
        status="filed",
        filed_date=filed_date or date.today().isoformat(),
        notes=notes,
        created_at=now,
        updated_at=now,
    )
    requests_ = _load(path)
    requests_.append(record)
    _save(requests_, path)
    return record


def list_requests(status: str | None = None, path: Path | None = None) -> list[MyRequest]:
    requests_ = _load(path)
    if status:
        requests_ = [r for r in requests_ if r.status == status]
    return requests_


def update_status(
    request_id: str, new_status: str, notes: str | None = None, path: Path | None = None
) -> MyRequest:
    if new_status not in VALID_STATUSES:
        raise RequestStoreError(
            f"'{new_status}' isn't a valid status. Choose one of: {', '.join(sorted(VALID_STATUSES))}."
        )
    requests_ = _load(path)
    for record in requests_:
        if record.request_id == request_id:
            record.status = new_status
            if notes is not None:
                record.notes = notes
            record.updated_at = _now()
            _save(requests_, path)
            return record
    raise RequestStoreError(f"No request found with id '{request_id}'.")
