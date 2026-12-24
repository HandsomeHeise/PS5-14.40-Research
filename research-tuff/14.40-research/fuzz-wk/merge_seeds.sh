#!/bin/bash
# Merge the generated seed families into one corpus for the mutator.
set -u
OUT=/tmp/wk-seeds
rm -rf "$OUT"; mkdir -p "$OUT"
for d in /tmp/wk-cand /tmp/wk-dvall /tmp/wk-pages200 /tmp/wk-dv; do
  [ -d "$d" ] || continue
  for f in "$d"/*.html; do
    [ -e "$f" ] || continue
    cp "$f" "$OUT/$(basename "$d")_$(basename "$f")"
  done
done
echo "seeds: $(ls "$OUT" | wc -l)"
