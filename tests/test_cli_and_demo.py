from datetime import datetime
from pathlib import Path

import pytest

import app as dashboard_app
import sla_report
from sla import demo_tickets, evaluate, summarise

ROOT = Path(__file__).resolve().parent.parent

HEADER = ("id,title,priority,channel,created_at,first_response_at,"
          "resolved_at,status,owner\n")


def _row(**overrides):
    row = {
        "id": "9", "title": "Test", "priority": "P2", "channel": "email",
        "created_at": "2026-10-26 09:00", "first_response_at": "2026-10-26 09:30",
        "resolved_at": "2026-10-26 12:00", "status": "resolved", "owner": "Bassam",
    }
    row.update(overrides)
    return row


def test_now_without_filename_uses_default_tickets_csv(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert sla_report.main(["--now", "2026-10-28 10:30"]) == 0
    out = capsys.readouterr().out
    assert "SLA report as of 2026-10-28 10:30" in out
    assert "'breached': 6" in out


def test_unknown_priority_is_clear_value_error_with_ticket_id():
    with pytest.raises(ValueError, match=r"ticket 9: unknown priority 'P9'"):
        evaluate(_row(priority="P9"), datetime(2026, 10, 28, 10, 30))


def test_unknown_priority_cli_returns_nonzero_with_clear_error(tmp_path, capsys):
    path = tmp_path / "tickets.csv"
    path.write_text(
        HEADER + "9,Test,P9,email,2026-10-26 09:00,,,open,Bassam\n",
        encoding="utf-8")
    assert sla_report.main([str(path)]) != 0
    err = capsys.readouterr().err
    assert "ticket 9" in err and "unknown priority 'P9'" in err


def test_bad_date_and_missing_column_are_clear_errors(tmp_path, capsys):
    with pytest.raises(ValueError, match=r"ticket 9: invalid created_at"):
        evaluate(_row(created_at="26/10/2026"), datetime(2026, 10, 28))

    path = tmp_path / "tickets.csv"
    path.write_text("id,title,priority\n9,Test,P2\n", encoding="utf-8")
    assert sla_report.main([str(path)]) != 0
    assert "missing required column(s)" in capsys.readouterr().err


def test_demo_tickets_relative_statuses_are_mixed_not_all_breached():
    # A date far from the October 2026 sample proves the data is relative.
    now = datetime(2031, 3, 15, 12, 0)
    evaluated = [evaluate(row, now) for row in demo_tickets(now)]
    summary = summarise(evaluated)
    assert summary["by_overall"] == {
        "met": 1, "on_track": 2, "at_risk": 2, "breached": 2, "missing": 1,
    }
    assert summary["by_overall"]["breached"] < summary["total"]


def test_demo_cli(capsys):
    assert sla_report.main(["--demo", "--now", "2031-03-15 12:00"]) == 0
    out = capsys.readouterr().out
    assert "Demo data" in out
    assert "'met': 1" in out and "'missing': 1" in out


def test_dashboard_demo_route_shows_mixed_statuses(monkeypatch):
    class FixedDatetime:
        @staticmethod
        def now():
            return datetime(2031, 3, 15, 12, 0)

    monkeypatch.setattr(dashboard_app, "datetime", FixedDatetime)
    response = dashboard_app.app.test_client().get("/?demo=1")
    assert response.status_code == 200
    content = response.get_data(as_text=True)
    assert "Demo data" in content
    assert "met: 1" in content
    assert "breached: 2" in content
    assert "missing evidence: 1" in content
