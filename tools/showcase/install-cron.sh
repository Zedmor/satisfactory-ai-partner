#!/bin/sh
set -eu
umask 077
script=$(realpath "$(dirname "$0")/publish.sh")
state="$HOME/.local/state/factory-showcase"
test -x "$state/venv/bin/python"
test -s "$state/origin.json"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if ! LC_ALL=C crontab -l >"$tmp/original" 2>"$tmp/error"; then
  grep -q '^no crontab for ' "$tmp/error" || { cat "$tmp/error" >&2; exit 1; }
fi
sed '/# factory-dispatch-hourly$/d; /# factory-dispatch-events$/d; /# factory-dispatch-capture$/d' "$tmp/original" >"$tmp/next"
printf '*/5 * * * * "%s" >>"%s/cron.log" 2>&1 # factory-dispatch-events\n' "$script" "$state" >>"$tmp/next"
if test -s "$state/capture.json"; then
  printf '* * * * * "%s" >>"%s/capture.log" 2>&1 # factory-dispatch-capture\n' "$(dirname "$script")/capture.sh" "$state" >>"$tmp/next"
fi
crontab "$tmp/next"
