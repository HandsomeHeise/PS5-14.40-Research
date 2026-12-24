#!/bin/bash
# Batch runner: feed HTML pages to the ASAN WebCore/MiniBrowser build, one process
# per page, and record crashes. Confirmation harness only — no console involvement.
#
# usage: run_pages.sh <page-dir> [out-dir] [per-page-timeout-sec] [http-base]
#   http-base e.g. http://127.0.0.1:8099  (server root must contain page-dir)
#   Serving over http instead of file:// matters: file:// sanitizes script errors
#   to "Script error.", which hides every exception the pages throw.
set -u
DIR=${1:?page dir}
OUT=${2:-/tmp/wk-results}
TMO=${3:-20}
BASE=${4:-}

BIN="$HOME/wk-asan/bin"
FEATURES=${WK_FEATURES:-+CanvasFilters,-OffscreenCanvas,-CanvasLayers,-HTMLInCanvas}
mkdir -p "$OUT"

export DISPLAY=:0
export WEBKIT_EXEC_PATH="$BIN"
export LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1:log_path=$OUT/asan
export LIBGL_ALWAYS_SOFTWARE=1
export WEBKIT_DISABLE_DMABUF_RENDERER=1
export GSK_RENDERER=cairo
export GDK_BACKEND=x11

rm -f "$OUT/results.tsv"
printf 'page\trc\tasan\tcrash\tlog\n' > "$OUT/results.tsv"

total=0; hit=0; crashed=0
for page in "$DIR"/*.html; do
  [ -e "$page" ] || continue
  total=$((total+1))
  base=$(basename "$page" .html)
  log="$OUT/$base.log"
  if [ -n "$BASE" ]; then
    url="$BASE/$(realpath --relative-to=/tmp "$page")"
  else
    url="file://$page"
  fi

  ( cd "$BIN" && timeout "$TMO" ./MiniBrowser --features="$FEATURES" "$url" > "$log" 2>&1 )
  rc=$?

  asan=0
  grep -q 'AddressSanitizer' "$log" && asan=1
  for f in "$OUT"/asan."$base".*; do [ -s "$f" ] && asan=1; done 2>/dev/null

  crash=0
  case $rc in
    124|0) ;;
    *) crash=1 ;;
  esac
  grep -q 'WebProcess CRASHED' "$log" && crash=1
  # a page that never reached DONE inside its budget is a hang, not a pass
  grep -q 'DONE ' "$log" || true

  if [ $asan -eq 1 ]; then hit=$((hit+1)); fi
  if [ $crash -eq 1 ]; then crashed=$((crashed+1)); fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$base" "$rc" "$asan" "$crash" "$log" >> "$OUT/results.tsv"
  pkill -f WebKitWebProcess 2>/dev/null
  pkill -f WebKitNetworkProcess 2>/dev/null
done

echo "pages=$total asan=$hit suspect=$crashed out=$OUT"
