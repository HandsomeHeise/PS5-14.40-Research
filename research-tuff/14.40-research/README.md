# PS5 14.40 — security research (from zero)

Target: retail PS5 system software **14.40.00** (auto-update, observed 2026-12-03).
Scope: browser userland (WebKit), kernel surface, exploit-chain feasibility.
Starting point: **nothing carries over from 14.23.** The 14.23 canvas write (CVE-2026-43720)
and the FontProxy measureText UAF (673f4df) were both expected to be closed in 14.40 and are
treated as unverified until this rig says otherwise.

**Status: no primitive on 14.40. Nothing in this folder executes code on the console.**

---

## What changed

14.23 research got as far as a repeatable bidirectional float64 write through the canvas
same-type reclaim (43720) and a live FontProxy UAF crash, but no non-float read channel.
14.40 is a fresh branch. The 14.23 work is kept at `../14.23-research/` for reference only.

The first job is a **regression pass**: confirm what 14.40 actually closed, because a
"patched" label without a beacon is a guess. Then map the surface that is still open.

---

## Verdict up front

| Question | Answer |
|---|---|
| Is there a public 14.40 jailbreak? | No. |
| Does 43720 still work on 14.40? | Unknown — probe 09 tests it. |
| Does 673f4df still crash on 14.40? | Unknown — probe 20 tests it. |
| Is there a known JSC string/Int leak on 605.1.15-class? | No public one; must be fuzzed or diffed. |
| Realistic path? | Regression pass → surface map → userland read primitive → kernel bug from scratch. |

---

## Layout

```
README.md                        this file
docs/
  00-EXECUTIVE-SUMMARY.md        one page: what is known, what is assumed
  01-FIRMWARE-LANDSCAPE.md       14.23 -> 14.40, what is public
  02-ATTACK-SURFACE.md           reachable surface with per-row status
  03-EXPLOIT-CHAIN.md            gates and blockers
  04-HARNESS.md                  how to run the DNS/HTTPS User's Guide rig
  05-NEXT-STEPS.md               ordered work queue
  06-REGRESSION-RESULT.md        what 14.40 actually closed
  07-JSC-CRASHES.md              JSC crashes, local fuzz campaigns, differentials
  08-WEBCORE-HUNT.md             616-vs-627 source diff and probe results
  09-CLOSED-THREADS.md           canonical closed-thread table (20 rows)
tools/
  ps5_guide_host.py              DNS + HTTPS + beacon server
  report.py                      beacon JSONL -> markdown
  make_image_corpus.py           truncated / byte-flipped image corpus
probes/                          pages served to the console
  lib/probe.js                   shared reporting
  00-fingerprint.html            UA, feature census, build flags
  05-api-census.html             reachable-surface map
  25-intl-url.html               Intl/URL/Segmenter oracle
  26-array-holes.html            array hole / uninitialised slot oracle
  27-dataview-bounds.html        DataView / ArrayBuffer bounds oracle
  archive/                       20 closed probes
results/                         beacon logs and generated reports
certs/                           self-signed cert, generated on first run
run-host.ps1                     elevated launcher (Windows)
RUN-ALL.bat                      one command
```

---

## Quick start

```powershell
cd 14.40-research
pip install cryptography
.\RUN-ALL.bat
```

On the console:

1. Settings > Network > Set Up Internet Connection > Advanced Settings
2. DNS Settings: **Manual**, Primary = your PC's IP, Secondary = `0.0.0.0`
3. Settings > User's Guide
4. Open `index.html` and run the battery

The console's UA prints as `PlayStation 5/14.40`; the harness logs it on the first beacon.

Every report is written to `results/beacons-*.jsonl`. Convert with:

```powershell
python .\tools\report.py
```

---

## Rules

- **Verified** = observed on 14.40 and recorded in `results/`.
- **Inherited** = observed on an earlier firmware; cited, not re-claimed.
- Negative results are kept. They are the most useful thing a previous branch leaves behind.
- No payloads. The harness serves diagnostic pages.
