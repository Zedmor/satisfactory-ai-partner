#!/bin/sh
# Run from the local Linux user's crontab with their AWS profile.
set -eu
umask 077
dir="$HOME/.local/state/factory-showcase"
cd "$(dirname "$0")/../.."
export PATH="$dir/venv/bin:/usr/local/bin:/usr/bin:/bin"
exec /usr/bin/timeout 6m "$dir/venv/bin/python" -B tools/showcase/publish.py "$@"
