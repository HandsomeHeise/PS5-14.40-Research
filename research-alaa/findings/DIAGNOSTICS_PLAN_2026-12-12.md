# Non-invasive browser diagnostics plan — PS5 14.40

Purpose: make every 14.40 browser statement in this tree reproducible from
beacons, without sending malformed input, triggering a use-after-free, or
writing anything. This plan deliberately excludes p832's malformed variants,
p593's reentrancy trigger, and every spray. Nothing here has been executed yet
except where marked.

Prerequisites (host machine):
```
python3 tools/make_site.py
sudo -v
sudo -n python3 exploit/host/host.py --port 443 --dns --log > host.out 2>&1 &
grep -m1 'beacon log' host.out          # path to the current log
```
Console: Settings → Network → DNS primary and secondary = host LAN IP; open
User's Guide; navigate to `https://<host-ip>/document/en/ps5/`.

Read results with:
```
python3 tools/readiness.py               # newest log
python3 tools/readiness.py --all
```
Beacon lines are percent-encoded; `readiness.py` decodes them.

---

## D0 — Reachability (zero risk)

| Step | Action | Pass signal |
|---|---|---|
| D0.1 | `ping <console-ip>` from host | replies |
| D0.2 | `curl -k -o /dev/null -w '%{http_code}' https://<host-ip>/document/en/ps5/` | `200` |
| D0.3 | Console loads the guide index | guide entries 1–7 visible |

If D0 fails, stop: no browser-side measurement is possible and no conclusion
about 14.40 can be drawn from that session.

## D1 — Engine identity (zero risk)

Open `fp.html` (guide entry 1). Record `WEBKIT`, `VERSION`, `SAFARI`, firmware.

Interpretation limits, to be stated in every report:
- `AppleWebKit/605.1.15` is a **frozen fork string**; PlayStation does not bump
  it per upstream release. It does not identify a patch level.
- `Version/17.0` likewise does not map to Safari 17.0's security state.
- Therefore D1 establishes *what the page reports*, not which CVEs apply.

## D2 — Feature inventory (zero risk)

Read-only `typeof` probes only: `WebAssembly`, `SharedArrayBuffer`,
`OffscreenCanvas`, `BigInt`, `Proxy`, `FinalizationRegistry`, `Atomics`,
`queueMicrotask`, `structuredClone`, `requestIdleCallback`, `WebGLRenderingContext`,
`ImageDecoder`, `createImageBitmap`.

Pass signal: a complete line per feature, all emitted to the beacon log.
Known 14.40 observations to be re-confirmed rather than assumed:
`wasm=undefined`, `sab=undefined`, `oc=undefined` (2026-12-12, `092136`).

## D3 — JIT state (zero risk, CPU-bound ~2 s)

Open `p835.html` (guide entry 7) and read `B-CLOCK`, `B-RATIO`, `B-VERDICT`.
The oracle times one optimizable loop against an identical loop containing a
direct `eval()`, which neither JavaScriptCore nor V8 will optimize, and grows
the workload until the slow sample is ≥15 ms. Decisive thresholds:
`ratio >= 2.0` → `JIT-CONFIRMED`; `ratio <= 1.6` → `JIT-OFF`; else `UNKNOWN`.

Why this is required before interpreting D4: a clean array result on an
interpreter-only path is uninformative, not negative.

## D4 — Sparse-array semantics, no trigger (low risk)

`p835` phase C: 20 sparse `map` trials, own-property check at skipped indices,
type-change trigger only on written indices. Read `C-RESULT`, `C-VERDICT`.

This is the only array test in the plan; it does not construct the
`PhantomNewArrayWithButterfly` shape deliberately and does not spray.

## D5 — Valid-image decode control (low risk)

`p832` variant **A only** (valid 2-frame APNG, correct CRCs, IEND present).
Read `A-valid-control-LOAD` and `A-valid-control-VERDICT`.
Pass signal: `accepted` and `CONTROL-FAIL` absent, i.e. row 0 reads
`ff0000ff`.

Do **not** run variants B–E in this plan: they are the malformed-decoder
experiment and belong to a separate, explicitly authorised session.

## D6 — Canvas capability, no reentrancy (low risk)

Create a canvas and request `2d`, `bitmaprenderer`, `webgl`, `webgl2`; record
which return non-null. No dictionary getter, no re-entrant call, no spray, no
reclaim. This answers "which context types exist" without touching the CVE-2026-43720
shape.

## D7 — Evidence capture (mandatory)

For each run record: beacon log filename, guide entry number, timestamp,
`START`/`DONE` pair, and the terminal verdict line. A run with no `DONE` is an
aborted run and must not be scored.

---

## Stop conditions

Stop immediately and record the last beacon if any of the following occurs:

1. The renderer hangs for >10 s (no `DONE`, page unresponsive).
2. The WebContent process crashes (guide returns to menu or shows an error).
3. Beacon delivery stops mid-sequence while the page remains responsive.

After a crash: reboot the console before any further run, and treat the crash as
a **liveness datum only** — not as a memory-corruption result and not as code
execution.

## Out of scope for this plan

- Malformed APNG variants B–E (`p832`), reentrant `getContext` (`p593`),
  FontFace reclaim (`p563`/`p590`), any spray, any write, any exploit module,
  any firmware offset or calibration file.
- Anything requiring a user gesture, download, or file upload.

## Reproducibility checklist

- [ ] `git rev-parse --short HEAD` recorded with the log
- [ ] `sha256sum` of each probe served, recorded with the log
- [ ] full `A-`/`B-`/`C-`/`D-`/`GATE-` line set retained, not just verdicts
- [ ] clock tick recorded (`B-CLOCK`) so timing claims can be re-checked
- [ ] console firmware version re-entered by hand, not inferred from UA
