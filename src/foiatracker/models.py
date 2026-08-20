"""The one record type this tool ranks: a federal agency's FOIA response stats."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Agency:
    agency_id: str
    name: str
    department: str
    response_days_avg: float | None
    backlog_count: int | None
    total_requests: int
    source: str  # "muckrock" | "fixture"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Agency:
        known = {f: data.get(f) for f in cls.__dataclass_fields__}
        known["total_requests"] = int(known.get("total_requests") or 0)
        return cls(**known)
