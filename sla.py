"""SLA logic for the ticket dashboard.

Each priority has a first-response target and a resolution target, in
hours on the SLA clock. By default every hour counts (24/7); pass a
``business_hours.BusinessCalendar`` to ``evaluate`` to count only
working hours on working days, skipping holidays. A ticket is:

- "breached"  -- a target deadline has passed without the event happening
- "at_risk"   -- the deadline is within 25% of its window and still open
- "on_track"  -- still open, with every pending deadline comfortably ahead
- "met"       -- resolved inside both targets
- "missing"   -- the ticket is closed but the timestamp that would
  prove a leg was met is absent, so it cannot be counted as met

A ticket is *closed* if it has a ``resolved_at`` timestamp or its status
is one of ``CLOSED_STATUSES`` (compared case-insensitively).

Invalid input (unknown priority, unparseable dates, missing columns or
required values, duplicate ticket ids) raises ValueError naming the
ticket and the problem, instead of leaking a bare KeyError/datetime
error to the caller.
"""

import csv
from datetime import datetime, timedelta
from pathlib import Path

from business_hours import ALWAYS_ON

# priority -> (first-response target hours, resolution target hours)
SLA_TARGETS = {
    "P1": (1, 4),
    "P2": (4, 24),
    "P3": (8, 48),
    "P4": (24, 120),
}

AT_RISK_FRACTION = 0.25  # last quarter of the window counts as at-risk

# Status values (lower-cased, stripped) that mean the ticket is finished.
CLOSED_STATUSES = frozenset({"resolved", "closed", "done", "solved"})

# Display / sort order: most urgent first.
OVERALL_STATES = ("breached", "missing", "at_risk", "on_track", "met")
OVERALL_ORDER = {state: i for i, state in enumerate(OVERALL_STATES)}

REQUIRED_COLUMNS = (
    "id", "title", "priority", "channel", "created_at",
    "first_response_at", "resolved_at", "status", "owner",
)

# Columns that must be present *and* non-empty. first_response_at /
# resolved_at may legitimately be empty (event has not happened yet).
REQUIRED_VALUES = ("id", "title", "priority", "channel", "created_at",
                   "status", "owner")

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M"

# The bundled sample, resolved next to this file so the CLI, dashboard
# and tests work from any working directory.
DEFAULT_TICKETS_PATH = Path(__file__).resolve().with_name("tickets.csv")


def validate_columns(fieldnames):
    """Raise ValueError if a CSV header lacks any required column."""
    if not fieldnames:
        raise ValueError(
            "missing required column(s): " + ", ".join(REQUIRED_COLUMNS)
            + " (the file has no header row)"
        )
    present = {str(c).strip() for c in fieldnames}
    missing = [c for c in REQUIRED_COLUMNS if c not in present]
    if missing:
        raise ValueError(
            "missing required column(s): " + ", ".join(missing)
            + " (expected columns: " + ", ".join(REQUIRED_COLUMNS) + ")"
        )


def check_unique_ids(rows):
    """Raise ValueError if two rows share a ticket id."""
    seen = set()
    for row in rows:
        ticket_id = str(row.get("id") or "").strip()
        if not ticket_id:
            continue  # reported as a missing value by evaluate()
        if ticket_id in seen:
            raise ValueError(f"ticket {ticket_id}: duplicate ticket id")
        seen.add(ticket_id)


def load_tickets(path=None):
    """Read and validate a tickets CSV, returning a list of row dicts.

    ``path`` defaults to the bundled tickets.csv next to this module.
    Files saved by Excel as "CSV UTF-8" start with a byte-order mark;
    ``utf-8-sig`` strips it so the first column is still named ``id``.
    Header names are stripped of surrounding whitespace.

    Raises FileNotFoundError for a missing file and ValueError for a
    file that is not UTF-8, lacks required columns or repeats an id.
    """
    path = Path(path) if path is not None else DEFAULT_TICKETS_PATH
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            validate_columns(reader.fieldnames)
            rows = [
                {str(k).strip(): v for k, v in row.items() if k is not None}
                for row in reader
            ]
    except UnicodeDecodeError:
        raise ValueError(
            f"{path.name} is not valid UTF-8 text (save it as 'CSV UTF-8')"
        ) from None
    check_unique_ids(rows)
    return rows


def parse_ts(value, field="timestamp", ticket_id=None):
    """Parse 'YYYY-MM-DD HH:MM' or return None for an empty cell.

    A non-empty value in any other shape raises ValueError naming the
    ticket and field, rather than a bare strptime error.
    """
    if value is None or str(value).strip() == "":
        return None
    try:
        return datetime.strptime(str(value).strip(), TIMESTAMP_FORMAT)
    except ValueError:
        where = f"ticket {ticket_id}: " if ticket_id is not None else ""
        raise ValueError(
            f"{where}invalid {field} {str(value).strip()!r} "
            f"(expected 'YYYY-MM-DD HH:MM')"
        ) from None


def format_duration(delta):
    """Render a timedelta as a compact countdown, e.g. '2h 15m' or '3d 4h'.

    Negative durations are shown as 'overdue <duration>'.
    """
    minutes = int(delta.total_seconds() // 60)
    prefix = ""
    if minutes < 0:
        prefix, minutes = "overdue ", -minutes
    days, rem = divmod(minutes, 24 * 60)
    hours, mins = divmod(rem, 60)
    if days:
        text = f"{days}d {hours}h"
    elif hours:
        text = f"{hours}h {mins}m"
    else:
        text = f"{mins}m"
    return prefix + text


def evaluate(ticket, now, calendar=ALWAYS_ON):
    """Return a dict with SLA status for one ticket row (dict of strings).

    ``calendar`` decides which hours count toward the SLA targets:
    ``ALWAYS_ON`` (default, every hour) or a
    ``business_hours.BusinessCalendar`` (working hours only). Deadlines
    and the at-risk point are computed on that clock; ``time_left`` is
    wall-clock time until the next deadline.

    Raises ValueError (naming the ticket id) for a missing column or
    required value, an unknown priority, or an unparseable /
    out-of-order timestamp.
    """
    ticket_id = str(ticket.get("id") or "<unknown>").strip() or "<unknown>"

    missing = [c for c in REQUIRED_COLUMNS if c not in ticket]
    if missing:
        raise ValueError(
            f"ticket {ticket_id}: missing required column(s): "
            + ", ".join(missing)
        )
    for field in REQUIRED_VALUES:
        if ticket[field] is None or str(ticket[field]).strip() == "":
            raise ValueError(f"ticket {ticket_id}: missing value for '{field}'")

    priority = str(ticket["priority"]).strip().upper()
    if priority not in SLA_TARGETS:
        raise ValueError(
            f"ticket {ticket_id}: unknown priority "
            f"{str(ticket['priority']).strip()!r} "
            f"(expected one of {', '.join(SLA_TARGETS)})"
        )
    response_h, resolution_h = SLA_TARGETS[priority]
    created = parse_ts(ticket["created_at"], "created_at", ticket_id)
    first_response = parse_ts(ticket.get("first_response_at"),
                              "first_response_at", ticket_id)
    resolved = parse_ts(ticket.get("resolved_at"), "resolved_at", ticket_id)
    for field, event in (("first_response_at", first_response),
                         ("resolved_at", resolved)):
        if event is not None and event < created:
            raise ValueError(
                f"ticket {ticket_id}: {field} "
                f"{event.strftime(TIMESTAMP_FORMAT)} is before created_at "
                f"{created.strftime(TIMESTAMP_FORMAT)}"
            )

    response_deadline = calendar.add_hours(created, response_h)
    resolution_deadline = calendar.add_hours(created, resolution_h)
    # At risk once the last AT_RISK_FRACTION of the window (on the SLA
    # clock) has started, i.e. after the first (1 - fraction) has elapsed.
    response_risk_from = calendar.add_hours(
        created, response_h * (1 - AT_RISK_FRACTION))
    resolution_risk_from = calendar.add_hours(
        created, resolution_h * (1 - AT_RISK_FRACTION))

    def state(event_time, deadline, risk_from, *, event_required=False):
        if event_time is not None:
            return "met" if event_time <= deadline else "breached"
        if event_required:
            return "missing"
        if now > deadline:
            return "breached"
        if now > risk_from:
            return "at_risk"
        return "on_track"

    status = str(ticket["status"]).strip().lower()
    status_says_closed = status in CLOSED_STATUSES
    # One definition of "closed" used everywhere: a resolution timestamp
    # or a closed-type status.
    is_closed = resolved is not None or status_says_closed

    response_state = state(first_response, response_deadline, response_risk_from,
                           event_required=is_closed)
    resolution_state = state(resolved, resolution_deadline, resolution_risk_from,
                             event_required=status_says_closed)

    if "breached" in (response_state, resolution_state):
        overall = "breached"
    elif "missing" in (response_state, resolution_state):
        overall = "missing"
    elif "at_risk" in (response_state, resolution_state):
        overall = "at_risk"
    elif resolved is not None:
        overall = "met"
    else:
        overall = "on_track"

    # Countdown to the earliest deadline still waiting on an event.
    pending = []
    if not is_closed:
        if first_response is None:
            pending.append(response_deadline)
        if resolved is None:
            pending.append(resolution_deadline)
    next_deadline = min(pending) if pending else None

    return {
        "id": str(ticket["id"]).strip(),
        "title": ticket["title"],
        "priority": priority,
        "channel": str(ticket["channel"]).strip(),
        "status": status,
        "owner": str(ticket["owner"]).strip(),
        "closed": is_closed,
        "response_state": response_state,
        "resolution_state": resolution_state,
        "overall": overall,
        "response_deadline": response_deadline.strftime(TIMESTAMP_FORMAT),
        "resolution_deadline": resolution_deadline.strftime(TIMESTAMP_FORMAT),
        "next_deadline": (next_deadline.strftime(TIMESTAMP_FORMAT)
                          if next_deadline else None),
        "time_left": (format_duration(next_deadline - now)
                      if next_deadline else None),
    }


def _id_sort_key(ticket_id):
    """Numeric ids sort numerically and before non-numeric ones."""
    return (0, int(ticket_id), "") if ticket_id.isdigit() else (1, 0, ticket_id)


def sort_key(evaluated_ticket):
    """Most urgent first: by overall state, then nearest deadline, then id."""
    t = evaluated_ticket
    return (
        OVERALL_ORDER[t["overall"]],
        t["next_deadline"] is None,
        t["next_deadline"] or "",
        _id_sort_key(t["id"]),
    )


def sort_tickets(evaluated):
    """Return evaluated tickets ordered by ``sort_key``."""
    return sorted(evaluated, key=sort_key)


FILTER_FIELDS = ("owner", "priority", "channel", "overall")


def filter_tickets(evaluated, **criteria):
    """Keep tickets matching every non-empty criterion (case-insensitive).

    Accepted keys are ``FILTER_FIELDS``: owner, priority, channel and
    overall (the SLA state). Empty or None values are ignored.
    """
    unknown = set(criteria) - set(FILTER_FIELDS)
    if unknown:
        raise ValueError("unknown filter(s): " + ", ".join(sorted(unknown)))
    active = {k: str(v).strip().lower() for k, v in criteria.items()
              if v is not None and str(v).strip()}
    return [t for t in evaluated
            if all(str(t[k]).lower() == v for k, v in active.items())]


def demo_tickets(now=None):
    """Sample tickets generated relative to ``now`` (default: current time).

    Unlike the fixed October 2026 snapshot in tickets.csv -- which reads
    as all/mostly breached once real time moves past it -- these rows are
    anchored to whenever they are generated, so evaluating them at the
    same ``now`` always yields a mix of statuses:
    1 met, 2 on_track, 2 at_risk, 2 breached, 1 missing.
    """
    now = now or datetime.now()

    def ts(**offset):
        return (now + timedelta(**offset)).strftime(TIMESTAMP_FORMAT)

    def row(id_, title, priority, channel, created, first_response,
            resolved, status, owner):
        return {
            "id": str(id_), "title": title, "priority": priority,
            "channel": channel, "created_at": created,
            "first_response_at": first_response, "resolved_at": resolved,
            "status": status, "owner": owner,
        }

    return [
        row(1, "Invoice PDF shows wrong total", "P2", "email",
            ts(hours=-5), ts(hours=-4, minutes=-30), ts(hours=-2),
            "resolved", "Bassam"),
        row(2, "Login page slow for some users", "P3", "chat",
            ts(hours=-1), ts(minutes=-30), "", "open", "Ayesha"),
        row(3, "Feature request: dark mode", "P4", "email",
            ts(hours=-2), "", "", "open", "Ayesha"),
        row(4, "Bulk import fails on large files", "P2", "email",
            ts(hours=-20), ts(hours=-19), "", "open", "Bassam"),
        row(5, "Account locked after password reset", "P1", "phone",
            ts(minutes=-50), "", "", "open", "Bassam"),
        row(6, "Payment gateway timeout on checkout", "P1", "email",
            ts(hours=-6), ts(hours=-5, minutes=-30), "", "open", "Ayesha"),
        row(7, "Dashboard chart shows stale data", "P2", "chat",
            ts(hours=-30), "", "", "open", "Bassam"),
        row(8, "Weekly report email not received", "P2", "email",
            ts(hours=-10), "", ts(hours=-2), "resolved", "Ayesha"),
    ]


def summarise(evaluated):
    """Aggregate counts + compliance percentages for a list of evaluated tickets."""
    total = len(evaluated)
    by_overall = {k: 0 for k in ("met", "on_track", "at_risk", "breached", "missing")}
    for t in evaluated:
        by_overall[t["overall"]] += 1
    closed = [t for t in evaluated if t["closed"]]
    met_closed = sum(1 for t in closed if t["overall"] == "met")
    return {
        "total": total,
        "by_overall": by_overall,
        "closed": len(closed),
        "open": total - len(closed),
        "closed_sla_met_pct": round(100 * met_closed / len(closed), 1) if closed else 0.0,
    }
