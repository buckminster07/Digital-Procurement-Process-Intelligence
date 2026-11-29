"""Verify exporter, Prometheus, and all Grafana panel queries end to end."""
import argparse
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request


def get(url):
    with urllib.request.urlopen(url, timeout=20) as response:
        return json.load(response)


def verify(output):
    expected = json.loads((Path(output) / "summary.json").read_text(encoding="utf-8"))
    health = get("http://127.0.0.1:3000/api/health")
    assert health["database"] == "ok", health
    dashboard = get("http://127.0.0.1:3000/api/dashboards/uid/procurement-local")["dashboard"]
    now = int(time.time() * 1000)
    for panel in dashboard["panels"]:
        expression = panel["targets"][0]["expr"]
        query = urllib.parse.urlencode({"query": expression})
        result = get("http://127.0.0.1:9090/api/v1/query?" + query)
        assert result["status"] == "success", (panel["title"], result)
        assert result["data"]["result"], (panel["title"], "No metrics")
        if expression == "procurement_retained_cases":
            actual = float(result["data"]["result"][0]["value"][1])
            assert actual == expected["quality"]["retained_cases"], (actual, expected)
        payload = {"from": str(now - 60000), "to": str(now), "queries": [{
            "refId": "A", "datasource": {"type": "prometheus", "uid": "procurement-prometheus"},
            "expr": expression, "instant": True, "range": False,
            "format": panel["targets"][0]["format"], "intervalMs": 5000, "maxDataPoints": 1000}]}
        request = urllib.request.Request("http://127.0.0.1:3000/api/ds/query",
                                         data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            proxied = json.load(response)["results"]["A"]
        assert not proxied.get("error"), (panel["title"], proxied)
        assert proxied.get("frames"), (panel["title"], "No Grafana data frames")
        print("OK:", panel["title"])
    print("Verified", len(dashboard["panels"]), "Grafana panels against", expected["source"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="outputs/demo")
    verify(parser.parse_args().output)
