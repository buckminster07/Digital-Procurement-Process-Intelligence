CREATE TABLE IF NOT EXISTS procurement_review_queue (
    case_id text PRIMARY KEY,
    activity text,
    timestamp timestamptz,
    start timestamptz,
    rework_so_far integer,
    age_days double precision,
    days_since_last_event double precision,
    predicted_days_at_last_event double precision,
    estimated_clearance timestamptz,
    estimate_passed boolean,
    snapshot_utc timestamptz
);
