from datetime import datetime

import csv

from sla import evaluate, parse_ts, summarise


def load_sample_rows():
    with open("tickets.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_parse_ts_handles_empty_values():
    assert parse_ts("") is None
    assert parse_ts("   ") is None
    assert parse_ts(None) is None


def test_evaluate_and_summarise_with_sample_data():
    now = datetime(2026, 10, 28, 10, 30)
    evaluated = [evaluate(row, now) for row in load_sample_rows()]
    summary = summarise(evaluated)

    assert summary["total"] == 8
    assert summary["open"] == 5
    assert summary["closed"] == 3
    assert summary["closed_sla_met_pct"] == 66.7
    assert summary["by_overall"] == {
        "met": 2,
        "on_track": 0,
        "at_risk": 0,
        "breached": 6,
        "missing": 0,
    }


def _row(**overrides):
    row = {
        "id": "9", "title": "Test", "priority": "P2", "channel": "email",
        "created_at": "2026-10-26 09:00", "first_response_at": "2026-10-26 09:30",
        "resolved_at": "2026-10-26 12:00", "status": "resolved", "owner": "Bassam",
    }
    row.update(overrides)
    return row


def test_resolved_without_first_response_is_missing_not_met():
    now = datetime(2026, 10, 26, 13, 0)
    result = evaluate(_row(first_response_at=""), now)
    assert result["response_state"] == "missing"
    assert result["resolution_state"] == "met"
    assert result["overall"] == "missing"


def test_resolved_status_without_resolved_at_is_missing():
    now = datetime(2026, 10, 26, 13, 0)
    result = evaluate(_row(resolved_at=""), now)
    assert result["resolution_state"] == "missing"
    assert result["overall"] == "missing"


def test_open_without_first_response_before_deadline_is_on_track():
    now = datetime(2026, 10, 26, 10, 0)
    result = evaluate(_row(first_response_at="", resolved_at="",
                           status="open"), now)
    assert result["response_state"] == "on_track"
    assert result["overall"] == "on_track"
