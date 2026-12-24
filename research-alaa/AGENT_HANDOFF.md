# PS5 14.40 jailbreak research — handoff for the next AI

This documents everything done in this session so another AI (or you) can
continue without re-deriving the results.

## Bottom line (all negative)

**No entry primitive was found on 14.40, and 14.40 is still uncalibrated.**
Both renderer entry primitives this repository has return clean on 14.40. That
is consistent with the upstream fixes but is **not** a proven patch level —
two absent bug shapes do not establish one. There is no known path to a
jailbreak on this firmware from this tree.

| Primitive | 14.10 | your 14.40 | Result |
|---|---|---|---|
| FontFaceSet::load() UAF (313577 et al.) | `HIT-b19-s192-o0-n9` | clean — 4 shapes, 416 buffers | clean (consistent with fix) |
| Canvas `getContext()` UAF (CVE-2026-43720) | `same=DIFFERENT` → UAF | `same=SAME` → no UAF | clean (consistent with fix) |

Even if an entry point existed, **this repo is not a jailbreak on any
firmware.** Its own audit (`findings/PROGRESS_AUDIT.md`): kernel R/W 8/10,
*"Neither demonstrates controlled kernel corruption."*

## 2026-12-12 audit — read this before citing any CVE for 14.40

Five files answer "what is actually verified":

- `findings/AUDIT_2026-12-12_RESEARCH_REVIEW.md` — evidence-qualified review of
  the whole 14.40 WebKit effort, including the list of incorrect assumptions.
- `findings/CVE_DATABASE_2026-12-12.md` + `findings/cve_database_2026-12-12.csv`
  — **all 169** CVE IDs in the tree, each with component, category, affected and
  fixed versions, CNA dates, official references, 14.40 applicability, evidence
  class and outstanding question. Every record was re-fetched from the CVE.org
  CNA API on 2026-12-12; all 169 are PUBLISHED, none fabricated.
- `findings/EVIDENCE_VALIDATION_2026-12-12.md` — phase-2 report: the count is
  **169, not 163** (the earlier figure is withdrawn); 30 identifiers are
  claim-bearing, not 14; 152 of 169 remain `unknown` for 14.40 and 0 are
  established.
- `findings/CVE_REFERENCE_TABLE_2026-12-12.md` — the phase-1 table (14 CVEs),
  retained as written so the two passes can be compared.
- `findings/DIAGNOSTICS_PLAN_2026-12-12.md` — non-invasive, reproducible way to
  collect the missing measurements (no malformed input, no UAF trigger).

Headline from the audit: **no CVE has an established relevance to 14.40.** The
UA (`605.1.15` / `Version 17.0`) is a frozen fork string, so it cannot map the
firmware to any upstream release. Two repo statements are corrected there: the
p593 header's "605.1.15 = vulnerable" (the console's own `same=SAME` is
evidence of the fix — upstream's patched expected output is `inner === outer`),
and the bottom line's "14.40 is patched, not uncalibrated" (two absent bug
shapes do not establish a patch level).

## 2026-12-12 update — CVE-2026-28905 re-arms run on 14.40 (null result)

The live repo is **`/home/mohd-hp/ps5-14.40-jailbreak-research`**; the
`/home/mohd-hp/ps5-research/repo` paths further down are from the earlier 14.40
session and are stale.

- `p833` (sparse-source re-arm): `SPARSE-CLEAN` + `SPARSE-OBJ-CLEAN`, 120 trials
  with the OSR-exit trigger firing every time, 0 filled holes.
- `p834` (dense-source in-map observer): `INMAP-CLEAN` with the species capture
  verified 60/60, plus `POST-EXACT-CLEAN` and `UPSTREAM-POC-CLEAN`.
- Beacons: `exploit/host/logs/beacons_20261212_092136.log`. Details:
  `findings/state/14.40-WEBKIT-DELTA.md` §5.1–§5.3.
- `p665`/`p666` are **retired as CVE oracles** (their `!== undefined` classifier
  counted ordinary callback results as stale data).
- **Interpretation:** null, not a patch claim. After the JIT oracle was
  replaced, the 13:46 re-run measured `A-JITRATIO 2.50` → `JIT-CONFIRMED` on
  14.40, so the JIT was active and the clean result is a genuine negative for
  this shape — not an artefact of an interpreter-only path.

Both open items from the previous update were worked in the same session:

- **JIT oracle replaced.** `A-JIT` (batch/tier-up timing) is gone from p833 and
  p834; `A-JITRATIO` now times an optimizable loop against an identical loop
  containing a direct `eval()`, which JSC/V8 never optimize. Workload is grown
  until the slow sample is >=15 ms, so the ratio does not depend on the timer.
  `>=2.0` -> `JIT-CONFIRMED`, `<=1.6` -> `JIT-OFF`, else `JIT-UNKNOWN`. Validated
  on `node` (3.58/3.58/9.51) and `node --jitless` (1.31/1.31/1.29). **Run on the
  console 2026-12-12 at 13:46:** p833 `2.50`, p834 `3.00` then `2.50` — all
  three returned `JIT-CONFIRMED`.
- **`p832` re-authored and served.** `probes/phase23_info_leak/p832_apng_malformed_decoder.html`
  exists again (it never did in this tree), following the audited A-E design;
  builders verified in Node against the audit's exact byte counts; served as
  `probes/p832.html`, guide entry 6. Phase F (canvas-UAF lane) deferred — its
  `p682` alias machinery is not in this tree.

**Readiness is now a score, not an estimate.** `probes/phase13_webkit/p835-readiness-gate.html`
(guide entry 7) emits one `GATE-STAGE` beacon per chain stage and
`tools/readiness.py` turns those into a number: 0 entry primitive 25, 1 JIT/OSR
10, 2 renderer read 20, 3 info leak 15, 4 module write 10, 5 kernel read 10,
6 kernel R/W + escape 10. Only `PASS` stages score; `BLOCKED`/`UNMEASURED`
never do. 14.40's stage 0 is already FAIL on both entry shapes (p563/p593 clean
and p833/p834 clean), so the cap is 10/100 until a new entry primitive exists;
14.10 scores 60/100 on the same rubric. **80% would require stages 4-6, which
this tree has never demonstrated on any firmware** — no probe can add them.

The console came back online and ran guide entries 5, 5b, 6 and 4 on 2026-12-12
at 13:46–13:47 (`beacons_20261212_092136.log`): p833 `SPARSE-CLEAN` /
`SPARSE-OBJ-CLEAN`, p834 `INMAP-CLEAN` / `POST-EXACT-CLEAN` /
`UPSTREAM-POC-CLEAN`, p832 A/E `LOADED-zero-tail`, B/C/D `LOADED-NO-RESIDUE`,
p332 control `OK`. **Guide entry 7 (p835) has still not run**, so the readiness
score remains unmeasured — that is the one remaining console action.

## What was actually tested (the evidence)

All in `findings/state/14.40-ATTEMPT.md`:

1. **Fingerprint (zero risk)** — `WEBKIT=605.1.15`, `VERSION=17.0`,
   `FW=14.40`. `AppleWebKit/605.1.15` is a frozen string; matching it does
   NOT imply the same security state.
2. **FontFace UAF ruled out** — `p563.html` → `ALL-CLEAN-104`,
   `src/poc/p563i.html` → getter fired but clean, `src/poc/fontload.html`
   ×3 → `CLEAN-104`, `p590.html` → `UAF1-NOHIT`.
3. **Canvas UAF (CVE-2026-43720)** — `p593.html` → `re=1`, `inner=YES`,
   `outer=YES`, `same=SAME`, `FAIL-no-uaf`. Fixed behavior.
4. **Post-branch fix sweep (Stage B)** — 184 memory-safety WebKit commits
   since 2026-07-01; none that is both renderer-reachable AND detectable from
   JS on a retail build. Bug 331938 (`RenderMenuList::updateOptionsWidth()`
   text-transform UAF) probed directly via `src/poc/p332.html`: uninformative
   (free+read in one sync layout pass, nothing to observe).

## File layout

```
/home/mohd-hp/ps5-research/
├── AGENT_HANDOFF.md        # this file
├── repo/                   # cloned upstream (ZigZagBoi1/V14.00-v14.23-Research)
│   │   # shallow clone; our changes committed as one commit
│   ├── exploit/
│   │   ├── firmware/
│   │   │   ├── offsets/14.40.js        # all nulls, calibrated:false
│   │   │   └── calibration/14.40.js    # 14.10 geometry, calibrated:false
│   │   ├── native/
│   │   │   ├── resolve.js              # Mach-O base scanner
│   │   │   └── boot.js                 # module-base fallback + require_offsets gate
│   │   ├── main.js                     # loads resolve.js
│   │   ├── poc/
│   │   │   ├── p332.html               # bug 331938 probe (not run meaningfully)
│   │   │   ├── p563i.html              # instrumented reclaim test
│   │   │   ├── fontload.html           # font-load baseline
│   │   │   └── fingerprint.html
│   │   ├── host/
│   │   │   ├── host.py                 # HTTPS server 443/8443, /beacon/
│   │   │   ├── scripts/fakedns.py      # DNS redirector
│   │   │   ├── document/en/ps5/        # GENERATED site (do not hand-edit)
│   │   │   └── logs/beacons_*.log
│   │   ├── tools/
│   │   │   ├── make_site.py            # builds document/ from probes/
│   │   │   └── make_corpus.py          # upstream regression-test corpus (failed)
│   │   └── findings/
│   │       └── state/14.40-ATTEMPT.md  # full verdict + comparison tables
│   └── host.out                        # live server log
└── webkit-notes/                       # fetched WebKit fix patches (45M)
    ├── patches/*.patch                 # 131 patches downloaded
    └── candidates.tsv                  # 184 memory-safety commit candidates
```

## Network / server setup (recreate if needed)

- PC: `192.168.1.12` on `wlo1`
- PS5: static `192.168.1.60`, DNS both fields = `192.168.1.12`
- ufw inactive
- Server: `cd /home/mohd-hp/ps5-research/repo && sudo nohup python3 exploit/host/host.py --port 443 --dns --log > host.out 2>&1 &`
- Stop: `pkill -f "host.py --port 443"`
- Guide URL on PS5 browser: `https://192.168.1.12/document/en/ps5/`

After testing, reset the PS5 network to Automatic IP + Automatic DNS and run
Test Internet Connection.

## USB situation — could NOT write there

The 58 GB FAT32 USB (`/media/mohd-hp/USB DISK`, `/dev/sdb1`) is **corrupt**:
```
FAT-fs (sdb1): Volume was not properly unmounted. Some data may be corrupt.
FAT-fs (sdb1): error, corrupted directory (invalid entries)
Filesystem has been set read-only
```
The kernel keeps remounting it read-only. `fsck` would repair it but needs
`sudo` (a password is required on this machine; `sudo -n` fails).

**Work committed locally instead** at `/home/mohd-hp/ps5-research/repo`. To
make it portable to another AI, either:
- `fsck.vfat -a /dev/sdb1` (needs sudo), remount, copy the tree; or
- copy `/home/mohd-hp/ps5-research` to another drive / the 1TB disk
  (`/dev/sda2`, ext4, 930 GB, currently unmounted — mount read-write with
  sudo if you need the space).

## What a real continuation would take (honest)

This is **research, not assembly.** Manufacturing a 14.40 jailbreak needs two
unpublished 0-days:

1. **Renderer primitive** — a new unpatched memory bug in 14.40's WebKit.
   None found in the post-branch fix window.
2. **Kernel escalation + R/W** — no public kernel exploit for 14.40, no
   14.40 kernel dump, no debugging port on retail PS5.

To actually attempt it you'd need:
- A local WebKit build with ASan + a debugger (lldb) to reproduce the
  patched bugs and hunt siblings. Blocked on this machine: only 11 GB free
  disk, no `clang`/`cmake`/`ninja`. A debug+ASan WebKit tree needs 60–80 GB.
- Option: reclaim disk (~145 GB unaccounted between `df` and `du`), install
  `clang cmake ninja-build`, or use a ~100 GB cloud VM (~$ few dollars/week).

## Three honest options going forward

A. **Reclaim disk + build WebKit locally** — reproduce both patched UAFs under
   a debugger, learn the primitives, then hunt for siblings. Months, uncertain
   outcome, but it's the real starting line.

B. **Use a cloud VM** — skips the disk/compiler problem entirely; faster path
   to a buildable environment.

C. **Get a console on a firmware with a public jailbreak** — PS5s cannot be
   downgraded; check firmware before buying. This is the only way to actually
   *use* a jailbroken PS5 today.

If you want to keep going, start with A or B and I'll set up the exact clone
+ build commands and the ASan reproduction of both bugs we tested tonight.
