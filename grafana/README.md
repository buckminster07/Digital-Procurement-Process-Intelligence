# Grafana integration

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
