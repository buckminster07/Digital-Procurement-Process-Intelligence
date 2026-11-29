"""Checks for data preservation, timing, and prediction leakage boundaries."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from procurement import (analyze, clean_events, demo_events, read_xes,
                         run_pipeline, snapshot_queue, training_split, fit_model)


class PipelineTests(unittest.TestCase):
    def test_bad_event_excludes_whole_case_and_repeats_survive(self):
        raw = pd.DataFrame({
            "case_id": ["a", "a", "b", "b"],
            "activity": ["Create", "Receipt", "Receipt", "Receipt"],
            "timestamp": ["2018-01-01", "1948-01-01", "2018-02-01", "2018-02-01"]})
        clean, audit = clean_events(raw)
        self.assertEqual(clean["case_id"].tolist(), ["b", "b"])
        self.assertEqual(audit["excluded_events"], 2)
        self.assertEqual(audit["duplicate_looking_rows_preserved"], 1)

    def test_excess_wait_uses_known_edge_median(self):
        rows = []
        for case, gap in enumerate([1, 3, 8]):
            start = pd.Timestamp("2018-01-01", tz="UTC")
            rows.extend([{"case_id": str(case), "activity": "A", "timestamp": start},
                         {"case_id": str(case), "activity": "B",
                          "timestamp": start + pd.Timedelta(days=gap)}])
        events, _ = clean_events(pd.DataFrame(rows))
        _, handoffs, variants, _ = analyze(events)
        self.assertEqual(handoffs.iloc[0]["median_days"], 3)
        self.assertEqual(handoffs.iloc[0]["excess_days"], 5)
        self.assertAlmostEqual(variants["share_pct"].sum(), 100)

    def test_xes_case_attributes_and_tie_order(self):
        xml = '''<log xmlns="http://www.xes-standard.org/">
        <trace><string key="concept:name" value="po_1"/>
        <string key="Vendor" value="vendor_1"/>
        <event><string key="concept:name" value="Create"/>
        <date key="time:timestamp" value="2018-01-01T00:00:00Z"/></event>
        <event><string key="concept:name" value="Receipt"/>
        <date key="time:timestamp" value="2018-01-01T00:00:00Z"/></event></trace></log>'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.xes"
            path.write_text(xml)
            events = read_xes(path)
            path.write_text(xml.replace('</log>', xml[xml.index('<trace>'):xml.index('</log>')].replace('po_1', 'po_2') + '</log>'))
            sampled = read_xes(path, sample_cases=1)
            self.assertEqual(len(sampled), 2)
            self.assertEqual(sampled["case_id"].nunique(), 1)
            self.assertEqual(sampled.attrs["source_audit"]["scanned_cases"], 2)
            self.assertEqual(sampled.attrs["source_audit"]["scanned_events"], 4)
        self.assertEqual(events["case_id"].tolist(), ["po_1", "po_1"])
        self.assertEqual(events["sequence"].tolist(), [0, 1])
        self.assertEqual(events["vendor"].tolist(), ["vendor_1", "vendor_1"])

    def test_split_and_snapshot_do_not_observe_future(self):
        events, _ = clean_events(demo_events())
        events, *_ = analyze(events)
        train, test, cutoff = training_split(events)
        self.assertTrue((train["clear_time"] < cutoff).all())
        self.assertTrue((test["start"] >= cutoff).all())
        self.assertFalse(set(train["case_id"]) & set(test["case_id"]))
        model, categories, _, _, _ = fit_model(events)
        original = snapshot_queue(events, model, categories, cutoff)
        changed = events.copy()
        changed.loc[changed["timestamp"] > cutoff, "activity"] = "Future data changed"
        replay = snapshot_queue(changed, model, categories, cutoff)
        pd.testing.assert_frame_equal(original, replay)

    def test_demo_exports_reconcile(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "\u6587\u6863"
            summary, handoffs, variants, queue, evaluation = run_pipeline(
                demo_events(), output, "SYNTHETIC DEMO")
            self.assertEqual(summary["source"], "SYNTHETIC DEMO")
            self.assertTrue((output / "lightgbm.txt").is_file())
            self.assertTrue((evaluation["predicted_days"] >= 0).all())
            self.assertAlmostEqual(handoffs["excess_days"].sum(), variants["excess_days"].sum())
            self.assertTrue((queue["days_since_last_event"] >= 0).all())
            from grafana.exporter import render_metrics
            payload = render_metrics(output)
            self.assertIn('source="SYNTHETIC DEMO"', payload)
            self.assertIn(f'procurement_open_candidates {len(queue)}', payload)
            self.assertLessEqual(payload.count('procurement_case_idle_days{'), 50)


if __name__ == "__main__":
    unittest.main()
