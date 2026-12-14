#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../references/satisfactory-monitoring"
docker compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres < "$here/schema.sql"
# Publish atomically to the running stack's file provider.
tmp=$(mktemp grafana/dashboards/.blueprint-designer.XXXXXX)
trap 'rm -f "$tmp"' EXIT
install -m 644 "$here/dashboard.json" "$tmp"
mv -f "$tmp" grafana/dashboards/blueprint-designer.json
python3 -IB "$here/../factory-dashboards/folders.py" --links-only
