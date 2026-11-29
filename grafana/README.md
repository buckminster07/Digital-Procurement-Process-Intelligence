# Grafana integration

## Local Grafana dashboard on Windows

The project includes a provisioned 14-panel dashboard backed by Prometheus and a small Python metrics exporter. Both applications bind to `127.0.0.1`. The dashboard permits local anonymous read-only viewing. Its generated administrator password is stored only in the ignored `.runtime/admin-password.txt` file. Binary archives, databases, logs and credentials stay in `.runtime` and are excluded from source control.

```powershell
python grafana/install_local.py
python grafana/build_dashboard.py
./grafana/start_local.ps1 -OutputDirectory outputs/demo
```

Open http://127.0.0.1:3000/d/procurement-local. To use real outputs, pass `outputs/bpi2019` or another generated output directory to the start script. To stop the services, run `./grafana/stop_local.ps1`. The stop script checks the recorded process creation time before terminating a process. If services are already running, stop them before choosing another output directory.

For lower-memory computers, analyze a reproducible whole-case sample first:

```powershell
python procurement.py --xes data/BPI_Challenge_2019.xes --sample-cases 10000 --output outputs/bpi2019-sample
./grafana/start_local.ps1 -OutputDirectory outputs/bpi2019-sample
```

The parser scans the complete XES file but retains at most 10,000 complete traces using reservoir sampling with seed 42. The source scan counts and requested sample size appear in `summary.json`. Dashboard counts reflect retained sampled items; the source label explicitly identifies the sample.

Panels show data source, historical snapshot, analyzed population, candidate-open items, recorded rework, passed estimates, model errors, top handoff bottlenecks and the oldest 50 candidate items. Aggregate queue metrics cover all candidate rows. Item-level series are capped at 50 to bound metric cardinality. The second item table shows predictions anchored to their last event, not estimates freshly made at the current time. Collection timestamps reflect when Prometheus scraped a historical output snapshot.

The exporter reads files on each scrape. Regenerate outputs in a separate directory, then restart the exporter against the completed run. This avoids mixing files from partially written runs. In Colab, download and extract the output ZIP on your computer before starting the local dashboard.

Official download sources and checksums are pinned in `install_local.py`. Setup checks SHA256 before extraction. The downloaded applications retain their respective licenses.

## Existing PostgreSQL-backed Grafana

Use a PostgreSQL data source already connected to your Grafana instance, or provision one you control. Load the pipeline's exported review queue into that database. The notebook does not create a cloud service or transmit credentials.

1. Execute `schema.sql` in the selected PostgreSQL database.
2. Use your database client's CSV import on `review_queue.csv`, preserving the header order.
3. In Grafana, configure a PostgreSQL data source for that database using a read-only database account.
4. Create Table panels with the queries below. Set query format to Table. These are historical snapshot tables, so do not apply today's dashboard time filter.

Open/aging items:

```sql
SELECT case_id, activity, age_days, days_since_last_event,
       rework_so_far, estimated_clearance, estimate_passed, snapshot_utc
FROM procurement_review_queue
ORDER BY estimate_passed DESC, days_since_last_event DESC;
```

Items with recorded corrective activity:

```sql
SELECT case_id, activity, rework_so_far, days_since_last_event
FROM procurement_review_queue
WHERE rework_so_far > 0
ORDER BY days_since_last_event DESC;
```

Stat panel, estimates already passed at the historical snapshot:

```sql
SELECT count(*) AS items_to_review
FROM procurement_review_queue WHERE estimate_passed;
```

CSV import using psql's client-side command:

```text
\copy procurement_review_queue FROM 'review_queue.csv' WITH (FORMAT csv, HEADER true)
```

For later refreshes, replace the prior snapshot in a database transaction rather than appending duplicate snapshots. Keep `snapshot_utc` visible. Mark demo dashboards **SYNTHETIC DEMO**. Capturing the configured Grafana panels after importing real outputs provides evidence of actual dashboard work.
