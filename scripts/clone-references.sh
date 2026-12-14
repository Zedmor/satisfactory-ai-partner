#!/usr/bin/env bash
# Clones the upstream projects studied in docs/ into references/ (gitignored).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)/references"
mkdir -p "$root"
for r in StuartMeeks/ficsit-foreman uniqueSimon/FactorySpawner mike623/factory-archive \
         featheredtoast/satisfactory-monitoring etothepii4/satisfactory-file-parser \
         ftovaro/satisfactory-blueprints Fade97/satisfactory-logistics-map porisius/FicsitRemoteMonitoring; do
  dest="$root/${r#*/}"
  [ -d "$dest" ] && { echo "skip $r (exists)"; continue; }
  git clone --filter=blob:none "https://github.com/$r.git" "$dest"
done
