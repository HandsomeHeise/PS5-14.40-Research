#!/bin/bash
# One run of the deterministic reproducer, full report, plus a no-pressure control.
set -u
BIN="$HOME/wk-asan/bin"
P=${1:-/tmp/wk-s7/v_pad1.html}
export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1
export LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 GSK_RENDERER=cairo GDK_BACKEND=x11

( cd "$BIN" && ./wkbatch 40000 "$P" ) > /tmp/verify.out 2>&1
echo "rc=$?"
echo "== marker lines"
grep -E '^(PAGE|OK|TIMEOUT|DONE|SUMMARY: Address)' /tmp/verify.out | head
echo "== report"
grep -A11 'ERROR: AddressSanitizer' /tmp/verify.out | head -13
echo "== region"
grep -m1 'located .* inside of' /tmp/verify.out
echo "== freed by (first 8)"
awk '/^freed by thread/{f=1} f&&/^    #[0-9]/{print; c++} c>8{exit}' /tmp/verify.out
echo "== how many reports"
grep -c 'ERROR: AddressSanitizer' /tmp/verify.out
