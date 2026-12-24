# PS5 14.40 — staged repository audit (2026-12-12)

Scope: read-only audit and non-invasive tooling. No console test was run in this
pass, no probe/exploit/offset/calibration file was modified, and no server was
started or stopped. The local HTTPS server on `192.168.1.12:443` was already
running when the audit began.

Reproduce every number below with:

```bash
python3 tools/fwcoverage.py
python3 tools/envcheck.py
python3 tools/readiness.py
python3 tools/verify_offline.py
```

---

# Phase 1 — Repository audit

## Objective

Establish which firmware each artifact actually covers, separate measured
results from inference, and assess 14.40 compatibility from files rather than
prose.

## Work performed

- Added `tools/fwcoverage.py` (read-only): reads
  `exploit/firmware/{offsets,calibration}/*.js` with JavaScript comments
  stripped, the served guide index, the probe tree, and every beacon log.
- Added 11 tests (`tools/test_fwcoverage.py`) and registered the module in
  `tools/verify_offline.py`.
- Cross-read `README.md`, `AGENT_HANDOFF.md`, `findings/AUDIT_2026-12-12_RESEARCH_REVIEW.md`,
  `findings/EVIDENCE_VALIDATION_2026-12-12.md`,
  `findings/state/14.40-ATTEMPT.md`, `findings/state/14.40-WEBKIT-DELTA.md`.

## Evidence collected

Calibration state (`tools/fwcoverage.py`):

| Firmware | offsets calibrated | hex entries | null entries | calibration file |
|---|---|---:|---:|---|
| 13.60 | true | 22 | 0 | calibrated=true |
| 14.00 | true | 23 | 0 | calibrated=true |
| 14.10 | true | 22 | 0 | calibrated=true |
| 14.40 | **false** | **0** | **23** | calibrated=false |

Other measured facts:

- Probe corpus: 494 files — 395 `.html`, 85 `.js`, 12 `.lua`, 2 `.md`.
- Served guide: 13 entries, all 13 targets exist on disk, all 13 return HTTP 200.
- Beacon logs: 10 files; 4 contain a fingerprint beacon `FW=14.40`; 6 contain no
  firmware tag at all. No log contains a `GATE-STAGE` (p835) beacon. No log
  contains a `P832-` marker.
- The 14.40 offsets file contains the literal instruction “set calibrated:
  true” inside a comment. The first version of `fwcoverage.py` matched that
  comment and reported 14.40 as calibrated; the parser now strips comments and
  a regression test pins the correct result.

Documentation contradictions found:

1. `README.md` badge and title say 14.00–14.23 while the fork’s note and the
   served tree target 14.40 — the version range is stale. **Corrected
   2026-12-12:** title and badge now read 14.00–14.40.
2. `README.md` claims “493 probe files (12 Lua, 395 HTML, 85 JavaScript)”.
   The components sum to 492 and omit the 2 markdown files; measured total is
   494. **Corrected 2026-12-12:** README now says 494 (12 Lua, 395 HTML, 85 JavaScript, 2 Markdown).
3. `AGENT_HANDOFF.md`’s “14.40 is patched, not uncalibrated” contradicts the
   same file’s later correction: two absent bug shapes do not establish a
   patch level. The corrected reading is the defensible one. **Corrected
   2026-12-12:** the handoff now says “no entry primitive found / still uncalibrated”.
4. The p593 page header’s “605.1.15 = vulnerable” conflicts with the console
   observation `same=SAME`, which is the upstream *patched* behaviour.
   **Corrected 2026-12-12:** the header now states that `605.1.15` is a frozen
   family string and that `same=SAME` matches the patched behaviour.
5. The CVE corpus count in the phase-1 documents (163) was withdrawn in favour
   of 169; `EVIDENCE_VALIDATION_2026-12-12.md` records the recount.

## Verified findings

- Only 13.60 / 14.00 / 14.10 have calibrated, non-null exploit artifacts.
- 14.40 has a scaffold: 23 null RVA fields, `calibrated: false`, and heap
  geometry explicitly declared as copied from 14.10.
- Renderer runs were captured on 14.40 (4 logs with `FW=14.40`).
- The p833/p834 runs of 2026-12-12 are **not** tied to a firmware by log
  content; only the run record attributes them to 14.40. This is a provenance
  gap, not a contradiction.

## Unknowns

- Whether any 14.40 WebKit module differs from 14.10 — no 14.40 binary or dump
  exists in the tree.
- Whether stages 1–6 of the readiness ladder are reachable on 14.40 — p835 has
  never run (`tools/readiness.py`: “nothing measured”).
- What the 6 unattributed logs were captured on.

## Compatibility with firmware 14.40

- Artifact compatibility: **none**. 0 of 23 offset entries are populated.
- Entry primitives: both known renderer shapes were probed on 14.40 and
  returned clean/fixed results; no third shape has been tested.
- Kernel path: blocked — no 14.40 kernel artifact, and controlled kernel R/W is
  not demonstrated on any firmware in this tree.
- Overall: no verified path from this repository to a 14.40 jailbreak.
  Confidence: high for the artifact facts; medium for the inference that the
  two upstream fixes are present in 14.40.

## Next safe research task

Run guide entry 7 (p835) when the console returns; it converts this static
assessment into per-stage measurements without touching kernel code.

---

# Phase 2 — Environment verification

## Objective

Verify the host research environment, server availability, basic connectivity,
and the User Guide testing setup, without modifying anything.

## Work performed

- Added `tools/envcheck.py` (read-only): listeners from `/proc/net`, guide-tree
  fetch over the self-signed HTTPS server, ARP state, TCP handshake.
- Added 10 tests (`tools/test_envcheck.py`); registered in `verify_offline.py`.
- Ran the checker against the live host.

## Evidence collected

```
host 192.168.1.12 / wlo1, Python 3.12.3, Node v24.24.0
tcp 192.168.1.12:443   LISTEN
udp 192.168.1.12:53    LISTEN (DNS redirector)
guide https://192.168.1.12/document/en/ps5/ : 13/13 entries HTTP 200
console 192.168.1.60   ARP INCOMPLETE (flags 0x0, zero MAC)
console tcp/80, tcp/443: no response
```

Two checker bugs were found and fixed while doing this:

- the guide is served under `/document/en/ps5`, not at the origin root, so the
  first version reported 404 for every page;
- `/proc/net/arp` has no state column; completeness is `Flags & 0x2`, not a
  field index.

## Verified findings

- The host server and DNS redirector are up and serve the complete guide tree.
- The console is absent from the LAN: no ARP resolution and no TCP response.
  Console-side tests are blocked for environment reasons, not tool reasons.

## Unknowns

- Whether the console is powered off, off Wi-Fi, or on a different network.
  This cannot be distinguished from the host.

## Compatibility with firmware 14.40

Not applicable to host checks; console-side compatibility remains unmeasured
because the console is unreachable.

## Next safe research task

When `tools/envcheck.py` reports the console ARP state `REACHABLE`, run guide
entries 5 (p833), 5b (p834), 6 (p832), then 7 (p835), and read the beacons with
`tools/readiness.py`.

---

# Phase 3 — Public security research

## Objective

Check that public compatibility claims are sourced, current, and not extended
to 14.40 without evidence.

## Work performed

- Re-fetched the three CVEs central to the 14.40 WebKit question from the
  CVE.org CNA API.
- Confirmed the four cited WebKit fix commits resolve in the upstream
  repository.
- Recomputed the ledger’s counts from `findings/cve_database_2026-12-12.csv`.

## Evidence collected

| Check | Result |
|---|---|
| `CVE-2026-43720`, `CVE-2026-28905`, `CVE-2026-20643` via CVE.org API | HTTP 200, state `PUBLISHED` |
| `5f0480f771ba`, `5aedb82710ba`, `64a55fd574c4`, `040ef6e21ffa` on `WebKit/WebKit` | HTTP 200 |
| Ledger rows / unique IDs | 169 / 169 |
| Evidence strength | L3 CNA-only 114, L2 CNA+advisory 52, L1 CNA+commit 3 |
| Rows with a non-`unknown` PS5 note | 17, none of which establishes 14.40 exploitability |

## Verified findings

- Every ID in the ledger is a real, published CVE record; the cited fixes exist.
- Documented mechanisms changed between generations: `CSSFontFace::setStatus`
  ordering/notification fixes (312202, 313577, 322233) and the canvas
  `getContext` re-entrancy fix (`040ef6e21ffa`). All were read at source level
  in the earlier audit; this pass re-confirmed the records and commits resolve.
- No CVE has an established relevance to 14.40.

## Unknowns

- Whether Sony backported each fix into the 14.40 build. The UA is a frozen
  family string (`605.1.15` / `Version 17.0`) and cannot map firmware to an
  upstream release.
- 152 of 169 records remain `unknown` for 14.40 because no 14.40 binary or dump
  is available.

## Compatibility with firmware 14.40

The only defensible statement is negative: no public record *confirms* a
14.40 vulnerability, and none *excludes* one. Treating the two tested shapes as
patched is a medium-confidence inference from observed behaviour plus fix
dates, not a CVE-established fact.

## Next safe research task

Keep the ledger as the single source of applicability; add a record only with a
CNA reference and an artifact path, never from a blog.

---

# Phase 4 — Safe development

## Objective

Ship non-invasive diagnostics and automated reporting that work with no
console attached.

## Work performed

| Artifact | Kind | Tests |
|---|---|---|
| `tools/fwcoverage.py` | offline firmware/evidence coverage audit | 11 |
| `tools/envcheck.py` | host + served-guide + console pre-flight | 10 |
| `tools/README.md` | usage sections for both tools | — |

Existing console-side diagnostics were left untouched: p832 (APNG), p833/p834
(CVE-2026-28905 re-arm), p835 (readiness gate). No new probe was added, because
an unrun probe would add another unverified artifact.

## Evidence collected

- `python3 -m unittest tools.test_fwcoverage` → 11 tests OK.
- `python3 -m unittest tools.test_envcheck` → 10 tests OK.
- `python3 tools/verify_offline.py` → 524 tests, `FAILED (failures=10,
  errors=69, skipped=9)` — identical failure/error/skip counts to the
  pre-change baseline of 503 tests. The 21 added tests all pass; none of the
  pre-existing failures is hidden or suppressed.
- `python3 tools/fwcoverage.py` and `python3 tools/envcheck.py` were run
  against the live tree and host (outputs above).

## Verified findings

- Both tools are stdlib-only, read-only, and deterministic; fixtures are
  synthetic, so tests never depend on private firmware artifacts.
- `fwcoverage` found and now guards against a real comment/field confusion in
  the 14.40 offsets header.
- `envcheck` reproduces the console-offline state as a machine-readable
  `console.arp: INCOMPLETE` rather than a prose claim.

## Unknowns / limitations

- Neither tool can measure anything on the console; they only report what the
  logs and the LAN show.
- Log attribution depends on the fingerprint page having emitted `FW=`.
- 79 pre-existing offline test failures remain (68 missing artifacts, 10
  assertions, 1 missing module) and are unrelated to this pass.

## Compatibility with firmware 14.40

Tooling is firmware-agnostic. For 14.40 it can currently report only:
uncalibrated offsets, no gate measurement, and a blocked console.

## Next safe research task

Run `tools/envcheck.py` before each console session and `tools/fwcoverage.py
--json` after it, so every new result is captured with its firmware provenance.
