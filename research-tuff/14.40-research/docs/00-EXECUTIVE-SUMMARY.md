# 14.40 — executive summary

**One page. Read this before touching the console.**

## State

- The console auto-updated from 14.23 to **14.40** on 2026-12-03. No downgrade.
- Everything built against 14.23 is presumed closed. That is a presumption, not a fact;
  the first run of this rig is the regression pass that turns it into a fact either way.
- No public 14.40 userland, kernel, or jailbreak exists as of this writing.

## What was true on 14.23 (inherited, for reference only)

| Primitive | 14.23 status | 14.40 status |
|---|---|---|
| Canvas getContext reentry | present, unguarded | unknown — probe 01 |
| Same-type Canvas2D reclaim (43720) | full bidirectional float64 write | unknown — probe 02 |
| FontProxy measureText UAF (673f4df) | live crash | unknown — probe 03 |
| Non-float / pointer read | not found | unknown — probes 04/06 |
| JSC string length/content leak | not found | unknown — probe 04 |
| Kernel primitive | none public | none public |

The 14.23 blocker was never the write. It was the **read**: every read channel reached a
float, and the FPU flushes pointer-valued denormals to zero (DAZ). A pointer leak has to
come from a string/int path, not a canvas getter.

## What this branch does

1. **Regression** — run 00, 01, 02, 03. Record what 14.40 actually closed.
2. **Surface map** — 05, 07 census what is reachable now.
3. **Read hunt** — 04 and 06 hammer string/array/typed-array edge cases for a
   length-vs-backing-store mismatch.
4. **Then** — point the harness at whatever moved. No chain is claimed before a
   primitive reproduces in `results/`.

## Honest odds

A fresh userland primitive on a current firmware is a fuzz-and-diff job, not a lookup.
The rig is built so each run costs one console reboot and produces machine-readable data.
