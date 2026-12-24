# PS5 firmware 14.40 — research audit (2026-12-12)

Auditor role: senior security research analyst. This is an audit of the existing
repository and of the progress report dated 2026-12-12. **No exploit code was
written, no console security control was bypassed, and no probe, module, offset
table or calibration file was modified.** Console-side tests referenced here
were executed earlier by the operator; nothing was run on the console during
this audit.

Companion deliverables:
- `findings/CVE_REFERENCE_TABLE_2026-12-12.md` — verified CVE table
- `findings/DIAGNOSTICS_PLAN_2026-12-12.md` — non-invasive reproduction plan
- `findings/state/14.40-WEBKIT-DELTA.md` — prior technical record (unchanged by this audit)

---

## 1. Research verification

### 1.1 Method and coverage

The tree references **163 unique CVE IDs**. Fourteen carry an argument (a probe,
a hypothesis, or a stated blocker); those were verified against the CNA record,
NVD, the vendor advisory, and — where the repo makes a code-level claim — the
upstream WebKit commit itself.

Four upstream artifacts were opened and read:

| Artifact | What was checked | Result |
|---|---|---|
| commit `392f508eef` + Bugzilla 308545 | CVE-2026-28905 mechanism | Matches: `operationPopulateObjectInOSR` / `PhantomNewArrayWithButterfly` unwritten slots |
| commit `97df94ead0` | CVE-2026-64784 mechanism | Matches exactly: `CheckedUint32` offsets, `bool finalize()`, OOM propagation, `44739242 × 'a();'` test |
| commit `040ef6e21ffa` | CVE-2026-43720 mechanism | Matches: reentrant `getContext()` destroys inner context; patched expected output is **`inner === outer`** |
| WebKitGTK WSA-2026-0003/0006/0004, FreeBSD-SA-26:19/26:29/26:62 | affected-version ranges | Match the table in the companion file |

The remaining ~149 IDs are historical context, explicitly-skipped catalogue
rows, or bulk advisory inventory. None is mapped to a 14.40 artifact, so
verifying them individually would not change any conclusion. They are recorded
as **unverified**, not assumed valid.

### 1.2 The decisive verification gap

**No CVE in this repository has an established relevance to PS5 firmware 14.40.**
Every entry is either `unknown` (no 14.40 binary, dump, symbol table, or diff
exists in the tree) or `unsupported` (the claim rests on the User-Agent string).
This is not a gap in effort; it is a structural limitation of the evidence base.

The User-Agent cannot close it. `AppleWebKit/605.1.15` and `Version/17.0` are
frozen fork strings. Apple's current advisory generation is Safari 26.x, which
maps to an entirely different upstream lineage; a PS5 build can be *newer* than
Safari 17.0 in patch content while still printing that UA.

### 1.3 Descriptions that need correction

| Location | Statement | Audit finding |
|---|---|---|
| `probes/phase13_webkit/p593-canvas-uaf-repro.html` header | "PS5 is WebKit 605.1.15 = vulnerable" | **Unsupported inference.** UA is not a security state; and the console's own result (`same=SAME`) contradicts it. Upstream's patched expected output is `inner === outer`, so the observation is evidence of the *fix*. |
| `AGENT_HANDOFF.md` bottom line | "14.40 is patched, not uncalibrated" | **Overbroad.** Two absent bug shapes do not establish a patched firmware. Correct statement: those two shapes did not reproduce; the firmware's patch level is unknown. |
| `TODO.md`, delta §5.1 | CVE-2026-28905 treated as an info-leak candidate | **Inflated relative to the advisory**, which says memory corruption / "unexpected process crash". A leak is a plausible consequence of value confusion, not the documented impact. Keep it labelled a hypothesis. |
| `findings/WEBKIT_CVE_REMAINING_2026.md` | CVE-2026-64784 "browser-testable, slow" | **Incomplete.** The upstream test is `slow!` *and* `skip if … $memoryLimited`. On a console WebContent process the path may be skipped outright, so "testable" needs the memory caveat. |
| `PROBE_INDEX` p832 row (before 2026-12-12) | Probe "WRITTEN" | **False at the time.** The file did not exist. Corrected in the tree on 2026-12-12. |
| delta §5.1 (earlier revision) | JIT tier inferred from a 1 ms clock | **Methodologically invalid**, already corrected: a coarse clock cannot distinguish "no tier-up" from "tier-up invisible". |

---

## 2. Browser environment assessment

### 2.1 Directly measured on the PS5 (beacon-backed)

| Observation | Value | Source |
|---|---|---|
| WebKit string | `605.1.15` | `beacons_20261211_115826.log` and repeats |
| Version string | `17.0` | same |
| Firmware | 14.40 (operator-entered) | `findings/state/14.40-ATTEMPT.md` |
| `WebAssembly` | `undefined` | `092136` (`A-JITFEAT`) |
| `SharedArrayBuffer` | `undefined` | `092136` |
| `OffscreenCanvas` | `undefined` | `092136`, corroborated by p693/p721 |
| `Array.prototype.map` | `[native code]` | `092136` (`A-MAP`) |
| Sparse-array hole semantics | holes preserved (`holesAt=1,3`) | `092136` (`C-HOLES`) |
| Canvas reentrancy result | `inner === outer` (`same=SAME`) | `115826`, `184808`, `001413` |
| FontFace reclaim | `ALL-CLEAN-104`, `UAF1-NOHIT` | same logs |
| Clock tick | **1.000 ms**, i.e. 1 ms timer | `092136` (`A-CLOCK`) |

### 2.2 Available APIs — measured vs assumed

Measured: the table above plus `BigInt`/`Proxy` presence (harness only; needs
console re-confirmation), and the absence of Wasm/SAB/OffscreenCanvas.

**Not** measured: WebGL/WebGL2 availability, `createImageBitmap`,
`ImageDecoder`, `structuredClone`, `FinalizationRegistry`, `Atomics`,
`requestIdleCallback`, service workers, IndexedDB, WebRTC, WebGPU, AudioWorklet.
Any statement about these in the tree is inference, not observation.

### 2.3 Observations that come from Node.js or the host, not the PS5

- Every JIT ratio (3.58 / 3.58 / 9.51 on `node`; 1.31 / 1.31 / 1.29 on
  `node --jitless`) is a **V8 calibration**, not a JavaScriptCore measurement.
  It validates the instrument, not the engine under test.
- All `p832` byte-level assertions (chunk lengths, CRCs, IEND presence, declared
  overrun) were produced by executing the builders in Node.
- All `p835` harness output, including its `GATE-TOTAL 10/100`, is a Node
  artifact: Node's canvas stub is not a real `HTMLCanvasElement`, so `D-` is
  meaningless there.
- `p833`/`p834` harness runs confirm control flow only; their `JIT-CONFIRMED`
  line is V8's answer.

### 2.4 Limits of fingerprinting, stated plainly

1. UA/version strings are fork-frozen and do not identify a build hash.
2. Feature presence is a coarse proxy for patch level: a feature can be absent
   for policy reasons while the vulnerable code remains.
3. Timing measurements on a 1 ms timer cannot resolve sub-millisecond
   differences; only ratios over workloads ≫ tick are usable.
4. A crash identifies *a* memory-safety event; it does not identify *which* bug,
   and it is never evidence of code execution.

---

## 3. Existing test audit — p832, p833, p834, p835

### p832 — malformed APNG decoder

| Item | Detail |
|---|---|
| Intended purpose | Exercise decoder error paths every earlier APNG probe avoided: IDAT cut mid-row (B), declared-length overrun with no CRC/IEND (C, after a 0x41 groom), corrupted CRC (D), plus a valid control (A) and a conforming-short contrast (E) |
| Executed on console? | **No.** Zero runs. The file did not exist until 2026-12-12; it was re-authored to the 2026-12-05 audited design |
| Results | Offline only: script syntax OK; builders produce A 33 087 B / IDAT 16 459 / CRC valid / IEND; B 6 628 B / IDAT 6 583 / CRC valid / no IEND; C declared 16 459 vs 6 583 available / no IEND / no CRC; D IDAT 16 459 / CRC mismatch / no IEND; E fdAT 272 B / IEND |
| Limitations | Phase F (canvas-UAF lane) omitted because the `p682` alias machinery it was specified to reuse is absent from this tree; no decode behavior, timing, or memory data exists |
| Conclusion supported? | Only "the probe is well-formed and the inputs are the intended bytes". **No claim about 14.40's decoder is supported** |

### p833 — CVE-2026-28905 sparse-source re-arm

| Item | Detail |
|---|---|
| Intended purpose | Answer the 2026-11-06 audit: sparse source so `map` skips hole indices, own-property check at skipped indices (not `!== undefined`), trigger only on written indices, dense negative control, object-result arm |
| Executed on console? | **Yes**, three times (`092136`, 09:22 / 09:23 / 09:49) |
| Results | `DENSE-CONTROL-OK`; `HOLE-SEMANTICS-OK` (`holesAt=1,3`); `D-RESULT trials=120,triggerFired=120,ownWritten=720,holesObserved=240,holesFilled=0` → `SPARSE-CLEAN`; `E-RESULT trials=80,holesFilled=0` → `SPARSE-OBJ-CLEAN`; `A-JIT JIT-UNKNOWN` (1 ms tick) |
| Limitations | The trigger fires a type change to force an OSR exit, but **nothing proves the loop was JIT/FTL-compiled**; on an interpreter path a clean result is uninformative. No deopt/exit-count instrumentation exists |
| Conclusion supported? | "No hole-filling observed under this instrument, on this run." **Not** "the engine is not vulnerable", and **not** "the firmware is patched" |

### p834 — dense-source in-map observer

| Item | Detail |
|---|---|
| Intended purpose | Close the gap that p665/p666 could not: read the *live* result array from inside the `map` callback (species constructor capture) and check for an own property ahead of the loop |
| Executed on console? | **Yes**, three times, same log |
| Results | `C-CAPTURE speciesConstructed=10120,capturedAtTrigger=60/60,capturedIsResult=60/60`; `C-RESULT futureOwn=0,pastSlotMismatch=0` → `INMAP-CLEAN`; `B-VERDICT POST-EXACT-CLEAN` (80 trials, 0 divergent); `D-VERDICT UPSTREAM-POC-CLEAN` (420 slots) |
| Limitations | The capture path (subclass species) can push `map` onto the generic path, so a clean result may not exercise the FTL fast path; reading the live array can itself deopt the loop. Both caveats are documented in the probe and delta §5.2 |
| Conclusion supported? | The observer genuinely captured the live array (60/60) and saw no forward write. That is a valid negative for the observed path only |

### p835 — readiness gate

| Item | Detail |
|---|---|
| Intended purpose | Turn "how ready is the chain" into a measured ladder: engine/feature tier, JIT oracle, compact 28905 check, canvas reentrancy entry check, then one `GATE-STAGE` beacon per stage |
| Executed on console? | **No.** Zero runs |
| Results | Offline: syntax OK; harness emits all 7 stage lines and `GATE-TOTAL 10/100 measured=2/7`. `tools/readiness.py` parses real logs and correctly reports "nothing measured"; it parses a synthetic percent-encoded log successfully |
| Limitations | The weights (25/10/20/15/10/10/10) are a **project rubric**, not a measurement. Only stages 0 and 1 are measurable in-page; 2–6 are blocked behind a live entry primitive. The harness score is not a console result |
| Conclusion supported? | The scoreboard is reproducible and refuses to overclaim. It supports **no** claim about 14.40 until stage beacons exist in a log |

---

## 4. Evidence quality

### Confirmed (beacon-backed, reproducible)

1. The 14.40 guide browser reports `605.1.15` / `Version 17.0`, and reports
   `WebAssembly`, `SharedArrayBuffer`, `OffscreenCanvas` as `undefined`.
2. `Array.prototype.map` is native and sparse hole semantics are preserved.
3. Canvas `getContext()` reentrancy yields `inner === outer` — no dangling inner
   context. Upstream's patched expected output is the same `inner === outer`
   pair, so this is positive evidence of the fix, not merely absence of a crash.
4. FontFace/FontFaceSet reclaim probes report `ALL-CLEAN-104` and `UAF1-NOHIT`
   across repeated sessions.
5. p833: 0 filled holes in 240 skipped slots over 120 trigger trials; the dense
   control and hole-semantics controls passed.
6. p834: species capture verified 60/60; 0 future-owned slots; 0 divergent
   post-map slots in 80 trials; 0 divergence in the upstream PoC over 420 slots.
7. The p832 builders are byte-correct against the audited design (lengths, CRCs,
   declared overrun, IEND presence).
8. The JIT oracle separates optimizing from non-optimizing engines at 1 ms
   resolution **on V8** (3.6–9.5× vs 1.3×).

### Not reproduced

1. CVE-2026-43720 canvas UAF — 4 independent console runs, `FAIL-no-uaf`.
2. FontFace UAF — repeated clean sessions.
3. CVE-2026-28905 hole materialization — 0/240 skipped slots, 0/420 PoC slots.

"Not reproduced" means the test did not observe it. It does not mean the code is
absent, and for p833/p834 it is further gated by the unmeasured JIT state.

### Inconclusive

1. Whether the 14.40 engine is patched for CVE-2026-28905.
2. JIT/FTL state on 14.40 (the only measurement attempted returned
   `JIT-UNKNOWN`; the decisive oracle has not run there).
3. Malformed-APNG decode behaviour (never executed).
4. The readiness score (stage 1 unmeasured; stages 2–6 blocked).
5. Whether the p834 species path exercised the fast path.
6. Whether the JavaScriptCore JIT refuses to optimize `eval`-bearing functions
   in exactly the same way V8 does (assumed from engine design, not observed).

### Hypothetical

1. The audit's inference that the 14.40 port has `ENABLE_FTL_JIT PRIVATE OFF`.
2. The readiness weights as a model of "how close" a chain is.
3. The upstream-analysis reading that CVE-2026-28905 can yield a *readable*
   stale value rather than only a crash.
4. That 14.10 heap geometry carries to 14.40 (`calibrated: false`).

### Unsupported

1. Any claim that 14.40 is "patched" overall.
2. Any CVE-to-14.40 version mapping derived from the UA string.
3. "Crash class HIGH" as a statement about exploitability.
4. Any kernel-side statement about 14.40 (no dump, no offsets, no probe).
5. The p832 `PROBE_INDEX` row before 2026-12-12 (described a non-existent file).
6. The original p665/p666 "LIVE, NO LEAK" result (withdrawn; classifier counted
   ordinary callback results as stale data).

---

## 5. Missing evidence

| Gap | Consequence | How it could be closed |
|---|---|---|
| No 14.40 WebKit binary, dump, or symbol table | No CVE can be mapped to the firmware; patch level unknowable | Decrypted module dump + build hash comparison; outside this repo's current capability |
| No JIT/FTL measurement on console | Every array-shape null is uninformative | Run p835/p833 `A-JITRATIO` on the console |
| No p832 console data | Decoder surface untested | Run A (control) first, then B–E under explicit authorization |
| No p835 console data | Readiness is an estimate, not a score | Run guide entry 7 |
| No crash corpus | No datum on renderer memory-safety on 14.40 | Any future crash: capture the last beacon + reproduce once |
| No kernel evidence on 14.40 at all | Kernel claims are 14.10-only | Out of scope for WebKit work |
| Feature surface mostly unmeasured | Cannot reason about reachability of most candidates | D2 extended inventory |
| ~149 CVE IDs unverified | Catalogue completeness, not correctness of live claims | Bulk verification pass if the catalogue is ever used for prioritisation |

---

## 6. Incorrect assumptions (consolidated)

1. **UA ⇒ vulnerability.** `605.1.15 = vulnerable` is false as a rule; the
   console's own `same=SAME` result is the counter-example.
2. **Two absent bug shapes ⇒ patched firmware.** Overbroad; the correct claim is
   "these shapes did not reproduce".
3. **A clean array result ⇒ no bug.** Valid only if the optimized path ran; the
   JIT state is unmeasured, so the inference fails.
4. **1 ms timing can show absence of optimization.** False; absence needs a
   controlled contrast, which is why the oracle was rebuilt.
5. **A crash is progress.** A crash is a liveness/memory-safety datum, not a
   primitive and not evidence of execution.
6. **Advisory silence about a component means the repo may invent it.** Fine as
   a hypothesis (the upstream diffs support the component claims for 64784 and
   43720), but the tree should mark inferred component names as inferred.
7. **Readiness has a percentage before it has measurements.** It does not; the
   rubric exists so the number cannot be invented.

---

## 7. Reproducible, non-invasive diagnostics plan

Full plan: `findings/DIAGNOSTICS_PLAN_2026-12-12.md`. Summary:

| Step | Action | Risk | Output |
|---|---|---|---|
| D0 | ping console; `curl` guide index | none | reachability |
| D1 | `fp.html` — UA/version/firmware | none | engine identity strings |
| D2 | `typeof` feature inventory | none | API tier |
| D3 | `p835` JIT oracle | none (CPU only) | `B-RATIO`, `B-VERDICT` |
| D4 | `p835` sparse-map, no trigger | low | `C-RESULT`, `C-VERDICT` |
| D5 | `p832` variant **A only** | low | valid-decode control |
| D6 | canvas context types, no reentrancy | low | capability map |
| D7 | capture beacon log + hashes | none | reproducible record |

Explicitly excluded: malformed APNG B–E, reentrant `getContext`, FontFace
reclaim, sprays, writes, any exploit module, any offset/calibration file.
Stop conditions: any hang >10 s or WebContent crash ends the session; reboot
before further runs; a crash is recorded as liveness only.

---

## 8. Documentation changes made by this audit

Created:
- `findings/CVE_REFERENCE_TABLE_2026-12-12.md`
- `findings/DIAGNOSTICS_PLAN_2026-12-12.md`
- `findings/AUDIT_2026-12-12_RESEARCH_REVIEW.md` (this file)

Updated (pointers only):
- `AGENT_HANDOFF.md` — link to this audit and its two companions
- `TODO.md` — one item: run the non-invasive diagnostics plan, and record the
  JIT/readiness result before making further 14.40 patch claims

Preserved unchanged: every probe, every exploit module, every firmware offset,
every calibration file, and every existing log.
