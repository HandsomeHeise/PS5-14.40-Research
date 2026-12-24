#!/bin/bash
# Run every targeted probe page several times, report any ASAN.
set -u
BIN="$HOME/wk-asan/bin"
D=${1:-/tmp/wk-probes}
N=${2:-6}
TMO=${3:-15000}
export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1
export LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 GSK_RENDERER=cairo GDK_BACKEND=x11

total=0; hits=0
for p in "$D"/*.html; do
  h=0
  for i in $(seq 1 "$N"); do
    ( cd "$BIN" && ./wkbatch "$TMO" "$p" ) > "/tmp/pr.$$.$i" 2>&1
    if grep -q 'ERROR: AddressSanitizer' "/tmp/pr.$$.$i"; then
      h=$((h+1)); cp "/tmp/pr.$$.$i" "$D/$(basename "$p").asan.$i"
      echo "  ASAN $(basename "$p") run $i"
    fi
  done
  total=$((total+N)); hits=$((hits+h))
  echo "$(basename "$p"): $h/$N"
  rm -f /tmp/pr.$$.$i
done
echo "== asan=$hits/$total"
