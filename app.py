"""Flask SLA dashboard: a one-page view of ticket SLA health.

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000

The dashboard reads tickets.csv (a fixed October 2026 snapshot, so at
later dates its open tickets read as breached). Open
http://127.0.0.1:5000/?demo=1 instead for sample tickets generated
relative to the current time, with a mix of SLA statuses. Invalid
ticket data (unknown priority, bad dates, missing columns) is shown as
a clear error page instead of crashing.
"""

import csv
import html
from datetime import datetime

from flask import Flask, render_template_string, request

from sla import demo_tickets, evaluate, summarise, validate_columns

app = Flask(__name__)

TEMPLATE = """
<!doctype html>
<html><head><meta charset="utf-8"><title>SLA Dashboard</title>
<style>
body { font-family: system-ui, sans-serif; max-width: 900px; margin: 2rem auto; }
.badge { padding: 2px 8px; border-radius: 12px; color: #fff; font-size: 0.85em; }
.met { background: #2e7d32; } .on_track { background: #1565c0; }
.at_risk { background: #ef6c00; } .breached { background: #c62828; }
.missing { background: #616161; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid #ddd; padding: 8px; text-align: left; }
</style></head>
<body>
<h1>Support SLA Dashboard</h1>
{% if demo %}<p>Demo data: sample tickets generated relative to the
current time (not read from a file).</p>{% endif %}
<p>As of {{ now }} &mdash; {{ s.total }} tickets, {{ s.open }} open,
{{ s.closed }} closed, {{ s.closed_sla_met_pct }}% of closed tickets met SLA.</p>
<p>
  <span class="badge met">met: {{ s.by_overall.met }}</span>
  <span class="badge on_track">on track: {{ s.by_overall.on_track }}</span>
  <span class="badge at_risk">at risk: {{ s.by_overall.at_risk }}</span>
  <span class="badge breached">breached: {{ s.by_overall.breached }}</span>
  <span class="badge missing">missing evidence: {{ s.by_overall.missing }}</span>
</p>
<table>
<tr><th>ID</th><th>Title</th><th>Priority</th><th>Owner</th>
<th>Response</th><th>Resolution</th><th>Overall</th></tr>
{% for t in tickets %}
<tr><td>{{ t.id }}</td><td>{{ t.title }}</td><td>{{ t.priority }}</td>
<td>{{ t.owner }}</td>
<td><span class="badge {{ t.response_state }}">{{ t.response_state }}</span></td>
<td><span class="badge {{ t.resolution_state }}">{{ t.resolution_state }}</span></td>
<td><span class="badge {{ t.overall }}">{{ t.overall }}</span></td></tr>
{% endfor %}
</table>
</body></html>
"""


def load_tickets(path="tickets.csv"):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        validate_columns(reader.fieldnames)
        return list(reader)


@app.route("/")
def dashboard():
    now = datetime.now()
    demo = request.args.get("demo") in ("1", "true", "yes")
    try:
        rows = demo_tickets(now) if demo else load_tickets()
        evaluated = [evaluate(row, now) for row in rows]
    except FileNotFoundError:
        return ("<h1>SLA Dashboard</h1><p>error: tickets file not found: "
                "tickets.csv</p>", 500)
    except ValueError as exc:
        return (f"<h1>SLA Dashboard</h1><p>error: {html.escape(str(exc))}</p>",
                500)
    order = {"breached": 0, "missing": 1, "at_risk": 2, "on_track": 3, "met": 4}
    evaluated.sort(key=lambda t: order[t["overall"]])
    return render_template_string(
        TEMPLATE,
        tickets=evaluated,
        s=summarise(evaluated),
        now=now.strftime("%Y-%m-%d %H:%M"),
        demo=demo,
    )


if __name__ == "__main__":
    app.run(debug=False)
