"""SLA logic for the ticket dashboard.

Each priority has a first-response target and a resolution target
(in business hours, simplified here to plain hours so the maths stays
transparent in a portfolio demo). A ticket is:

- "breached"  -- a target deadline has passed without the event happening
- "at_risk"   -- the deadline is within 25% of its window and still open
- "on_track"  -- otherwise, or already resolved inside its targets
- "met"       -- resolved inside both targets
- "missing"   -- the ticket is resolved but the timestamp that would
  prove a leg was met is absent, so it cannot be counted as met

Invalid input (unknown priority, unparseable dates, missing columns or
required values) raises ValueError naming the ticket and the problem,
instead of leaking a bare KeyError/datetime error to the caller.
"""

from datetime import datetime, timedelta

# priority -> (first-response target hours, resolution target hours)
SLA_TARGETS = {
    "P1": (1, 4),
    "P2": (4, 24),
    "P3": (8, 48),
    "P4": (24, 120),
}

AT_RISK_FRACTION = 0.25  # last quarter of the window counts as at-risk

REQUIRED_COLUMNS = (
    "id", "title", "priority", "channel", "created_at",
    "first_response_at", "resolved_at", "status", "owner",
)

# Columns that must be present *and* non-empty. first_response_at /
# resolved_at may legitimately be empty (event has not happened yet).
REQUIRED_VALUES = ("id", "title", "priority", "channel", "created_at",
                   "status", "owner")

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M"


def validate_columns(fieldnames):
    """Raise ValueError if a CSV header lacks any required column."""
    if not fieldnames:
        raise ValueError(
            "missing required column(s): " + ", ".join(REQUIRED_COLUMNS)
            + " (the file has no header row)"
        )
    missing = [c for c in REQUIRED_COLUMNS if c not in fieldnames]
    if missing:
        raise ValueError(
            "missing required column(s): " + ", ".join(missing)
            + " (expected columns: " + ", ".join(REQUIRED_COLUMNS) + ")"
        )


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


def evaluate(ticket, now):
    """Return a dict with SLA status for one ticket row (dict of strings).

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

    response_deadline = created + timedelta(hours=response_h)
    resolution_deadline = created + timedelta(hours=resolution_h)

    def state(event_time, deadline, window_h, *, event_required=False):
        if event_time is not None:
            return "met" if event_time <= deadline else "breached"
        if event_required:
            return "missing"
        if now > deadline:
            return "breached"
        if now > deadline - timedelta(hours=window_h * AT_RISK_FRACTION):
            return "at_risk"
        return "on_track"

    is_resolved = resolved is not None or ticket.get("status") == "resolved"
    response_state = state(first_response, response_deadline, response_h,
                           event_required=is_resolved)
    resolution_state = state(resolved, resolution_deadline, resolution_h,
                             event_required=ticket.get("status") == "resolved")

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

    return {
        "id": ticket["id"],
        "title": ticket["title"],
        "priority": priority,
        "channel": ticket["channel"],
        "status": ticket["status"],
        "owner": ticket["owner"],
        "response_state": response_state,
        "resolution_state": resolution_state,
        "overall": overall,
        "response_deadline": response_deadline.strftime(TIMESTAMP_FORMAT),
        "resolution_deadline": resolution_deadline.strftime(TIMESTAMP_FORMAT),
    }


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
    closed = [t for t in evaluated if t["status"] == "resolved"]
    met_closed = sum(1 for t in closed if t["overall"] == "met")
    return {
        "total": total,
        "by_overall": by_overall,
        "closed": len(closed),
        "open": total - len(closed),
        "closed_sla_met_pct": round(100 * met_closed / len(closed), 1) if closed else 0.0,
    }
