#!/bin/bash
# mutate -> wkbatch -> triage loop over the ASAN WebCore shell.
#
# usage: fuzz_webcore.sh <iterations> [batch-size] [per-page-ms] [start-iter]
#
# start-iter resumes a paused campaign: the mutator seed is 1440 + iter, so the
# same iteration number always regenerates the same page set.
#
# A batch is a chain of wkbatch processes. wkbatch aborts (exit 3) on its first
# timeout instead of tearing the view down mid-JS, so the shell restarts it at the
# next page. That costs ~0.4 s per wedged page and removes the teardown race that
# produced unreproducible UAF reports in the earlier harness.
set -u
ITER=${1:-100}
BATCH=${2:-250}
PAGE_MS=${3:-2000}
START=${4:-0}

ROOT=${WK_FUZZ_ROOT:-/tmp/wk-fuzz}
BIN="$HOME/wk-asan/bin"
SEEDS=${WK_SEEDS:-/tmp/wk-seeds}
MUT=/mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/mutate.py
FIND="$ROOT/findings"
STATS="$ROOT/stats.txt"

mkdir -p "$ROOT/q" "$FIND"
if ! ls "$SEEDS"/*.html >/dev/null 2>&1; then echo "no seeds in $SEEDS"; exit 1; fi

export DISPLAY=:0
export WEBKIT_EXEC_PATH="$BIN"
export LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1
export LIBGL_ALWAYS_SOFTWARE=1
export WEBKIT_DISABLE_DMABUF_RENDERER=1
export GSK_RENDERER=cairo
export GDK_BACKEND=x11

pages=0; hangs=0; hits=0
say() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" | tee -a "$STATS"; }

# run_batch <log> <page>...  -> loads every page, restarting after each timeout.
# the log carries PAGE/OK/TIMEOUT/DONE/SUMMARY/ASAN text.
run_batch() {
  local log=$1; shift
  local list=("$@") n=$# start=0 guard=0
  : > "$log"
  while [ "$start" -lt "$n" ] && [ "$guard" -lt 400 ]; do
    ( cd "$BIN" && ./wkbatch "$PAGE_MS" "${list[@]:$start}" ) >> "$log" 2>&1
    local rc=$?
    if [ "$rc" -eq 3 ]; then
      local done_n
      done_n=$(grep '^DONE ' "$log" | tail -1 | cut -d' ' -f2)
      [ -n "${done_n:-}" ] || break
      start=$((start + done_n))
    else
      break
    fi
    guard=$((guard + 1))
  done
}

# isolate <page> [force]  -> echo verdict; keeps evidence in findings/
# force=1 skips the js-spin gate: a page that printed ASAN text is worth a run even
# if it also spins a huge loop.
isolate() {
  local page=$1 force=${2:-0}
  [ -f "$page" ] || { echo flake; return; }
  if [ "$force" -eq 0 ] && python3 "$MUT" --check "$page"; then
    echo js-spin
    return
  fi
  local base; base=$(basename "$page")
  local iso="$FIND/$base.iso"
  ( cd "$BIN" && ./wkbatch $((PAGE_MS * 3)) "$page" ) > "$iso" 2>&1
  local rc=$?
  if grep -q 'AddressSanitizer' "$iso"; then
    cp "$page" "$FIND/$base"; echo "asan"
  elif [ "$rc" -eq 3 ]; then
    cp "$page" "$FIND/$base"; cp "$iso" "$FIND/$base.report"; echo hang
  elif [ "$rc" -ne 0 ]; then
    cp "$page" "$FIND/$base"; cp "$iso" "$FIND/$base.report"; echo "death:$rc"
  else
    echo flake
  fi
}

say "start iter=$START..$((ITER-1)) batch=$BATCH pagems=$PAGE_MS seeds=$SEEDS"

for ((it=START; it<ITER; it++)); do
  Q="$ROOT/q/i$it"
  rm -rf "$Q"; mkdir -p "$Q"
  python3 "$MUT" "$SEEDS" "$Q" "$BATCH" $((1440 + it)) > /dev/null || { say "mutate failed"; exit 1; }

  mapfile -t LIST < <(ls "$Q"/*.html)
  log="$ROOT/q/log.$it"
  run_batch "$log" "${LIST[@]}"

  n_ok=$(grep -c '^OK ' "$log" || true)
  n_to=$(grep -c '^TIMEOUT ' "$log" || true)
  n_asan=$(grep -c 'ERROR: AddressSanitizer' "$log" || true)
  pages=$((pages + n_ok + n_to))
  hangs=$((hangs + n_to))

  if [ "$n_asan" -gt 0 ]; then
    # attribute by the PAGE marker that preceded the first report: a wedged page can
    # keep the batch alive long after the report was printed
    aline=$(grep -n 'ERROR: AddressSanitizer' "$log" | head -1 | cut -d: -f1)
    culprit=$(awk -v L="$aline" 'NR<L && /^PAGE /{p=$3} END{print p}' "$log")
    say "SIGNAL iter=$it asan=$n_asan culprit=${culprit:-unknown}"
    cp "$log" "$FIND/batch-$it.log"
    # a report that only fires inside a batch needs its prefix to be replayable
    mkdir -p "$FIND/iter-$it"
    cp "$Q"/*.html "$FIND/iter-$it/" 2>/dev/null
    say "  archived $(ls "$FIND/iter-$it" | wc -l) pages + log for replay"
    if [ -n "${culprit:-}" ] && [ -f "$culprit" ]; then
      base=$(basename "$culprit")
      cp "$culprit" "$FIND/$base.logged"
      v=$(isolate "$culprit" 1)
      say "  isolate -> $v"
      case $v in asan|death:*|hang) hits=$((hits + 1));; esac
      [ "$v" = js-spin ] || rm -f "$culprit"
    fi
  fi

  # timeouts that are not JS spins are worth a second look in isolation
  if [ "$n_to" -gt 0 ]; then
    mapfile -t TOS < <(grep '^TIMEOUT ' "$log" | cut -d' ' -f3 | head -6)
    for p in "${TOS[@]}"; do
      [ -f "$p" ] || continue
      v=$(isolate "$p")
      case $v in
        hang) say "  timeout-hit $(basename "$p") -> hang"; hits=$((hits + 1));;
        asan|death:*) say "  timeout-hit $(basename "$p") -> $v"; hits=$((hits + 1));;
      esac
    done
  fi

  say "iter=$it pages=$pages to=$n_to asan=$n_asan hits=$hits"
  # keep the page set when a report showed up, even if no single page reproduced
  [ "$n_asan" -gt 0 ] || rm -rf "$Q"
done

say "done pages=$pages timeouts=$hangs hits=$hits findings=$FIND"
ls -la "$FIND" 2>/dev/null | head -20
