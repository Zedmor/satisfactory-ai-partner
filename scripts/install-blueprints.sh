#!/usr/bin/env bash
# Copies generated tile blueprints (.sbp + .sbpcfg) into the game's blueprint folder for one save session (WSL -> Windows).
# Usage: scripts/install-blueprints.sh <bp-dir> <SessionName> [--assembled]
#   <bp-dir>       a tile-bp output folder, e.g. tools/planner/runs/base-1/facilities/PP-1/bp
#   <SessionName>  the session name shown in the game's load menu (the folder name under SaveGames/blueprints)
#   --assembled    also copy the whole-building *-ASSEMBLED.sbp (larger than the designer; experiment E9)
# The game reads blueprints when a session loads: reload the save (or restart) to see new ones.
# SF_SAVEGAMES overrides the Windows SaveGames folder (default: %LOCALAPPDATA%\FactoryGame\Saved\SaveGames via /mnt/c).
set -euo pipefail
src="${1:?usage: install-blueprints.sh <bp-dir> <SessionName> [--assembled]}"; session="${2:?session name required}"
if [ -z "${SF_SAVEGAMES:-}" ]; then
  command -v cmd.exe >/dev/null || { echo "not in WSL: set SF_SAVEGAMES to the SaveGames folder" >&2; exit 1; }
  lad="$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null | tr -d '\r')"
  SF_SAVEGAMES="$(wslpath "$lad")/FactoryGame/Saved/SaveGames"
fi
[ -d "$SF_SAVEGAMES" ] || { echo "SaveGames folder not found: $SF_SAVEGAMES (start the game once)" >&2; exit 1; }
dst="$SF_SAVEGAMES/blueprints/$session"; mkdir -p "$dst"
n=0
for f in "$src"/*.sbp; do
  case "$f" in *-ASSEMBLED.sbp) [ "${3:-}" = "--assembled" ] || continue ;; esac
  cp "$f" "${f%.sbp}.sbpcfg" "$dst/"; n=$((n + 1))
done
echo "copied $n blueprint(s) to $dst"
[ -f "$src/manifest.json" ] && echo "placement order and hand-placed items: $src/manifest.json (and the key plan drawing)"
