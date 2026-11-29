"""Provision Grafana, its data source, and Prometheus with loopback bindings."""
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
runtime = ROOT / ".runtime"
runtime.mkdir(exist_ok=True)
for folder in ["grafana-data", "grafana-logs", "grafana-plugins", "prometheus-data"]:
    (runtime / folder).mkdir(exist_ok=True)
provisioning = runtime / "provisioning"
for folder in ["datasources", "dashboards"]:
    (provisioning / folder).mkdir(parents=True, exist_ok=True)
dashboard_path = (ROOT / "grafana").as_posix()
(provisioning / "datasources/procurement.yml").write_text('''apiVersion: 1
datasources:
  - name: Procurement Prometheus
    type: prometheus
    uid: procurement-prometheus
    access: proxy
    url: http://127.0.0.1:9090
    isDefault: true
    editable: false
    jsonData:
      timeInterval: 5s
''')
(provisioning / "dashboards/procurement.yml").write_text(f'''apiVersion: 1
providers:
  - name: Procurement
    orgId: 1
    folder: Procurement Analytics
    type: file
    disableDeletion: true
    editable: false
    updateIntervalSeconds: 15
    options:
      path: {dashboard_path}
''')
(runtime / "prometheus.yml").write_text('''global:
  scrape_interval: 5s
scrape_configs:
  - job_name: procurement
    static_configs:
      - targets: ['127.0.0.1:9169']
''')
password_file = runtime / "admin-password.txt"
if not password_file.exists():
    password_file.write_text(secrets.token_urlsafe(24))
password = password_file.read_text().strip()
(runtime / "grafana.ini").write_text(f'''[server]
http_addr = 127.0.0.1
http_port = 3000
root_url = http://127.0.0.1:3000/
[paths]
data = {(runtime / 'grafana-data').as_posix()}
logs = {(runtime / 'grafana-logs').as_posix()}
plugins = {(runtime / 'grafana-plugins').as_posix()}
provisioning = {provisioning.as_posix()}
[security]
admin_user = admin
admin_password = {password}
[auth.anonymous]
enabled = true
org_role = Viewer
[users]
allow_sign_up = false
[analytics]
reporting_enabled = false
check_for_updates = false
''', encoding="utf-8")
print("Configured localhost-only Grafana with anonymous read-only dashboard access.")
