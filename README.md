# Digital Procurement Process Intelligence

Analyze purchase-order journeys, identify handoffs associated with excess waiting, and estimate days remaining until first invoice clearance. This project combines process analytics with LightGBM regression and a historical procurement review queue.

[Open the notebook in Google Colab](https://colab.research.google.com/github/buckminster07/Digital-Procurement-Process-Intelligence/blob/main/notebooks/procurement_colab.ipynb)

## Grafana dashboard preview

Screenshots from the running local Grafana dashboard using a reproducible sample of BPI Challenge 2019. The sample retained **9,985 purchase items and 64,109 events** after cleaning. The review queue replays the historical snapshot at **10 October 2018, 22:00 UTC**. Results describe this sampled run.

**Overview and model accuracy.** LightGBM MAE is 16.53 days against 19.50 days for the activity-median baseline, a measured 15.2% improvement.

![Grafana overview showing sampled procurement population, aging indicators and model accuracy](docs/images/grafana-overview.jpg)

**Bottleneck handoffs.** Charts rank accumulated excess waiting and typical waiting time between consecutive activities. Excess waiting is a descriptive comparison with each handoff's historical median.

![Grafana bottleneck charts showing accumulated excess waiting and median handoff waiting](docs/images/grafana-bottlenecks.jpg)

**Purchase-item review.** Tables show the oldest 50 candidate-open items and predictions anchored to their latest recorded events.

![Grafana review tables showing purchase-item identifiers, latest activities, age and predicted remaining time](docs/images/grafana-case-review.jpg)

## Business problem

A factory orders 100 bearings. Purchasing creates an order, the warehouse records a delivery, accounts payable records the invoice, and the invoice eventually clears. Price changes, partial deliveries, and payment blocks can add steps. Across many items, managers need to understand which journeys take time and which open items deserve review.

This pipeline answers:

1. Which activity sequences do purchase items follow?
2. Which handoffs accumulate waiting time above their historical median?
3. How much observed excess waiting belongs to each workflow?
4. How accurately can available event history predict time to first invoice clearance?
5. Which items would have appeared open at a historical review date?

## Run in Colab

Open the notebook above and execute the cells in order. The default `MODE = "demo"` generates a small synthetic event log for an end-to-end run. Change it to `"real"`, upload `BPI_Challenge_2019.xes` or `.xes.gz` to the Colab runtime, and enter that path to analyze the public procurement data.

The notebook explains each stage and uses the same functions as the command line. CPU execution is sufficient for the demo. Full-data RAM use depends on the runtime. XES parsing streams XML, but the resulting table and transformations reside in memory. Save outputs before disconnecting the runtime.

## Run locally

Python 3.11 or later is recommended.

```bash
python -m pip install -r requirements.txt
python procurement.py --output outputs/demo
python -m unittest discover -s tests -v
```

Run the real dataset after downloading it:

```bash
python procurement.py --xes data/BPI_Challenge_2019.xes --output outputs/bpi2019
```

## Pipeline

```mermaid
flowchart TD
    A[XES log or labeled synthetic demo] --> B[Validate identifiers, activities and timestamps]
    B --> C[Sort events within each purchase item]
    C --> D[Handoffs, workflow variants and rework indicators]
    C --> E[Prefix features and first-clearance target]
    E --> F[Chronological train and test split]
    F --> G[LightGBM and activity-median baseline]
    G --> H[MAE and historical snapshot review queue]
    D --> I[CSV tables and report]
    H --> I
    I --> J[Notebook charts or optional Grafana]
```

## Data and provenance

Use **BPI Challenge 2019**, created by Boudewijn van Dongen and published through 4TU.ResearchData. The published source population is 1,595,923 events and 251,734 purchase-order items. The counts retained after preprocessing are recorded in each run.

- [Official dataset](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1)
- [Download and attribution instructions](data/README.md)

The default synthetic log is invented for demonstrations and verification. Its results describe the generator only. No real-data metrics are claimed until a real-data run has been completed.

## Outputs

| File | Purpose |
| --- | --- |
| `summary.json` | Source label, quality audit, date cutoff and model metrics |
| `report.md` | Generated findings and interpretation limits |
| `clean_events.parquet` | Retained event records |
| `cases.csv` | One row per purchase item and observed workflow |
| `handoffs.csv` | Frequency, median wait, total wait and excess wait |
| `variants.csv` | Workflow population and share of excess wait |
| `evaluation.csv` | Held-out predictions, baseline and absolute errors |
| `review_queue.csv` | Historical candidate-open items, aging and estimated clearance |
| `lightgbm.txt` | Model artifact; categories and feature order are in `summary.json` |

## Methodology and interpretation

Read [the methodology](docs/methodology.md) for cleaning decisions, target definition, leakage controls, and limitations. Read [the glossary](docs/glossary.md) for the purchasing terminology and a plain-language example.

The date window defaults to 2018–2020 inclusive. If any event within an identified case has an invalid timestamp, missing activity, or date outside the window, the entire case is excluded and the audit counts it. Events missing case IDs are excluded. Exact-looking repeated records are retained because they may represent legitimate deliveries or task updates.

Excess waiting is `max(observed handoff wait − median wait for that handoff, 0)`. This is a descriptive, full-log comparison. It does not establish a contractual breach or prove a cause. `Change Price`, `Change Quantity`, and `Remove Payment Block` are explicit rework proxies. Partial deliveries are preserved.

The model predicts days to **first `Clear Invoice`** after a recorded event. Training outcomes must be known before the date cutoff; test cases must start on or after that date. Cases crossing the boundary are excluded from evaluation. Features include only the current activity and observed history. The comparison baseline uses the training median remaining time for that activity.

The pipeline reports prediction-point MAE and case-weighted MAE. Improvement over the baseline may be positive or negative. Values such as a 25% improvement or 68% delay concentration are not hardcoded.

## Dashboard

The project includes a **14-panel local Grafana dashboard** with an automatically provisioned Prometheus data source. It displays the historical snapshot, analyzed population, aging items, rework, model errors, bottleneck handoffs and the oldest 50 candidate items. [Grafana setup instructions](grafana/README.md) cover local installation, startup, shutdown and an alternative PostgreSQL integration.

```powershell
python grafana/install_local.py
python grafana/build_dashboard.py
./grafana/start_local.ps1 -OutputDirectory outputs/demo
```

Open `http://127.0.0.1:3000/d/procurement-local`. Services bind to your computer's loopback interface. Viewers can open the dashboard locally without logging in. Credentials, downloaded binaries and runtime databases are excluded from Git.

On lower-memory computers, `--sample-cases 10000` retains a reproducible whole-case sample while scanning the full XES file. The source label and scan counts explicitly distinguish the sampled analysis from the full source population.

## Reference and credit

The business framing was informed by [EstebanSabo07/procure-to-pay-process-mining](https://github.com/EstebanSabo07/procure-to-pay-process-mining), which documents a broader procurement analytics application and invoice-risk classification. This repository contains an original implementation of the scope described here, including remaining-time regression. Review the original project directly for its control rules and Streamlit/Power BI implementation.

Dataset citation: van Dongen, B.F. (2019), BPI Challenge 2019, 4TU.ResearchData, DOI `10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1`.

Source code is provided under the MIT license. The dataset retains its own license and attribution requirements.
