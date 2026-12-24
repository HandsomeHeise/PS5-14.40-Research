#!/bin/bash
# Replay the deterministic iteration-9 mutant set and count ASAN reports.
# Uses the abort-and-resume contract: wkbatch exits 3 on a timeout, prints DONE n.
set -u
BIN="$HOME/wk-asan/bin"
Q=${1:-/tmp/wk-repro9}
TRIALS=${2:-5}
mapfile -t PAGES < <(ls "$Q"/*.html)
echo "pages=${#PAGES[@]}"

export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1
export LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 GSK_RENDERER=cairo GDK_BACKEND=x11

hits=0
for t in $(seq 1 "$TRIALS"); do
  log=/tmp/rp9.$t
  : > "$log"
  start=0; guard=0
  while [ "$start" -lt "${#PAGES[@]}" ] && [ "$guard" -lt 200 ]; do
    ( cd "$BIN" && ./wkbatch 2500 "${PAGES[@]:$start}" ) >> "$log" 2>&1
    rc=$?
    if [ "$rc" -eq 3 ]; then
      n=$(grep '^DONE ' "$log" | tail -1 | cut -d' ' -f2)
      [ -n "${n:-}" ] || break
      start=$((start + n))
    else
      break
    fi
    guard=$((guard + 1))
  done

  a=$(grep -c 'ERROR: AddressSanitizer' "$log" || true)
  if [ "$a" -gt 0 ]; then
    hits=$((hits+1))
    line=$(grep -n 'ERROR: AddressSanitizer' "$log" | head -1 | cut -d: -f1)
    culprit=$(awk -v L="$line" 'NR<L && /^PAGE /{p=$3} END{print p}' "$log")
    idx=$(awk -v L="$line" 'NR<L && /^PAGE /{n++} END{print n}' "$log")
    echo "trial $t: ASAN x$a first-at-index=$idx page=${culprit##*/} restarts=$guard"
  else
    ok=$(grep -c '^OK ' "$log" || true)
    to=$(grep -c '^TIMEOUT ' "$log" || true)
    echo "trial $t: clean ok=$ok to=$to restarts=$guard"
  fi
done
echo "asan_trials=$hits/$TRIALS"
