#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
umask 077
(
  flock -x 9
  chmod 600 ../.env
  if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?ALERT_RELAY_TOKEN[[:space:]]*=' ../.env; then
    token=$(openssl rand -hex 32)
    printf '\nALERT_RELAY_TOKEN=%s\n' "$token" >&9
  fi
) 9>>../.env
unset ALERT_RELAY_TOKEN DISCORD_BOT_TOKEN
exec docker compose --env-file ../../../bridge/.env --env-file ../.env -f compose.yaml up -d --build
