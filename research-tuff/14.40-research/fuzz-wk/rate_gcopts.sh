#!/bin/bash
# Rate the reproducer under GC option overrides. JSC reads JSC_<option> from the
# environment, and the web process inherits it. If turning the concurrent collector
# off makes the crash deterministic, the window is a collector-thread race.
set -u
BIN="$HOME/wk-asan/bin"
P=${1:-/tmp/wk-shrink/v_base.html}
N=${2:-6}
export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1
export LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 GSK_RENDERER=cairo GDK_BACKEND=x11

rate() {
  local label=$1; shift
  local h=0
  for i in $(seq 1 "$N"); do
    ( cd "$BIN" && env "$@" ./wkbatch 20000 "$P" ) > "/tmp/gc.$$.$i" 2>&1
    grep -q 'ERROR: AddressSanitizer' "/tmp/gc.$$.$i" && h=$((h+1))
  done
  rm -f /tmp/gc.$$.*
  echo "$label: asan=$h/$N"
}

rate "default"            JSC_dummy=1
rate "noconcurrent"       JSC_useConcurrentGC=0
rate "noconcurrent_nogen" JSC_useConcurrentGC=0 JSC_useGenerationalGC=0
rate "continuous"         JSC_collectContinuously=true
rate "noconcurrent_cont"  JSC_useConcurrentGC=0 JSC_collectContinuously=true
