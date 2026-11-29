"""Build the Colab notebook with readable code and project explanations."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cells = []


def md(source):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": source.splitlines(True)})


def code(source, tags=None):
    cells.append({"cell_type": "code", "metadata": {"tags": tags or []},
                  "source": source.splitlines(True), "outputs": [], "execution_count": None})


md('''# Digital Procurement Process Intelligence

Follow a purchase item from order creation to invoice clearance. This notebook explains the data, checks quality, measures waiting and rework, predicts remaining time with LightGBM, and exports a historical review queue.

**Run every cell in order.** Demo mode uses invented records. Real mode requires the BPI Challenge 2019 XES file from [4TU.ResearchData](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1). The raw file stays in your runtime. CPU execution is sufficient for the demo.

Example: a factory orders 100 bearings. It records goods receipt, invoice receipt and eventual clearance. The product moves from supplier to factory. This notebook tracks business events, not a vehicle's location.
''')
md('''## Grafana dashboard screenshots

These screenshots show the running Grafana dashboard for a reproducible **BPI Challenge 2019 sample**. After cleaning, that run retained **9,985 purchase items and 64,109 events**. Its review queue uses the historical snapshot at **10 October 2018, 22:00 UTC**.

The screenshots document that sampled run. The tables and model metrics produced when you execute this notebook describe your selected input (`demo` or `real`).
''')
md('''### Overview and model accuracy

The overview shows the analyzed population, candidate-open items, recorded rework, and prediction errors. The displayed sampled run achieved **16.53 days MAE**, compared with **19.50 days** for the activity-median baseline, a **15.2% improvement**.

![Grafana overview and model accuracy](https://raw.githubusercontent.com/buckminster07/Digital-Procurement-Process-Intelligence/main/docs/images/grafana-overview.jpg)
''')
md('''### Bottleneck handoffs

The left chart ranks accumulated excess waiting above each handoff's historical median. The right chart shows typical handoff waiting in days. These are descriptive comparisons rather than proven causes or contractual lateness.

![Grafana bottleneck handoff charts](https://raw.githubusercontent.com/buckminster07/Digital-Procurement-Process-Intelligence/main/docs/images/grafana-bottlenecks.jpg)
''')
md('''### Purchase-item review

The tables show the oldest 50 candidate-open items and their predicted remaining time as of the latest recorded event. The rows describe a historical review date. Aggregate dashboard totals cover the full candidate queue in the sampled run.

![Grafana purchase-item review tables](https://raw.githubusercontent.com/buckminster07/Digital-Procurement-Process-Intelligence/main/docs/images/grafana-case-review.jpg)

[Grafana installation and dashboard setup](https://github.com/buckminster07/Digital-Procurement-Process-Intelligence/tree/main/grafana)
''')
md('''## Cell 1 — Get the project and dependencies

When opened from GitHub in Colab, clone the source and install the requirements. The commit and package versions printed below identify your run. Local notebook execution also works from the repository directory.
''')
code('''from pathlib import Path
import os
import subprocess
import sys

if Path("procurement.py").exists():
    ROOT = Path.cwd()
elif Path("../procurement.py").exists():
    ROOT = Path("..").resolve()
else:
    ROOT = Path("/content/Digital-Procurement-Process-Intelligence")
    if not ROOT.exists():
        subprocess.run(["git", "clone", "https://github.com/buckminster07/Digital-Procurement-Process-Intelligence.git", str(ROOT)], check=True)
os.chdir(ROOT)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True)
print("Project directory:", ROOT)
print("Python:", sys.version)
''', ["setup"])
md('''## Cell 2 — Choose the input

Keep `MODE = "demo"` for the first run. For actual procurement analysis, change to `"real"`, upload the XES or XES.GZ through Colab's Files sidebar, and set `XES_PATH`. Large data uploads take time. You can mount your own Drive instead if preferred. The parser streams XML but the final narrow table occupies RAM.

One case is one purchase-order item. One row is one event. `activity` describes the event and `timestamp` records its time. `sequence` preserves source order for timestamp ties. Multiple goods receipts may represent legitimate partial deliveries.
''')
code('''import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from IPython.display import display, Markdown
from procurement import (demo_events, read_xes, clean_events, analyze, fit_model,
                         snapshot_queue, run_pipeline)

MODE = "demo"
XES_PATH = "/content/BPI_Challenge_2019.xes"
if MODE == "demo":
    raw = demo_events()
    source = "SYNTHETIC DEMO"
elif MODE == "real":
    raw = read_xes(XES_PATH)
    source = "BPI 2019"
else:
    raise ValueError("Choose demo or real")
print("Source:", source)
display(raw.head(10))
''')
md('''## Cell 3 — Audit data quality

Missing identifiers, invalid dates and missing activities can break a journey. Exclude a whole identified case with a bad event to avoid creating artificial transitions. The default date window is 2018–2020 inclusive. Review exclusions before changing it. Repeated-looking records are counted and retained because they may be genuine.
''')
code('''clean, audit = clean_events(raw, start_year=2018, end_year=2020)
display(pd.Series(audit, name="data_quality"))
print("Retained date range:", clean["timestamp"].min(), "to", clean["timestamp"].max())
display(clean["activity"].value_counts().rename("events"))
''')
md('''## Cell 4 — Reconstruct one journey

The same case ID connects order, receipt, invoice and clearance events. A trace is the ordered journey for one item. A variant is an activity sequence shared by items. The table shows cumulative steps and rework proxies known at each event.
''')
code('''events, handoffs, variants, cases = analyze(clean)
example_id = events["case_id"].iloc[0]
print("Example purchase item:", example_id)
display(events.loc[events["case_id"].eq(example_id),
                   ["case_id", "activity", "timestamp", "wait_days", "rework_so_far"]])
display(variants.head(10))
''')
md('''## Cell 5 — Find where time accumulates

A handoff is a consecutive activity pair. Waiting is the gap between recorded timestamps and may include payment terms, queues and work. Excess wait is the positive amount above the median for that same handoff, computed retrospectively over this log. This measures concentration, not causation or contractual lateness.
''')
code('''display(handoffs.head(10).round(2))
plot = handoffs.head(8).copy()
plot["handoff"] = plot["previous_activity"] + " → " + plot["activity"]
plot.plot.barh(x="handoff", y="excess_days", legend=False, figsize=(10, 5))
plt.gca().invert_yaxis()
plt.xlabel("Accumulated excess waiting days")
plt.ylabel("")
plt.title(source)
plt.tight_layout()
plt.show()
print("Top five workflow share of excess waiting:",
      round(variants.head(5)["share_pct"].sum(), 2), "%")
''')
md('''## Cell 6 — Train and evaluate remaining-time prediction

At invoice receipt on day 5, with first clearance on day 14, the historical target is 9 days remaining. Features use the current activity, elapsed time, step count, last event gap and recorded corrections so far. Future events are excluded from inputs.

Training outcomes must already be known before the date cutoff. Test cases start afterward. Cases spanning the boundary are excluded. Cases without clearance have no supervised target. Compare against the training median remaining time for the same activity. MAE is measured in days; a lower value is better. Both event-weighted and case-weighted errors are reported. The measured improvement can be negative.
''')
code('''model, categories, metrics, evaluation, cutoff = fit_model(events)
display(pd.Series({k: v for k, v in metrics.items()
                   if k not in {"activity_categories", "features"}}, name="evaluation"))
display(evaluation.groupby("activity")["absolute_error"].agg(["count", "mean"]).round(2))
plot = evaluation.sample(min(1500, len(evaluation)), random_state=42)
plt.figure(figsize=(5, 4))
plt.scatter(plot["remaining_days"], plot["predicted_days"], alpha=0.3, s=12)
limit = max(plot["remaining_days"].max(), plot["predicted_days"].max())
plt.plot([0, limit], [0, limit], color="black")
plt.xlabel("Actual remaining days")
plt.ylabel("Predicted remaining days")
plt.tight_layout()
plt.show()
''')
md('''## Cell 7 — Replay a procurement review meeting

At the historical cutoff, show the latest event for candidate-open items. Predictions are anchored to that last event. `estimate_passed` flags an estimated clearance date already passed at the snapshot. Some purchasing flows have different settlement endpoints; operational users should review eligibility before treating these as actionable open invoices.
''')
code('''queue = snapshot_queue(events, model, categories, cutoff)
print("Snapshot:", cutoff, "| Source:", source)
display(queue.head(20))
''')
md('''## Cell 8 — Export evidence and artifacts

The reusable pipeline exports all tables, model, metadata and a generated report. This cell reruns the same deterministic analysis to write a coherent output bundle. Keep demo and real runs in different directories. Download the ZIP before the runtime expires.
''')
code('''import shutil
import json
import importlib.metadata

OUT = ROOT / "outputs" / MODE
summary, *_ = run_pipeline(raw, OUT, source)
versions = {name: importlib.metadata.version(name) for name in
            ["numpy", "pandas", "pyarrow", "scikit-learn", "lightgbm", "matplotlib"]}
commit_result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
manifest = {"packages": versions, "git_commit": commit_result.stdout.strip() or "uncommitted"}
(OUT / "environment.json").write_text(json.dumps(manifest, indent=2))
display(Markdown((OUT / "report.md").read_text()))
archive = shutil.make_archive(str(OUT), "zip", OUT)
print("Saved:", archive)
try:
    from google.colab import files
except ImportError:
    print("Local run: open the ZIP from the outputs directory.")
else:
    files.download(archive)
''')
md('''## Explain your result

Use the measured real-data values: "I reconstructed purchase-item journeys, ranked handoffs by excess waiting, and trained a LightGBM model to predict days until first invoice clearance. I evaluated on later cases against an activity-median baseline. The historical review queue shows aging, corrective activity and event-anchored clearance estimates."

The project includes a 14-panel local Grafana dashboard. Download the output ZIP from Cell 8 and extract it on your computer. Follow `grafana/README.md` to install the official local applications, then start them against that output directory. Open http://127.0.0.1:3000/d/procurement-local in your computer's browser. The dashboard shows source, historical snapshot, aging, rework, bottlenecks and prediction errors. Colab performs the analysis remotely; the downloaded snapshot supplies the local dashboard.

For lower-memory real-data runs, change `read_xes(XES_PATH)` in Cell 2 to `read_xes(XES_PATH, sample_cases=10000)` and label the source as a whole-case sample. The parser scans the complete source and records both scan and sample counts.

References: [BPI Challenge 2019](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1), [reference project](https://github.com/EstebanSabo07/procure-to-pay-process-mining).
''')

notebook = {"cells": cells, "metadata": {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"}, "colab": {"name": "procurement_colab.ipynb"}},
    "nbformat": 4, "nbformat_minor": 5}
for index, cell in enumerate(cells):
    cell["id"] = f"procurement-{index:02d}"
target = ROOT / "notebooks" / "procurement_colab.ipynb"
target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(notebook, indent=2, ensure_ascii=False), encoding="utf-8")
print("Built notebooks/procurement_colab.ipynb")
