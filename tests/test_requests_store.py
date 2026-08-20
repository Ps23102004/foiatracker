"""Round-trip tests for the personal FOIA request tracker, temp dir only."""

from __future__ import annotations

import pytest

from foiatracker.requests_store import RequestStoreError, add_request, list_requests, update_status


def test_add_and_list_round_trip(tmp_path):
    path = tmp_path / "my_requests.json"
    record = add_request("42", "Department of Commerce", "trade secrets", path=path)
    assert record.status == "filed"
    assert record.agency_id == "42"
    assert record.filed_date  # defaults to today

    records = list_requests(path=path)
    assert len(records) == 1
    assert records[0].request_id == record.request_id


def test_add_with_explicit_filed_date_and_notes(tmp_path):
    path = tmp_path / "my_requests.json"
    record = add_request(
        "1", "USPTO", "patents", filed_date="2026-01-15", notes="follow up in 30 days", path=path
    )
    assert record.filed_date == "2026-01-15"
    assert record.notes == "follow up in 30 days"


def test_list_filters_by_status(tmp_path):
    path = tmp_path / "my_requests.json"
    a = add_request("1", "Agency A", "topic a", path=path)
    add_request("2", "Agency B", "topic b", path=path)
    update_status(a.request_id, "completed", path=path)

    completed = list_requests(status="completed", path=path)
    filed = list_requests(status="filed", path=path)
    assert [r.request_id for r in completed] == [a.request_id]
    assert len(filed) == 1


def test_update_status_round_trip(tmp_path):
    path = tmp_path / "my_requests.json"
    record = add_request("1", "Agency A", "topic a", path=path)
    updated = update_status(record.request_id, "acknowledged", notes="got a case number", path=path)
    assert updated.status == "acknowledged"
    assert updated.notes == "got a case number"
    assert updated.updated_at != record.updated_at or updated.updated_at >= record.created_at

    reloaded = list_requests(path=path)[0]
    assert reloaded.status == "acknowledged"


def test_update_status_invalid_status_raises(tmp_path):
    path = tmp_path / "my_requests.json"
    record = add_request("1", "Agency A", "topic a", path=path)
    with pytest.raises(RequestStoreError):
        update_status(record.request_id, "bogus-status", path=path)


def test_update_status_missing_request_id_raises(tmp_path):
    path = tmp_path / "my_requests.json"
    add_request("1", "Agency A", "topic a", path=path)
    with pytest.raises(RequestStoreError):
        update_status("does-not-exist", "completed", path=path)


def test_list_requests_empty_store_returns_empty_list(tmp_path):
    path = tmp_path / "my_requests.json"
    assert list_requests(path=path) == []
