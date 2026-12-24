# Verified CVE reference table — 2026-12-12

Scope: every CVE that this repository uses to justify a probe, a hypothesis, or a
stated blocker. The tree references **163 unique CVE IDs**; the 14 below are the
ones that carry an argument. Everything else is either historical context
(2019–2024 kernel/WebKit background) or a catalogue entry with no claim attached,
and is marked unverified rather than assumed correct.

Primary sources used: `cve.org` CVE Records (CNA text), NVD, vendor advisories
(Apple Support, FreeBSD-SA, WebKitGTK WSA), and the WebKit commit itself where
the repository makes a code-level claim.

Legend for **14.40 relevance**:
- **unknown** — no 14.40 binary, dump, or symbol table exists in this tree, so
  the bug can be neither confirmed nor excluded for that firmware.
- **unsupported** — a claim of relevance exists in the repo but rests on the
  User-Agent string, which is a frozen fork string and not a security state.

---

## A. WebKit / JavaScriptCore CVEs carrying 14.40 hypotheses

| CVE | Official category | Affected versions (per CNA) | Fixed in | Upstream ref | Repo's use | 14.40 relevance |
|---|---|---|---|---|---|---|
| CVE-2026-28905 | Memory corruption — "incorrect handling of unwritten slots in `operationPopulateObjectInOSR` for `PhantomNewArrayWithButterfly`" (CWE-119/120). Apple text: "may lead to an unexpected process crash" | Safari/iOS/iPadOS/macOS/tvOS/visionOS **before 26.5** | Safari 26.5 (2026-05-11) | commit `392f508eef`, Bugzilla 308545; credit Yuhao Hu, Yuanming Lai, Chenggang Wu, Zhe Wang | Primary info-leak hypothesis; p833 (sparse re-arm) and p834 (dense in-map observer) | **unknown** — clean beacons; JIT/OSR state unmeasured, so a clean run is not an exclusion |
| CVE-2026-43720 | Use-after-free — `CanvasRenderingContext::deref` after reentrant `getContext()` (CWE-416) | before Safari 26.5.2 / iOS 26.5.2 etc. | Safari 26.5.2 (2026-06-29) | commit `040ef6e21ffa`, Bugzilla 313175 | p593 entry-primitive test; p835 stage 0 | **unknown** but strongly evidenced as fixed in behavior: console reports `inner === outer` (`same=SAME`), which matches the patched expected output (`outer=…Context2D inner=…Context2D`) |
| CVE-2026-64783 | Use-after-free (CWE-416) | before Safari 26.6 | Safari 26.6 (2026-07-27) | Apple advisory 128066+ | Catalogued candidate ("DOM UAF, needs a click") | **unknown** — no probe written, no repro in tree |
| CVE-2026-64784 | Out-of-bounds access, "improved bounds checking"; upstream: 32-bit offsets overflow in `UnlinkedMetadataTable::finalize()`, treated as OOM after fix | before Safari 26.6.1 etc. | Safari 26.6.1 (2026-08-17) | commit `97df94ead0`, Bugzilla 317632 | Catalogued candidate for a write primitive | **unknown**; also practically gated — upstream regression test is `slow!` and `skip if … $memoryLimited` |
| CVE-2026-65341 | Integer overflow → memory corruption (SVG SMIL repeat count) | before Safari 26.6.1 | Safari 26.6.1 (2026-08-17) | commit `28da9c5a83`, Bugzilla 318405 | Catalogued; described as DoS/limited corruption | **unknown** — not probed |
| CVE-2026-86922 | Type confusion (Wasm GC `br_on_cast_fail` / OMG `ReduceStrength`), arbitrary code execution | before Safari 27 | Safari 27 (2026-09-14) | commit `af957bf204`, Bugzilla 308231 | Catalogued as CVE-2026-86922 | **unsupported** on 14.40 for now: the guide browser reports `WebAssembly undefined`, so the path is not reachable there |
| CVE-2026-43705 | Type confusion (WebCore TransformStream / poisoned iterator), memory corruption | before Safari 26.5.2 | Safari 26.5.2 (2026-06-29) | commit `8fd92b1021`, Bugzilla 314528 | Listed in the candidate table | **unknown** — not probed |
| CVE-2025-31277 | Memory corruption / buffer overflow (JSC), CISA KEV | before Safari 18.6 | Safari 18.6 (2025-07-29) | Apple 124147 | Prior campaign; p637/p638 declared DEAD on 14.10 | **unknown** for 14.40 (never tested there); the "DEAD" result belongs to 14.10 |
| CVE-2023-42916 | Out-of-bounds read (WebKit), information disclosure, exploited in the wild before iOS 16.7.1 | before Safari/iOS/macOS 17.1.2 / 14.1.2 | Safari 17.1.2 (2023-11-30) | Bugzilla 265041 | Background reference for the OOB-read class | **unknown** — no probe, no 14.40 build link |
| CVE-2024-23213 | Memory handling → arbitrary code execution (WebKit) | before Safari 17.3 | Safari 17.3 (2024-01-23) | Bugzilla 266619 | Background reference | **unknown** |

## B. FreeBSD kernel CVEs carrying 14.10/14.40 kernel hypotheses

| CVE | Official category | Affected versions | Advisory | Repo's conclusion | 14.40 relevance |
|---|---|---|---|---|---|
| CVE-2024-43102 | UAF / refcount (umtx `UMTX_SHM_DESTROY`), kernel panic or UAF | 14.1 before p4, 14.0 before p10, 13.3 before p6 | FreeBSD-SA-24:14.umtx | "Confirmed dead" on 14.10 via probe results | **unknown** — no 14.40 kernel probe |
| CVE-2026-45251 | UAF via fd syscalls (poll/select close race), privilege escalation | 15.0 before p9, 14.4 before p5, 14.3 before p14 | FreeBSD-SA-26:19.file | "Vulnerability confirmed (500c), unexploitable with available primitives" | **unknown** — that assessment is 14.10-scoped |
| CVE-2026-49412 | UAF in `IPV6_MSFILTER` handler (lock drop) | 15.0 before p10, 14.4 before p6, 14.3 before p15 | FreeBSD-SA-26:29.ip6_multicast | "DEAD, unreachable by ordering" | **unknown** |
| CVE-2026-58093 | UAF via `TIOCSCTTY` race | 15.1 before p3, 15.0 before p13, 14.4 before p9 | FreeBSD-SA-26:62.tty | "DEAD — no tty access from game process" | **unknown** |
| CVE-2019-5607 | File-descriptor refcount leak → free; root/jail escape | 12.0 before p8, 11.3 before p1, 11.2 before p12 | FreeBSD-SA-19:17.fd | Historical background | **unknown** — 2019 bug, unlikely present in a 14.x-derived kernel, but not verified here |

## C. IDs referenced but not verified in this audit

The remaining ~149 IDs in the tree are not cited in any live argument. They fall
into three groups:

1. **Pre-2025 WebKit/FreeBSD background** (e.g. CVE-2023-42917, CVE-2024-23222,
   CVE-2020-9802) — historical context for technique classes.
2. **Catalogue rows** in `findings/WEBKIT_CVE_REMAINING_2026.md` and
   `findings/WEBKIT_CVE_SWEEP_ADDENDUM_2026.md` that are explicitly marked
   ❌ SKIP (CSP, cookie, IPC, WebGPU, Wasm-only). No claim depends on them.
3. **CVE-2026-112xxx and CVE-2026-113xxx series** from WSA-2026-0007-era
   advisories, present as bulk inventory.

Verifying all of them would not change any conclusion here: none is mapped to a
14.40 artifact, because no such artifact exists. They are marked **unverified**
rather than assumed valid, and no argument in this audit rests on them.

---

## D. What the verification changed

1. **All 14 claim-bearing IDs are real.** No fabricated CVE numbers were found
   in the live argument set — earlier suspicion that `CVE-2026-28905` was
   synthetic is wrong; it is an Apple-assigned record with a matching WebKit
   commit and Bugzilla entry.
2. **Two code-level claims were checked against the actual diffs and hold:**
   - `97df94ead0` really is `UnlinkedMetadataTable::finalize()` overflow
     handling, with `CheckedUint32`, a `bool` return, OOM propagation, and the
     `let n = 44739242; 'a();'.repeat(n)` regression test.
   - `040ef6e21ffa` really is the reentrant `getContext()` UAF, and its
     *patched* expected output is `inner === outer` — which is exactly what the
     14.40 console reported. The "no UAF" reading of `same=SAME` is corroborated
     by upstream, not merely assumed.
3. **One description is inflated:** CVE-2026-28905 is an information-leak
   *hypothesis* in this repo, but the advisory describes memory corruption
   ("unexpected process crash") and the upstream analysis frames it as
   value confusion from an unwritten slot. A leak is possible; it is not the
   documented impact.
4. **One practical gate is routinely omitted:** CVE-2026-64784's own regression
   test is skipped on memory-limited builds. "Browser-testable, slow" is true
   but incomplete for a console WebContent process.
5. **No CVE has an established 14.40 mapping.** Every relevance entry is
   `unknown` or `unsupported`; nothing is `established`. That is the central
   finding of this audit.
