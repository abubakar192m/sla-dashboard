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
pip install -r requirements.txt          # runtime (Flask)
pip install -r requirements-dev.txt      # + pytest and ruff, for development

# Demo report: sample tickets generated relative to the current time, so
# it always shows a mix of met / on_track / at_risk / breached / missing
python sla_report.py --demo

# CLI report on a CSV file (path defaults to the bundled tickets.csv,
# found next to sla_report.py, so this works from any directory)
python sla_report.py
python sla_report.py tickets.csv
python sla_report.py --now "2026-10-28 10:30"
python sla_report.py tickets.csv --now "2026-10-28 10:30"

# Filters (case-insensitive) and machine-readable output
python sla_report.py --owner Bassam --overall breached
python sla_report.py --priority P1 --format csv > p1.csv
python sla_report.py --demo --format json

# Web dashboard
python app.py
# then open http://127.0.0.1:5000        (reads tickets.csv)
# or        http://127.0.0.1:5000/?demo=1 (relative demo data)
# Use another file:  TICKETS_CSV=path/to/tickets.csv python app.py

# Tests and lint
pytest -q
ruff check .
```

> **About the sample data:** `tickets.csv` is a fixed snapshot from
> October 2026. Evaluating it at the current time — weeks or months later —
> correctly shows its still-open tickets as breached, because their
> deadlines have long passed. Use `--now "2026-10-28 10:30"` to reproduce
> the sample output below, or `--demo` / `?demo=1` for sample tickets
> generated relative to whenever you run it.

## Dashboard and API

- **Filters:** owner, priority, channel and SLA state dropdowns. They are
  plain query parameters (`/?owner=Ayesha&overall=breached`), so a
  filtered view can be bookmarked or shared. Summary counts reflect the
  filtered tickets.
- **Time left:** each open ticket shows a countdown to its next pending
  deadline (`2h 15m`), or how long it has been overdue (`overdue 1d 2h`).
  Hover for the exact deadline.
- **Ordering:** most urgent first — breached, missing, at risk, on track,
  met — then by nearest deadline. The CLI uses the same order.
- **JSON API:** `GET /api/tickets` returns `as_of`, `summary` and the
  evaluated `tickets`, and accepts the same `demo` and filter parameters,
  e.g. `/api/tickets?priority=P1&overall=at_risk`.

## Sample output

Demo mode (status counts are the same whenever you run it; only the
report time changes):

```
SLA report as of 2026-12-12 12:06
Demo data: sample tickets generated relative to the report time (not read from a file).
Tickets: 8  |  Open: 6  |  Closed: 2  |  Closed within SLA: 50.0%
Status counts: breached: 2  missing: 1  at risk: 2  on track: 2  met: 1
```

The bundled `tickets.csv` at its snapshot time
(`python sla_report.py --now "2026-10-28 10:30"`):

```
SLA report as of 2026-10-28 10:30
Tickets: 8  |  Open: 5  |  Closed: 3  |  Closed within SLA: 66.7%
Status counts: breached: 6  missing: 0  at risk: 0  on track: 0  met: 2

ID  Priority  Overall   Response  Resolution Time left        Title
2   P2        breached  met       breached   overdue 1d 0h    Login page slow for some users
8   P3        breached  met       breached   overdue 23h 30m  Bulk import fails on large files
5   P1        breached  met       breached   overdue 22h 0m   Account locked after password reset
7   P2        breached  breached  breached   overdue 20h 45m  Dashboard chart shows stale data
4   P4        breached  breached  at_risk    21h 30m          Feature request: dark mode
1   P1        breached  met       breached   -                Payment gateway timeout on checkout
3   P2        met       met       met        -                Invoice PDF shows wrong total
6   P3        met       met       met        -                Weekly report email not received
```

## Files

- `sla.py` — SLA targets, evaluation, CSV loading/validation, sorting,
  filtering, countdowns and demo-data generation (no framework dependency)
- `sla_report.py` — command-line report (`argparse`: optional CSV path,
  `--now`, `--demo`, `--format table|json|csv`, filters)
- `app.py` — Flask dashboard (`/`) and JSON API (`/api/tickets`)
- `templates/` — dashboard and error page HTML
- `tickets.csv` — fixed October 2026 sample dataset of 8 support tickets
- `tests/` — pytest suite for the SLA logic, CLI, demo data, dashboard and API
- `requirements.txt` — Flask (pinned); `requirements-dev.txt` adds pytest
  and ruff (pinned)
- `pyproject.toml` — project metadata and pytest/ruff settings
- `.github/workflows/ci.yml` — runs ruff and pytest on Python 3.10–3.13

## Try your own data

Replace `tickets.csv` with your own tickets keeping the same columns
(`id,title,priority,channel,created_at,first_response_at,resolved_at,status,owner`),
or point the tools at another file (`python sla_report.py my.csv`,
`TICKETS_CSV=my.csv python app.py`). Files saved from Excel as
"CSV UTF-8" work as-is.

- Leave `first_response_at` / `resolved_at` empty for events that have not
  happened yet.
- A ticket counts as **closed** if it has a `resolved_at` time, or its
  `status` is `resolved`, `closed`, `done` or `solved` (any case).
- Priorities must be P1–P4 (any case) and timestamps must be
  `YYYY-MM-DD HH:MM`. Ticket ids must be unique.

Invalid input — an unknown priority, a bad date, a missing column, a
duplicate id, or a file that is not UTF-8 — is reported with a clear error
naming the ticket (for example `error: ticket 9: unknown priority 'P9'
(expected one of P1, P2, P3, P4)`) and a non-zero exit code, instead of a
traceback.

## License

MIT — see `LICENSE`.
