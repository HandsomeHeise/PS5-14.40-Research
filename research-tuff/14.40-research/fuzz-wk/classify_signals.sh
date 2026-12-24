#!/bin/bash
# For each saved batch log: where does the report sit relative to the page markers?
# If a report is immediately followed by the TIMEOUT of the same page, the abort path
# is implicated and the whole class is probably harness noise.
set -u
F=/tmp/wk-fuzz/findings
for log in "$F"/batch-*.log; do
  [ "$(basename "$log")" = "batch-9.log" ] && continue
  line=$(grep -n 'ERROR: AddressSanitizer' "$log" | head -1 | cut -d: -f1)
  [ -n "${line:-}" ] || continue
  echo "================ $(basename "$log") report@$line"
  awk -v L="$line" 'NR>=L-4 && NR<=L+6 && /^(PAGE|OK|TIMEOUT|DONE)/ {print "   ", NR": "$0}' "$log"
  grep -m1 'SUMMARY: AddressSanitizer' "$log" | sed 's/^/    /'
  # stack fingerprint, top three frames
  awk -v L="$line" 'NR>L && NR<=L+3 {print "    "$0}' "$log"
done
