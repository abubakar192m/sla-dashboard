"""Flask SLA dashboard: a one-page view of ticket SLA health.

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000

The dashboard reads the bundled tickets.csv (a fixed October 2026
snapshot, so at later dates its open tickets read as breached), or the
file named by the TICKETS_CSV environment variable. Open
http://127.0.0.1:5000/?demo=1 instead for sample tickets generated
relative to the current time, with a mix of SLA statuses.

Query parameters (dashboard and /api/tickets):
    demo=1                      relative demo data instead of the CSV
    owner, priority, channel    filter tickets (case-insensitive)
    overall                     filter by SLA state (breached, at_risk, ...)

Invalid ticket data (unknown priority, bad dates, missing columns,
duplicate ids) is shown as a clear error instead of crashing.
"""

import os
from datetime import datetime

from flask import Flask, jsonify, render_template, request

from sla import (
    DEFAULT_TICKETS_PATH,
    FILTER_FIELDS,
    OVERALL_STATES,
    TIMESTAMP_FORMAT,
    demo_tickets,
    evaluate,
    filter_tickets,
    load_tickets,
    sort_tickets,
    summarise,
)

app = Flask(__name__)


def tickets_path():
    return os.environ.get("TICKETS_CSV") or DEFAULT_TICKETS_PATH


def _is_demo():
    return request.args.get("demo", "").lower() in ("1", "true", "yes")


def _criteria():
    return {k: request.args.get(k, "").strip() for k in FILTER_FIELDS}


def _evaluate_request(now):
    """Load + evaluate tickets for the current request.

    Returns (all_evaluated, None) or (None, error message).
    """
    try:
        rows = demo_tickets(now) if _is_demo() else load_tickets(tickets_path())
        return [evaluate(row, now) for row in rows], None
    except FileNotFoundError:
        return None, f"tickets file not found: {tickets_path()}"
    except ValueError as exc:
        return None, str(exc)


@app.route("/")
def dashboard():
    now = datetime.now()
    evaluated, error = _evaluate_request(now)
    if error:
        return render_template("error.html", error=error), 500

    criteria = _criteria()
    tickets = sort_tickets(filter_tickets(evaluated, **criteria))
    options = {
        "owner": sorted({t["owner"] for t in evaluated}),
        "priority": sorted({t["priority"] for t in evaluated}),
        "channel": sorted({t["channel"] for t in evaluated}),
        "overall": list(OVERALL_STATES),
    }
    return render_template(
        "dashboard.html",
        tickets=tickets,
        s=summarise(tickets),
        total_unfiltered=len(evaluated),
        filtered=any(criteria.values()),
        criteria=criteria,
        options=options,
        now=now.strftime(TIMESTAMP_FORMAT),
        demo=_is_demo(),
    )


@app.route("/api/tickets")
def api_tickets():
    """JSON: summary + evaluated tickets, honouring demo/filter params."""
    now = datetime.now()
    evaluated, error = _evaluate_request(now)
    if error:
        return jsonify({"error": error}), 500
    tickets = sort_tickets(filter_tickets(evaluated, **_criteria()))
    return jsonify({
        "as_of": now.strftime(TIMESTAMP_FORMAT),
        "demo": _is_demo(),
        "summary": summarise(tickets),
        "tickets": tickets,
    })


if __name__ == "__main__":
    app.run(debug=False)
