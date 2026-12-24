# 14.40 — next steps

Ordered. Do not skip 1.

## 1. Regression pass (one run)

Run, in order: `00`, `01`, `02`, `03`. Record the beacon log.

Interpret:

- 01 `witness.sameObject=false` and getterCalls>0 → reentry still present.
- 02 `uaf.same=false` + `stale-read.alias=true` → write still present.
- 03 `then-enter` with `armed=true` then view death → UAF still present.
- Any of the above absent or clean → that primitive is closed on 14.40.

Write the result into `docs/06-REGRESSION-RESULT.md` (create it) with the log filename.
That file replaces speculation with a record.

## 2. Surface map

Run `05` and `07`. Compare `05` output against `../14.23-research/probes/00-fingerprint.html`
results. Anything new in 14.40 is a candidate; anything removed is a closed door.

## 3. Read hunt

Run `04` and `06`. The target is one event where a length or byte count disagrees with the
source. Specifically watch for:

- `repeat-overflow` returning a value instead of throwing → length bug.
- `rab-shrink-view` / `rab-grow-detach-view` returning an out-of-range index → lifetime bug.
- `detached-view` reading a non-zero byte after transfer → use-after-transfer.
- `clone-typedarray` length mismatch → clone copy bug.

If one fires, stop and reduce it to a standalone page before anything else.

## 4. If nothing fires

- Build the fork's `jsc` shell (GTK port, clang, ASAN) and fuzz the string/array surface.
  The 14.23 branch already has a working WebCore fuzz rig; reuse the toolchain.
- Diff the 14.40 WebKit against the 1400 fork if a new source drop becomes available.
- Re-check public channels for a 14.40 CVE. A new one is the cheapest path.

## 5. Do not

- Do not rerun canvas probes that already returned clean. Spinning is not progress.
- Do not claim a primitive from a crash alone. A crash is G2, not G5.
- Do not carry the 14.23 `State` offsets forward without re-deriving them from the fork
  header. The transform is 6 doubles, not 16.
