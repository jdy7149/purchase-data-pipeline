-- Current exceptions for one complete, validated snapshot.
CREATE TABLE IF NOT EXISTS audit.load_issues (
    source_table TEXT NOT NULL,
    source_record BIGINT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'quarantine')),
    reason TEXT NOT NULL,
    payload JSONB NOT NULL,
    PRIMARY KEY (source_table, source_record)
);

-- High-water marks are committed with the corresponding core rows.
CREATE TABLE IF NOT EXISTS audit.load_watermark (
    source_table TEXT PRIMARY KEY,
    high_watermark TIMESTAMPTZ NOT NULL
);

-- Only a verified full export may refresh these candidates.
CREATE TABLE IF NOT EXISTS audit.deletion_candidates (
    source_table TEXT NOT NULL,
    source_key JSONB NOT NULL,
    first_detected_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_table, source_key)
);
