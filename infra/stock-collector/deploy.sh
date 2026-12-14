#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
monitoring_dir=${MONITORING_DIR:-../../references/satisfactory-monitoring}
monitor=(docker compose --project-directory "$monitoring_dir")
# Use the running monitoring DB's existing connection settings. Pass only the
# required values to the sidecar, never the complete monitoring environment.
export STOCK_DB_PASSWORD
STOCK_DB_PASSWORD=$("${monitor[@]}" exec -T postgres printenv POSTGRES_PASSWORD)
"${monitor[@]}" exec -T postgres sh -ec 'exec psql -X -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-${POSTGRES_USER:-postgres}}"' < schema.sql
"${monitor[@]}" exec -T postgres sh -ec 'exec psql -X -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-${POSTGRES_USER:-postgres}}"' < history.sql
docker compose --env-file "$monitoring_dir/.env" -f compose.yaml up -d --build
