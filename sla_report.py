"""CLI report: read tickets.csv, evaluate SLA status, print a summary.

Usage:
    python sla_report.py [tickets.csv] [--now "2026-10-28 10:30"]
    python sla_report.py --now "2026-10-28 10:30"   # path defaults to tickets.csv
    python sla_report.py --demo                     # sample data relative to now
    python sla_report.py --format json              # machine-readable output
    python sla_report.py --owner Bassam --overall breached
"""

import argparse
import csv
import json
import sys
from datetime import datetime

from sla import (
    DEFAULT_TICKETS_PATH,
    OVERALL_STATES,
    SLA_TARGETS,
    TIMESTAMP_FORMAT,
    demo_tickets,
    evaluate,
    filter_tickets,
    load_tickets,
    sort_tickets,
    summarise,
)

# Columns written by --format csv, in order.
CSV_COLUMNS = (
    "id", "title", "priority", "channel", "owner", "status", "closed",
    "overall", "response_state", "resolution_state", "response_deadline",
    "resolution_deadline", "next_deadline", "time_left",
)

# Back-compat alias: earlier versions exposed sla_report.load(path).
load = load_tickets


def _parse_now(value):
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"invalid --now value {value!r} (expected 'YYYY-MM-DD HH:MM')"
        ) from None


def build_parser():
    parser = argparse.ArgumentParser(
        description="Report SLA status for support tickets in a CSV file.")
    parser.add_argument(
        "path", nargs="?", default=None,
        help="tickets CSV to read (default: the bundled tickets.csv; "
             "not used with --demo)")
    parser.add_argument(
        "--now", type=_parse_now, default=None, metavar='"YYYY-MM-DD HH:MM"',
        help="evaluate as of this time instead of the current time")
    parser.add_argument(
        "--demo", action="store_true",
        help="use sample tickets generated relative to --now/the current "
             "time, so the report always shows a mix of statuses")
    parser.add_argument(
        "--format", choices=("table", "json", "csv"), default="table",
        help="output format (default: table)")
    filters = parser.add_argument_group("filters (case-insensitive)")
    filters.add_argument("--owner", help="only tickets owned by this person")
    filters.add_argument("--priority", choices=list(SLA_TARGETS),
                         type=str.upper, help="only tickets of this priority")
    filters.add_argument("--channel", help="only tickets from this channel")
    filters.add_argument("--overall", choices=OVERALL_STATES, type=str.lower,
                         help="only tickets in this SLA state")
    return parser


def format_counts(by_overall):
    """'breached: 6  missing: 0  at risk: 0 ...' in urgency order."""
    return "  ".join(f"{state.replace('_', ' ')}: {by_overall[state]}"
                     for state in OVERALL_STATES)


def print_table(tickets, summary, now, demo, out=None):
    out = out or sys.stdout
    print(f"SLA report as of {now:%Y-%m-%d %H:%M}", file=out)
    if demo:
        print("Demo data: sample tickets generated relative to the "
              "report time (not read from a file).", file=out)
    print(f"Tickets: {summary['total']}  |  Open: {summary['open']}  |  "
          f"Closed: {summary['closed']}  |  Closed within SLA: "
          f"{summary['closed_sla_met_pct']}%", file=out)
    print("Status counts:", format_counts(summary["by_overall"]), file=out)
    print(file=out)
    id_w = max([2] + [len(t["id"]) for t in tickets]) + 2
    print(f"{'ID':<{id_w}}{'Priority':<10}{'Overall':<10}{'Response':<10}"
          f"{'Resolution':<11}{'Time left':<17}Title", file=out)
    for t in tickets:
        print(f"{t['id']:<{id_w}}{t['priority']:<10}{t['overall']:<10}"
              f"{t['response_state']:<10}{t['resolution_state']:<11}"
              f"{t['time_left'] or '-':<17}{t['title']}", file=out)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.demo and args.path is not None:
        parser.error("--demo cannot be combined with a tickets file path")

    now = args.now or datetime.now()
    path = args.path or DEFAULT_TICKETS_PATH
    try:
        rows = demo_tickets(now) if args.demo else load_tickets(path)
        evaluated = [evaluate(row, now) for row in rows]
    except FileNotFoundError:
        print(f"error: tickets file not found: {path}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    tickets = sort_tickets(filter_tickets(
        evaluated, owner=args.owner, priority=args.priority,
        channel=args.channel, overall=args.overall))
    summary = summarise(tickets)

    if args.format == "json":
        json.dump({"as_of": now.strftime(TIMESTAMP_FORMAT), "demo": args.demo,
                   "summary": summary, "tickets": tickets},
                  sys.stdout, indent=2)
        print()
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=CSV_COLUMNS,
                                extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(tickets)
    else:
        print_table(tickets, summary, now, args.demo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
