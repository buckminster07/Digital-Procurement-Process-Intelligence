"""Expose procurement output snapshots as local Prometheus metrics."""
import argparse
import csv
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path


def rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def render_metrics(output):
    output = Path(output)
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    queue = rows(output / "review_queue.csv")
    handoffs = rows(output / "handoffs.csv")
    lines = []

    def metric(name, value, **labels):
        number = float(value)
        if not math.isfinite(number):
            return
        escaped = []
        for key, label in labels.items():
            label = str(label).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
            escaped.append(f'{key}="{label}"')
        suffix = "{" + ",".join(escaped) + "}" if labels else ""
        lines.append(f"procurement_{name}{suffix} {number:.12g}")

    source = summary["source"]
    cutoff = summary["model"]["cutoff_utc"]
    metric("run_info", 1, source=source, snapshot=cutoff)
    metric("snapshot_seconds", datetime.fromisoformat(cutoff).timestamp())
    for key in ["retained_events", "retained_cases", "excluded_events"]:
        metric(key, summary["quality"][key])
    metric("open_candidates", len(queue))
    metric("rework_candidates", sum(float(row["rework_so_far"]) > 0 for row in queue))
    metric("passed_estimates", sum(row["estimate_passed"].lower() == "true" for row in queue))
    for key in ["baseline_mae_days", "lightgbm_mae_days", "relative_improvement_pct"]:
        if summary["model"][key] is not None:
            metric(key, summary["model"][key])
    for row in handoffs[:10]:
        label = row["previous_activity"] + " → " + row["activity"]
        metric("handoff_excess_days", row["excess_days"], handoff=label)
        metric("handoff_median_days", row["median_days"], handoff=label)
    # Bound series count for the full BPI log. Totals above use the entire queue.
    oldest = sorted(queue, key=lambda row: float(row["days_since_last_event"]), reverse=True)[:50]
    for row in oldest:
        labels = {"case_id": row["case_id"], "activity": row["activity"]}
        metric("case_idle_days", row["days_since_last_event"], **labels)
        metric("case_predicted_remaining_days", row["predicted_days_at_last_event"], **labels)
    return "\n".join(lines) + "\n"


def serve(output, port=9169):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            try:
                payload = render_metrics(output).encode("utf-8")
            except (OSError, ValueError, KeyError) as error:
                self.send_error(503, "Output snapshot unavailable")
                print(type(error).__name__, flush=True)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/demo"))
    parser.add_argument("--port", type=int, default=9169)
    args = parser.parse_args()
    serve(args.output, args.port)
