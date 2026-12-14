#!/bin/sh
set -eu
umask 077
dir="$HOME/.local/state/factory-showcase"
cd "$(dirname "$0")/../.."
export PATH="$dir/venv/bin:/usr/local/bin:/usr/bin:/bin"
exec /usr/bin/timeout 50s "$dir/venv/bin/python" -B tools/showcase/capture.py
