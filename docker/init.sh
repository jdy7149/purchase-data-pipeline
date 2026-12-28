#!/bin/sh
# The official PostgreSQL image runs this once on an empty data volume.
set -eu
cd "${SQL_DIR:-/bootstrap}"
psql -X -v ON_ERROR_STOP=1 --single-transaction -f - --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" --set=app_password="$PIPELINE_PASSWORD" <<'SQL'
CREATE ROLE pipeline_user LOGIN PASSWORD :'app_password';
CREATE SCHEMA core AUTHORIZATION pipeline_user;
CREATE SCHEMA staging AUTHORIZATION pipeline_user;
CREATE SCHEMA audit AUTHORIZATION pipeline_user;
CREATE SCHEMA mart AUTHORIZATION pipeline_user;
SET ROLE pipeline_user;
\i create_core.sql
\i create_load_issues.sql
\i reconcile.sql
\i create_mart.sql
\i create_runs.sql
SQL
