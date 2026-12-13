import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HEADER = ("id,title,priority,channel,created_at,first_response_at,"
          "resolved_at,status,owner\n")


def _make_row(**overrides):
    """A valid, resolved-within-SLA P2 ticket row; override any field."""
    row = {
        "id": "9", "title": "Test", "priority": "P2", "channel": "email",
        "created_at": "2026-10-26 09:00", "first_response_at": "2026-10-26 09:30",
        "resolved_at": "2026-10-26 12:00", "status": "resolved", "owner": "Bassam",
    }
    row.update(overrides)
    return row


@pytest.fixture
def make_row():
    return _make_row


@pytest.fixture
def write_csv(tmp_path):
    """Write CSV text (header added unless given) and return its path."""
    def write(body, *, header=HEADER, encoding="utf-8", name="tickets.csv"):
        path = tmp_path / name
        path.write_bytes((header + body).encode(encoding))
        return path
    return write
