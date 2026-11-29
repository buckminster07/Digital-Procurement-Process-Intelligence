"""Procurement event analysis and remaining-time prediction, shared by CLI and Colab."""

import argparse
import gzip
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.metrics import mean_absolute_error

CLEAR = "Clear Invoice"
DELETE = "Delete Purchase Order Item"
REWORK = {"Change Price", "Change Quantity", "Remove Payment Block"}
NUMERIC = ["step", "elapsed_days", "last_gap_days", "rework_so_far"]


def demo_events(n_cases=1600, seed=42):
    """Generate complete and open cases with partial deliveries and rework."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_cases):
        start = pd.Timestamp("2018-01-01", tz="UTC") + pd.Timedelta(days=i / 7)
        supplier = f"Vendor_{i % 35:03d}"
        path = ["Create Purchase Order Item", "Record Goods Receipt"]
        if rng.random() < 0.15:
            path.append("Record Goods Receipt")
        path.append("Record Invoice Receipt")
        if rng.random() < 0.30:
            path.extend(["Change Price", "Remove Payment Block"])
        path.append(CLEAR)
        if rng.random() < 0.12:
            path = path[:int(rng.integers(1, len(path)))]
        time = start
        for j, activity in enumerate(path):
            if j:
                scale = 8 if activity == CLEAR else 3
                time += pd.Timedelta(days=float(rng.gamma(2, scale)))
            rows.append({"case_id": f"PO_{i:06d}_10", "activity": activity,
                         "timestamp": time, "sequence": j, "vendor": supplier,
                         "item_category": "3-way match, invoice before GR"})
    return pd.DataFrame(rows)


def read_xes(path, sample_cases=None, seed=42):
    """Stream XML traces, retaining the original within-trace sequence for ties.

    XML is released per trace. The resulting narrow event table still resides
    in RAM. Compressed input is supported; private data is never uploaded.
    """
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    rows = []
    selected_traces = []
    rng = np.random.default_rng(seed)
    case_count = 0
    event_count = 0
    if sample_cases is not None and sample_cases < 1:
        raise ValueError("sample_cases must be positive")
    with opener(path, "rb") as handle:
        context = ET.iterparse(handle, events=("start", "end"))
        _, root = next(context)
        for event, node in context:
            if event != "end" or node.tag.rsplit("}", 1)[-1] != "trace":
                continue
            attributes = {c.get("key"): c.get("value") for c in node
                          if c.tag.rsplit("}", 1)[-1] != "event"}
            events = [c for c in node if c.tag.rsplit("}", 1)[-1] == "event"]
            trace_rows = []
            for sequence, element in enumerate(events):
                fields = {c.get("key"): c.get("value") for c in element}
                trace_rows.append({"case_id": attributes.get("concept:name"),
                             "activity": fields.get("concept:name"),
                             "timestamp": fields.get("time:timestamp"),
                             "sequence": sequence,
                             "vendor": attributes.get("Vendor"),
                             "item_category": attributes.get("Item Category")
                             or attributes.get("Item category")})
            case_count += 1
            event_count += len(trace_rows)
            if sample_cases is None:
                rows.extend(trace_rows)
            elif len(selected_traces) < sample_cases:
                selected_traces.append(trace_rows)
            else:
                replacement = int(rng.integers(0, case_count))
                if replacement < sample_cases:
                    selected_traces[replacement] = trace_rows
            root.remove(node)
    if sample_cases is not None:
        rows = [row for trace in selected_traces for row in trace]
    if not rows:
        raise ValueError("No XES trace/event records found. Check the downloaded file.")
    frame = pd.DataFrame(rows)
    frame.attrs["source_audit"] = {"scanned_events": event_count, "scanned_cases": case_count,
                                  "sample_cases_requested": sample_cases, "sample_seed": seed}
    return frame


def clean_events(raw, start_year=2018, end_year=2020):
    """Exclude entire cases with missing essential fields or implausible dates.

    Excluding a single bad event could splice an artificial process edge. The
    default date window is a disclosed analysis choice, configurable in the CLI.
    Exact-looking events are counted but preserved without a true event key.
    """
    events = raw.copy()
    for column in ["case_id", "activity", "timestamp"]:
        if column not in events:
            raise ValueError(f"Missing required column: {column}")
    for column in ["case_id", "activity"]:
        events[column] = events[column].astype("string").str.strip().replace("", pd.NA)
    events["timestamp"] = pd.to_datetime(events["timestamp"], utc=True, errors="coerce")
    missing_id = events["case_id"].isna()
    bad = (events["activity"].isna() | events["timestamp"].isna()
           | ~events["timestamp"].dt.year.between(start_year, end_year))
    bad_ids = events.loc[bad & ~missing_id, "case_id"].unique()
    exclude = missing_id | events["case_id"].isin(bad_ids)
    audit = {"input_events": len(events), "input_cases": events["case_id"].nunique(),
             "invalid_rows": int((bad | missing_id).sum()),
             "excluded_cases": len(bad_ids), "excluded_events": int(exclude.sum()),
             "allowed_years": [start_year, end_year],
             "duplicate_looking_rows_preserved": int(events.duplicated(
                 ["case_id", "activity", "timestamp"]).sum())}
    events = events.loc[~exclude].copy()
    if "sequence" not in events:
        events["sequence"] = np.arange(len(events))
    events = events.sort_values(["case_id", "timestamp", "sequence"], kind="stable")
    events = events.reset_index(drop=True)
    if events.empty:
        raise ValueError("No events remain after cleaning; inspect the date window and input.")
    audit.update(retained_events=len(events), retained_cases=events["case_id"].nunique(),
                 retained_activities=events["activity"].nunique(),
                 tied_timestamp_rows=int(events.duplicated(["case_id", "timestamp"],
                                                          keep=False).sum()))
    return events, audit


def analyze(events):
    events = events.copy()
    groups = events.groupby("case_id", sort=False)
    events["previous_activity"] = groups["activity"].shift()
    events["wait_days"] = groups["timestamp"].diff().dt.total_seconds().div(86400)
    events["start"] = groups["timestamp"].transform("min")
    events["step"] = groups.cumcount() + 1
    events["elapsed_days"] = (events["timestamp"] - events["start"]).dt.total_seconds() / 86400
    events["last_gap_days"] = events["wait_days"].fillna(0)
    events["rework_event"] = events["activity"].isin(REWORK).astype(int)
    events["rework_so_far"] = events.groupby("case_id")["rework_event"].cumsum()
    edges = events.dropna(subset=["previous_activity", "wait_days"]).copy()
    keys = ["previous_activity", "activity"]
    typical = edges.groupby(keys)["wait_days"].transform("median")
    edges["excess_days"] = (edges["wait_days"] - typical).clip(lower=0)
    handoffs = edges.groupby(keys).agg(
        occurrences=("wait_days", "size"), median_days=("wait_days", "median"),
        total_wait_days=("wait_days", "sum"), excess_days=("excess_days", "sum")
    ).sort_values("excess_days", ascending=False).reset_index()
    cases = events.groupby("case_id").agg(
        start=("timestamp", "min"), last_seen=("timestamp", "max"),
        events=("activity", "size"), rework_events=("rework_event", "sum"),
        variant=("activity", lambda x: " → ".join(x)))
    cases["excess_days"] = edges.groupby("case_id")["excess_days"].sum().reindex(
        cases.index, fill_value=0)
    variants = cases.groupby("variant").agg(
        items=("events", "size"), excess_days=("excess_days", "sum")
    ).sort_values("excess_days", ascending=False).reset_index()
    total = handoffs["excess_days"].sum()
    for frame in [handoffs, variants]:
        frame["share_pct"] = frame["excess_days"] / total * 100 if total else 0.0
    return events, handoffs, variants, cases


def training_split(events):
    """Fit on known outcomes before cutoff; evaluate new later cases."""
    clear = events.loc[events["activity"].eq(CLEAR)].groupby("case_id")["timestamp"].min()
    starts = events.groupby("case_id")["start"].min()
    cutoff = starts.quantile(0.8)
    rows = events.copy()
    rows["clear_time"] = rows["case_id"].map(clear)
    rows = rows.loc[rows["timestamp"] < rows["clear_time"]].copy()
    rows["remaining_days"] = (rows["clear_time"] - rows["timestamp"]).dt.total_seconds() / 86400
    train = rows.loc[rows["clear_time"] < cutoff].copy()
    test = rows.loc[rows["start"] >= cutoff].copy()
    if train["case_id"].nunique() < 20 or test["case_id"].nunique() < 10:
        raise ValueError("Need at least 20 training and 10 test cleared cases after the time split.")
    assert set(train["case_id"]).isdisjoint(test["case_id"])
    return train, test, cutoff


def feature_frame(frame, categories):
    values = frame[NUMERIC].copy()
    known_activity = frame["activity"].where(frame["activity"].isin(categories))
    values["activity"] = pd.Categorical(known_activity, categories=categories)
    return values


def fit_model(events):
    train, test, cutoff = training_split(events)
    categories = sorted(train["activity"].unique())
    model = LGBMRegressor(objective="regression_l1", n_estimators=180,
                          learning_rate=0.05, num_leaves=31, random_state=42,
                          n_jobs=2, verbosity=-1)
    model.fit(feature_frame(train, categories), train["remaining_days"])
    predicted = np.maximum(model.predict(feature_frame(test, categories)), 0)
    medians = train.groupby("activity")["remaining_days"].median()
    baseline = test["activity"].map(medians).fillna(train["remaining_days"].median())
    base_mae = mean_absolute_error(test["remaining_days"], baseline)
    mae = mean_absolute_error(test["remaining_days"], predicted)
    evaluation = test[["case_id", "activity", "timestamp", "remaining_days"]].copy()
    evaluation["predicted_days"] = predicted
    evaluation["baseline_days"] = baseline
    evaluation["absolute_error"] = abs(evaluation["remaining_days"] - predicted)
    metrics = {"cutoff_utc": str(cutoff), "training_cases": train["case_id"].nunique(),
               "test_cases": test["case_id"].nunique(), "test_prediction_points": len(test),
               "baseline_mae_days": base_mae, "lightgbm_mae_days": mae,
               "case_weighted_mae_days": evaluation.groupby("case_id")["absolute_error"].mean().mean(),
               "relative_improvement_pct": 100 * (base_mae - mae) / base_mae if base_mae else None,
               "target": "days until first Clear Invoice", "features": NUMERIC + ["activity"],
               "activity_categories": categories}
    return model, categories, metrics, evaluation, cutoff


def snapshot_queue(events, model, categories, cutoff):
    history = events.loc[events["timestamp"] <= cutoff]
    closed = history.loc[history["activity"].isin([CLEAR, DELETE]), "case_id"].unique()
    latest = history.loc[~history["case_id"].isin(closed)].groupby("case_id").tail(1)
    queue = latest[["case_id", "activity", "timestamp", "start", "rework_so_far"]].copy()
    queue["age_days"] = (cutoff - queue["start"]).dt.total_seconds() / 86400
    queue["days_since_last_event"] = (cutoff - queue["timestamp"]).dt.total_seconds() / 86400
    prediction = model.predict(feature_frame(latest, categories)) if len(latest) else []
    queue["predicted_days_at_last_event"] = np.maximum(prediction, 0)
    queue["estimated_clearance"] = queue["timestamp"] + pd.to_timedelta(
        queue["predicted_days_at_last_event"], unit="D")
    queue["estimate_passed"] = queue["estimated_clearance"] < cutoff
    queue["snapshot_utc"] = str(cutoff)
    return queue.sort_values(["estimate_passed", "days_since_last_event"], ascending=False)


def run_pipeline(raw, output, source, start_year=2018, end_year=2020):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    clean, audit = clean_events(raw, start_year, end_year)
    events, handoffs, variants, cases = analyze(clean)
    model, categories, metrics, evaluation, cutoff = fit_model(events)
    queue = snapshot_queue(events, model, categories, cutoff)
    summary = {"source": source, "quality": audit, "model": metrics,
               "source_audit": raw.attrs.get("source_audit", {}),
               "top_five_workflow_excess_wait_share_pct": variants.head(5)["share_pct"].sum()}
    for name, frame in [("handoffs", handoffs), ("variants", variants),
                        ("review_queue", queue), ("evaluation", evaluation)]:
        frame.to_csv(output / f"{name}.csv", index=False)
    clean.to_parquet(output / "clean_events.parquet", index=False)
    cases.to_csv(output / "cases.csv")
    # Python's Unicode-aware file I/O also supports Windows non-ASCII paths.
    (output / "lightgbm.txt").write_text(model.booster_.model_to_string(), encoding="utf-8")
    (output / "summary.json").write_text(json.dumps(summary, indent=2, default=_json_value), encoding="utf-8")
    (output / "report.md").write_text(
        f"# Procurement analysis\n\nSource: **{source}**\n\n"
        f"Retained {audit['retained_events']:,} events / {audit['retained_cases']:,} items.\n\n"
        f"Baseline MAE: {metrics['baseline_mae_days']:.3f} days. "
        f"LightGBM MAE: {metrics['lightgbm_mae_days']:.3f} days.\n\n"
        "Excess wait is the positive gap above each handoff's median. "
        "It is a retrospective descriptive measure, not a contractual breach or causal attribution.\n\n"
        "The queue replays a historical snapshot and includes candidate open cases. "
        "Some document flows may not require clearance. Predictions are anchored to the last event.\n",
        encoding="utf-8")
    return summary, handoffs, variants, queue, evaluation


def _json_value(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Cannot serialize {type(value)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xes", type=Path, help="Real BPI 2019 XES or XES.GZ; omit for synthetic demo")
    parser.add_argument("--output", type=Path, default=Path("outputs/demo"))
    parser.add_argument("--start-year", type=int, default=2018)
    parser.add_argument("--end-year", type=int, default=2020)
    parser.add_argument("--sample-cases", type=int, help="Uniform reservoir sample of whole XES traces")
    args = parser.parse_args()
    data = read_xes(args.xes, sample_cases=args.sample_cases) if args.xes else demo_events()
    source = "BPI 2019" if args.xes else "SYNTHETIC DEMO"
    if args.xes and args.sample_cases:
        source += f" | whole-case sample up to {args.sample_cases:,} items"
    result = run_pipeline(data, args.output, source,
                          args.start_year, args.end_year)
    print(json.dumps(result[0], indent=2, default=_json_value))
