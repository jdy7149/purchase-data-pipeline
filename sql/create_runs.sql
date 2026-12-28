CREATE TABLE IF NOT EXISTS audit.pipeline_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('running','succeeded','blocked','failed')),
    stage TEXT NOT NULL,
    source_name TEXT NOT NULL,
    metrics JSONB NOT NULL DEFAULT '{}',
    error_type TEXT,
    CHECK ((status = 'running') = (finished_at IS NULL))
);

CREATE OR REPLACE VIEW audit.run_history AS
SELECT run_id, started_at, status, stage, source_name,
       COALESCE(finished_at, clock_timestamp()) - started_at AS elapsed,
       metrics, error_type
FROM audit.pipeline_runs;
