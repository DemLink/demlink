"""SQLite table definitions for the local store (ADR-017).

Every table keeps the full item as JSON in ``doc``, next to copies of the
fields that queries filter or sort on. Times in those copies are UTC text in
one fixed format, so text order equals time order.
"""

# Raise this number whenever a table changes. Older files are then refused
# with a clear message instead of failing later in a confusing way.
SCHEMA_VERSION = 2

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS donors (
    donor_id TEXT PRIMARY KEY,
    blood_type TEXT,
    opted_in INTEGER NOT NULL DEFAULT 0,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_donors_bt ON donors(blood_type, opted_in);

CREATE TABLE IF NOT EXISTS requests (
    request_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status, created_at);

CREATE TABLE IF NOT EXISTS contacts (
    request_id TEXT NOT NULL,
    donor_id TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    needs_staff_review INTEGER NOT NULL DEFAULT 0,
    doc TEXT NOT NULL,
    PRIMARY KEY (request_id, donor_id)
);
CREATE INDEX IF NOT EXISTS idx_contacts_donor ON contacts(donor_id, sent_at);
CREATE INDEX IF NOT EXISTS idx_contacts_review ON contacts(needs_staff_review);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_request ON bookings(request_id);

CREATE TABLE IF NOT EXISTS agent_decisions (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_decisions_request ON agent_decisions(request_id, decided_at);

CREATE TABLE IF NOT EXISTS processed_updates (
    update_id INTEGER PRIMARY KEY,
    processed_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS campaign_recommendations (
    rec_id TEXT PRIMARY KEY,
    week TEXT NOT NULL,
    status TEXT NOT NULL,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recs_week_status ON campaign_recommendations(week, status);

CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    doc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS demand_forecasts (
    blood_type TEXT NOT NULL,
    week TEXT NOT NULL,
    centre_id TEXT NOT NULL,
    doc TEXT NOT NULL,
    PRIMARY KEY (blood_type, week, centre_id)
);

CREATE TABLE IF NOT EXISTS local_scheduled_jobs (
    job_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    run_at TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status_run ON local_scheduled_jobs(status, run_at);
"""
