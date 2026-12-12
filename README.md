# Support SLA Dashboard

A small operations tool that tracks whether support tickets meet their
service-level agreements (SLAs). It reads tickets from a CSV file, evaluates
first-response and resolution targets per priority, and shows the result two
ways: a command-line report and a one-page Flask dashboard.

Built with **Python, Flask, HTML/CSS** — skills on the resume, nothing extra
claimed.

## How SLA status is decided

| Priority | First response target | Resolution target |
|----------|----------------------|-------------------|
| P1 | 1 hour | 4 hours |
| P2 | 4 hours | 24 hours |
| P3 | 8 hours | 48 hours |
| P4 | 24 hours | 120 hours |

A ticket is **breached** if a deadline passed without the event, **at risk**
if it is inside the last 25% of its window and still open, **on track**
otherwise, **met** if it was resolved inside both targets, and **missing**
if it is resolved but a timestamp that would prove a leg was met is absent.

## How to run

```bash
pip install -r requirements.txt

# Demo report: sample tickets generated relative to the current time, so
# it always shows a mix of met / on_track / at_risk / breached / missing
python sla_report.py --demo

# CLI report on a CSV file (path defaults to tickets.csv)
python sla_report.py
python sla_report.py tickets.csv
python sla_report.py --now "2026-10-28 10:30"
python sla_report.py tickets.csv --now "2026-10-28 10:30"

# Web dashboard
python app.py
# then open http://127.0.0.1:5000        (reads tickets.csv)
# or        http://127.0.0.1:5000/?demo=1 (relative demo data)
```

> **About the sample data:** `tickets.csv` is a fixed snapshot from
> October 2026. Evaluating it at the current time — weeks or months later —
> correctly shows its still-open tickets as breached, because their
> deadlines have long passed. Use `--now "2026-10-28 10:30"` to reproduce
> the sample output below, or `--demo` / `?demo=1` for sample tickets
> generated relative to whenever you run it.

## Sample output

Demo mode (status counts are the same whenever you run it; only the
report time changes):

```
SLA report as of 2026-12-12 12:06
Demo data: sample tickets generated relative to the report time (not read from a file).
Tickets: 8  |  Open: 6  |  Closed: 2  |  Closed within SLA: 50.0%
Status counts: {'met': 1, 'on_track': 2, 'at_risk': 2, 'breached': 2, 'missing': 1}
```

The bundled `tickets.csv` at its snapshot time
(`python sla_report.py --now "2026-10-28 10:30"`):

```
SLA report as of 2026-10-28 10:30
Tickets: 8  |  Open: 5  |  Closed: 3  |  Closed within SLA: 66.7%
Status counts: {'met': 2, 'on_track': 0, 'at_risk': 0, 'breached': 6, 'missing': 0}

ID  Priority  Overall   Response  Resolution Title
1   P1        breached  met       breached   Payment gateway timeout on checkout
2   P2        breached  met       breached   Login page slow for some users
4   P4        breached  breached  at_risk    Feature request: dark mode
5   P1        breached  met       breached   Account locked after password reset
7   P2        breached  breached  breached   Dashboard chart shows stale data
8   P3        breached  met       breached   Bulk import fails on large files
3   P2        met       met       met        Invoice PDF shows wrong total
6   P3        met       met       met        Weekly report email not received
```

## Files

- `sla.py` — SLA targets, evaluation, input validation and demo-data
  generation (no framework dependency)
- `sla_report.py` — command-line report (`argparse`: optional CSV path,
  `--now`, `--demo`)
- `app.py` — Flask dashboard (breached/at-risk tickets sorted first;
  `?demo=1` for relative demo data)
- `tickets.csv` — fixed October 2026 sample dataset of 8 support tickets
- `tests/` — pytest suite for the SLA logic, CLI, demo data and dashboard
- `requirements.txt` — Flask and pytest (pinned)

## Try your own data

Replace `tickets.csv` with your own tickets keeping the same columns
(`id,title,priority,channel,created_at,first_response_at,resolved_at,status,owner`).
Leave `first_response_at` / `resolved_at` empty for events that have not
happened yet. Priorities must be P1–P4 and timestamps must be
`YYYY-MM-DD HH:MM`. Invalid input — an unknown priority, a bad date, or a
missing column — is reported with a clear error naming the ticket (for
example `error: ticket 9: unknown priority 'P9' (expected one of P1, P2,
P3, P4)`) and a non-zero exit code, instead of a traceback.

## License

MIT — see `LICENSE`.
