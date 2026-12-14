#!/usr/bin/env bash
# Run in WSL to expose a monitoring service on loopback for the Windows browser or bot.
set -euo pipefail
cd "$(dirname "$0")/../references/satisfactory-monitoring"
case "${1:-}" in
  grafana) upstream=3000; local_port=3030 ;;
  prometheus) upstream=9090; local_port=19090 ;;
  *) echo "Usage: $0 grafana|prometheus" >&2; exit 2 ;;
esac
container=$(docker compose ps -q "$1")
address=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$container")
exec systemd-socket-activate -l "127.0.0.1:$local_port" /usr/lib/systemd/systemd-socket-proxyd "$address:$upstream"
