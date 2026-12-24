#!/bin/bash
# Rate each shrink-window variant: asan hits out of N runs.
set -u
BIN="$HOME/wk-asan/bin"
D=${1:-/tmp/wk-shrink}
N=${2:-8}
TMO=${3:-20000}
export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1
export LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 GSK_RENDERER=cairo GDK_BACKEND=x11

for p in "$D"/v_*.html; do
  h=0; ok=0; to=0
  for i in $(seq 1 "$N"); do
    ( cd "$BIN" && ./wkbatch "$TMO" "$p" ) > "/tmp/sv.$$.$i" 2>&1
    if grep -q 'ERROR: AddressSanitizer' "/tmp/sv.$$.$i"; then h=$((h+1));
    elif grep -q '^OK ' "/tmp/sv.$$.$i"; then ok=$((ok+1));
    else to=$((to+1)); fi
  done
  rm -f /tmp/sv.$$.*
  echo "$(basename "$p" .html): asan=$h/$N ok=$ok slow=$to"
done
