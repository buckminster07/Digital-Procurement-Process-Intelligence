"""Create a provisionable Grafana dashboard using the built-in Prometheus source."""
import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "procurement-prometheus"}
panels = []


def panel(title, expression, kind, x, y, w, h, unit="short", legend=""):
    identifier = len(panels) + 1
    item = {"id": identifier, "title": title, "type": kind,
            "datasource": DS, "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "targets": [{"refId": "A", "expr": expression, "instant": True,
                         "range": False, "legendFormat": legend,
                         "format": "table" if kind == "table" else "time_series"}],
            "fieldConfig": {"defaults": {"unit": unit, "decimals": 1,
                             "color": {"mode": "fixed", "fixedColor": "blue"}}, "overrides": []},
            "options": {}}
    if kind == "stat":
        item["options"] = {"reduceOptions": {"calcs": ["lastNotNull"], "values": False},
                           "colorMode": "value", "graphMode": "none"}
        if expression in {"procurement_retained_cases", "procurement_retained_events",
                          "procurement_open_candidates", "procurement_passed_estimates",
                          "procurement_rework_candidates"}:
            item["fieldConfig"]["defaults"].update(unit="none", decimals=0)
        if expression == "procurement_relative_improvement_pct":
            item["fieldConfig"]["defaults"]["color"] = {"mode": "thresholds"}
            item["fieldConfig"]["defaults"]["thresholds"] = {
                "mode": "absolute", "steps": [{"color": "red", "value": None},
                                                {"color": "green", "value": 0}]}
    if kind == "bargauge":
        item["options"] = {"orientation": "horizontal", "displayMode": "gradient",
                           "reduceOptions": {"calcs": ["lastNotNull"], "values": False}}
    if kind == "table":
        item["transformations"] = [{"id": "organize", "options": {
            "excludeByName": {"Time": True, "__name__": True, "job": True, "instance": True},
            "renameByName": {"case_id": "Purchase item", "activity": "Latest activity",
                             "Value": "Days"}}}]
        item["options"] = {"showHeader": True, "sortBy": [{"displayName": "Days", "desc": True}]}
    panels.append(item)


panel("Data source and historical snapshot", "procurement_run_info", "table", 0, 0, 16, 5)
panels[-1]["transformations"][0]["options"]["excludeByName"].update({"Value": True})
panel("Historical snapshot date", "procurement_snapshot_seconds * 1000", "stat", 16, 0, 8, 5, "dateTimeAsLocal")
panel("Purchase items analyzed", "procurement_retained_cases", "stat", 0, 5, 6, 4)
panel("Events analyzed", "procurement_retained_events", "stat", 6, 5, 6, 4)
panel("Candidate-open items at snapshot", "procurement_open_candidates", "stat", 12, 5, 6, 4)
panel("Estimates passed at snapshot", "procurement_passed_estimates", "stat", 18, 5, 6, 4)
panel("Open candidates with corrective activity", "procurement_rework_candidates", "stat", 0, 9, 6, 4)
panel("Median-baseline error · days", "procurement_baseline_mae_days", "stat", 6, 9, 6, 4)
panel("LightGBM error · days", "procurement_lightgbm_mae_days", "stat", 12, 9, 6, 4)
panel("Model improvement over baseline", "procurement_relative_improvement_pct", "stat", 18, 9, 6, 4, "percent")
panel("Handoffs ranked by excess waiting · days", "sort_desc(procurement_handoff_excess_days)", "bargauge", 0, 13, 14, 9, legend="{{handoff}}")
panel("Typical handoff waiting · days", "sort_desc(procurement_handoff_median_days)", "bargauge", 14, 13, 10, 9, legend="{{handoff}}")
panel("Oldest 50 candidates · days since last event", "sort_desc(procurement_case_idle_days)", "table", 0, 22, 12, 12)
panel("Same 50 candidates · prediction at last event", "sort_desc(procurement_case_predicted_remaining_days)", "table", 12, 22, 12, 12)
dashboard = {"uid": "procurement-local", "title": "Digital Procurement Process Intelligence",
             "schemaVersion": 39, "version": 1, "editable": False,
             "tags": ["procurement", "process-mining", "lightgbm"], "timezone": "browser",
             "refresh": "15s", "time": {"from": "now-15m", "to": "now"},
             "description": "Historical analysis snapshot. Prometheus collection time reflects refresh time. Source and snapshot date are displayed. Top-case tables are capped at 50; totals cover the entire queue. Excess waits are descriptive. Predictions are anchored to the last event.",
             "panels": panels, "annotations": {"list": []}, "templating": {"list": []}}
target = Path(__file__).with_name("procurement-dashboard.json")
target.write_text(json.dumps(dashboard, indent=2, ensure_ascii=False), encoding="utf-8")
print("Built Grafana dashboard with", len(panels), "panels")
