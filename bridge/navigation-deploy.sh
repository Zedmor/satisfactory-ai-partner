#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
test -r .env.game
# Read the host and port from the same configuration used by the monitoring stack.
unset FRM_HOST FRM_PORT
docker compose --env-file ../references/satisfactory-monitoring/.env -f navigation.compose.yaml up -d --force-recreate
