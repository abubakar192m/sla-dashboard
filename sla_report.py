"""CLI report: read tickets.csv, evaluate SLA status, print a summary table.

Usage:
    python sla_report.py [tickets.csv] [--now "2026-10-28 10:30"]
    python sla_report.py --now "2026-10-28 10:30"   # path defaults to tickets.csv
    python sla_report.py --demo                     # sample data relative to now
"""

import argparse
import csv
import sys
from datetime import datetime

from sla import TIMESTAMP_FORMAT, demo_tickets, evaluate, summarise, validate_columns


def load(path):
    """Read a tickets CSV, raising ValueError if required columns are absent."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        validate_columns(reader.fieldnames)
        return list(reader)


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
        help="tickets CSV to read (default: tickets.csv; "
             "not used with --demo)")
    parser.add_argument(
        "--now", type=_parse_now, default=None, metavar='"YYYY-MM-DD HH:MM"',
        help="evaluate as of this time instead of the current time")
    parser.add_argument(
        "--demo", action="store_true",
        help="use sample tickets generated relative to --now/the current "
             "time, so the report always shows a mix of statuses")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.demo and args.path is not None:
        parser.error("--demo cannot be combined with a tickets file path")

    now = args.now or datetime.now()
    try:
        rows = demo_tickets(now) if args.demo else load(args.path or "tickets.csv")
        evaluated = [evaluate(row, now) for row in rows]
    except FileNotFoundError:
        print(f"error: tickets file not found: {args.path or 'tickets.csv'}",
              file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    summary = summarise(evaluated)

    print(f"SLA report as of {now:%Y-%m-%d %H:%M}")
    if args.demo:
        print("Demo data: sample tickets generated relative to the "
              "report time (not read from a file).")
    print(f"Tickets: {summary['total']}  |  Open: {summary['open']}  |  "
          f"Closed: {summary['closed']}  |  Closed within SLA: "
          f"{summary['closed_sla_met_pct']}%")
    print("Status counts:", summary["by_overall"])
    print()
    print(f"{'ID':<4}{'Priority':<10}{'Overall':<10}{'Response':<10}"
          f"{'Resolution':<11}Title")
    for t in sorted(evaluated, key=lambda x: (x["overall"] != "breached",
                                              x["overall"] != "at_risk")):
        print(f"{t['id']:<4}{t['priority']:<10}{t['overall']:<10}"
              f"{t['response_state']:<10}{t['resolution_state']:<11}{t['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
