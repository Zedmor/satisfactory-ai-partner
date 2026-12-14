#!/usr/bin/env bash
# Downloads the community blueprints that tile-bp.mjs uses as templates (real game objects it copies and edits) into
# downloads/scim-<id>/bp.sbp + bp.sbpcfg. downloads/ is gitignored: these are other people's blueprints, fetched for
# personal use only; do not commit or redistribute them. Source: satisfactory-calculator.com (no login needed).
# Usage: scripts/fetch-templates.sh            (skips ids that are already there; SF_DOWNLOADS overrides the folder)
set -euo pipefail
dest="${SF_DOWNLOADS:-$(cd "$(dirname "$0")/.." && pwd)/downloads}"
base="https://satisfactory-calculator.com/en/blueprints/index"
# id|name as on the site (tile-bp loads 2654 2475 4047 10013 10327 up front, the rest on demand for facility buildings)
templates=(
  "2654|Early+game+Modular+Frame+Factory+9.5+per+minute" "2475|Computer+7.5m+v1.0" "4047|Coal+power+plant+2700MW+v1.1"
  "10013|Ultracompact+Ultraquick+Rubber+and+Plastic+(500400)" "10327|SFS+Foundry+x3" "12364|JRL+Coal+Power+Plant"
  "8369|Fuel+Generator+Plant" "8371|75GW+Clean+Nuclear+Power+Plant" "11161|Big+Brother+Fluid+Buffer"
  "11708|Gursoys+fuel+station" "11709|Gursoys+restock+station" "11103|Elevated+Rail+Loading+Station"
  "11110|Elevated+Fluid+Rail+Loading+Station" "11423|Train+Tunnel+Station"
  "11488|Sulfuric+Acid+Refinery+6000+cubic+metters+per+minute" "11145|Basic+Drone+Station+w+InputOutput+Mk.1"
  "10299|Drone+Station" "10412|Reanimated+SAM+with+Miner+and+Drone+Port"
)
mkdir -p "$dest"
for t in "${templates[@]}"; do
  id="${t%%|*}"; name="${t#*|}"; d="$dest/scim-$id"
  if [ -s "$d/bp.sbp" ] && [ -s "$d/bp.sbpcfg" ]; then echo "skip $id (exists)"; continue; fi
  mkdir -p "$d"
  curl -fsSL --retry 2 -o "$d/bp.sbp" "$base/download/id/$id/name/$name"
  curl -fsSL --retry 2 -o "$d/bp.sbpcfg" "$base/download-cfg/id/$id/name/$name"
  if head -c 64 "$d/bp.sbp" | grep -qi '<html\|<!doctype'; then echo "error: $id returned a web page, not a blueprint" >&2; rm -rf "$d"; exit 1; fi
  echo "got  $id ($(wc -c < "$d/bp.sbp") bytes)"
  sleep 1.5   # be polite to the site
done
echo "templates in $dest"
