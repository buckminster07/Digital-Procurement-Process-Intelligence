"""Build the Colab notebook with executable code cells only."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cells = []


def code(source, tags=None):
    cells.append({"cell_type": "code", "metadata": {"tags": tags or []},
                  "source": source.splitlines(True), "outputs": [], "execution_count": None})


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
code('''clean, audit = clean_events(raw, start_year=2018, end_year=2020)
display(pd.Series(audit, name="data_quality"))
print("Retained date range:", clean["timestamp"].min(), "to", clean["timestamp"].max())
display(clean["activity"].value_counts().rename("events"))
''')
code('''events, handoffs, variants, cases = analyze(clean)
example_id = events["case_id"].iloc[0]
print("Example purchase item:", example_id)
display(events.loc[events["case_id"].eq(example_id),
                   ["case_id", "activity", "timestamp", "wait_days", "rework_so_far"]])
display(variants.head(10))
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
code('''queue = snapshot_queue(events, model, categories, cutoff)
print("Snapshot:", cutoff, "| Source:", source)
display(queue.head(20))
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
