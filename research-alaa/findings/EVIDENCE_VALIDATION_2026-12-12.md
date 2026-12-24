# PS5 14.40 — CVE evidence validation, phase 2 (2026-12-12)

This pass re-derived the repository's CVE corpus from primary sources instead of trusting the
descriptions already in the tree. Every identifier was looked up in the official CVE.org record;
every PS5 claim was traced to the artifact that supports it, or marked as unsupported.

**What this pass did not do:** no console test, no probe run, no exploit payload, no change to any
probe, exploit module, offset table or calibration file. The only files written are the two
deliverables below (confirmed by an mtime sweep of the working tree).

Deliverables:

| File | Contents |
|---|---|
| `findings/CVE_DATABASE_2026-12-12.md` | 169 records; upstream table + 14.40 applicability table per stack |
| `findings/cve_database_2026-12-12.csv` | the same 169 records, flat, untruncated |
| `findings/EVIDENCE_VALIDATION_2026-12-12.md` | this report |

---

## 1. The counting discrepancy, reconciled

### 1.1 What the two numbers were

Phase 1 (this same day) stated in two places that the tree references **163 unique CVE IDs** and that
**~149** of them are unverified (163 − 14 claim-bearing). This pass re-ran the count with a recorded
method and could not reproduce 163.

| Method | Unique IDs |
|---|---|
| all text files, excluding `logs/`, `*.log`, `*.pyc`, `.git` | **169** |
| Markdown only (`*.md`) | 164 |
| `git ls-files` (tracked text) | 169 |
| excluding the three Phase 1 companion documents | 169 |

The Phase 1 documents introduced **no** new identifiers, so the +6 drift is not explained by them.
No recorded scan method yields 163 today. **The 163 figure is withdrawn; the correct count is 169.**
The most likely cause is a hand-maintained list that missed six IDs while the corpus was being
assembled, which is exactly the failure mode this pass exists to remove.

### 1.2 "Claim-bearing" was also undercounted

Phase 1 hand-picked 14 CVEs as "carrying an argument". Recounted mechanically, the defensible set is
**30**: 16 CVEs that have a probe named after them, plus 14 that have a dedicated `findings/CVE-*.md`
document (the two sets are disjoint).

```
probe-named (16):   2018-4233 2018-4416 2019-8623 2020-9802 2021-1789 2023-28204 2023-41993
                    2023-4863 2024-23222 2024-44308 2025-24213 2025-31277 2025-43265
                    2025-43529 2026-43720 2026-64718
dedicated-doc (14): 2019-5607 2026-45251 2026-45256 2026-45258 2026-49412 2026-49418
                    2026-49419 2026-49422 2026-49424 2026-49427 2026-58083 2026-58090
                    2026-58093 2026-7270
```

The remaining 139 are catalogue rows, background technique references, or bulk advisory inventory.
They stay in the database (every ID is recorded) but carry no conclusion.

---

## 2. Verification: all 169, not a sample

### 2.1 Method

Each identifier was fetched from the CVE.org CNA API on 2026-12-12:

```
https://cveawg.mitre.org/api/cve/<CVE-ID>
```

and the following fields were extracted verbatim: record state, assigning CNA, `datePublished`,
`dateUpdated`, CNA description, `problemTypes` (CWE or impact statement), `affected`
(vendor/product/version ranges), and `references`. No identifier was taken from a secondary blog,
and no description was paraphrased into the database.

### 2.2 Result

| Check | Result |
|---|---|
| HTTP 200 + parseable record | **169 / 169** |
| State = `PUBLISHED` | **169 / 169** |
| State = `REJECTED` / `RESERVED` | 0 |
| Fabricated or malformed identifiers | **0** |
| Duplicate identifiers | 0 |

Every CVE number in this repository is real and published. That is the one strong positive result of
the pass, and it is narrower than it sounds: a published record proves the *vulnerability exists
upstream*, never that it exists on the console.

### 2.3 Verification depth is not uniform

| Depth | Meaning | Records |
|---|---|---|
| `L1` | CNA verified **and** the upstream patch/commit was read by this project | 3 (`CVE-2026-28905`, `CVE-2026-64784`, `CVE-2026-43720`) |
| `L2` | CNA verified **and** the CNA/advisory carries machine-readable affected ranges | 52 (all FreeBSD) |
| `L3` | CNA verified (state, dates, description, references); patch not read | 114 |

`L1` is what supports a mechanistic claim (e.g. "unwritten butterfly slots are passed to
`putDirectIndex`"). `L3` supports only "this advisory exists and says the following". The database
records which is which per row so a later reader cannot accidentally upgrade an `L3` row into a
mechanism claim.

---

## 3. Apple and FreeBSD separated

### 3.1 Composition

| Group | Records | Assigners |
|---|---|---|
| Apple — WebKit / JavaScriptCore / WebCore / Safari | **106** | apple |
| FreeBSD kernel | **53** | freebsd (52), mitre (1: CVE-2016-1887) |
| Not part of the PS5 stack | **10** | intel (2), AMD (1), Linux/Chrome/Red Hat/CERT-CC/Canonical (6), mitre (1: CVE-2007-2242 IPv6) |

Assigner ≠ component, and the database keys on component. `CVE-2016-1887` is MITRE-assigned but is
FreeBSD `sockargs()`; `CVE-2023-4863` is Chrome-assigned but is a libwebp decoder overflow.

### 3.2 The two families have structurally different evidence

| Property | Apple (106) | FreeBSD (53) |
|---|---|---|
| CWE assigned by CNA | **0** | 45 |
| Machine-readable version ranges | 100 | 52 |
| Impact statement in CNA text | all | rarely |
| Vendor advisory with fix branches | Apple support pages | `FreeBSD-SA-*` |
| Upstream patch cited by repo | 20 commits | source tree in `refs/` |

**This corrects a Phase 1 implication.** The earlier table listed "CWE-119/120/416" for Apple CVEs.
Apple does not publish CWE in its CNA records — 0 of 106 carry one. Those CWE numbers were
analyst-derived from the commit diffs, and the database now records the CNA category (use-after-free,
OOB read, memory handling, …) separately from the CWE column, which stays empty for Apple.

---

## 4. Dates and version fields

### 4.1 What is recorded

Every row carries the CNA `datePublished` and `dateUpdated`. Publication spans **2007-04-25** to
**2026-10-26**; the corpus is heavily weighted to 2026 (99 records), then 2023 (20) and 2025 (14).

`dateUpdated` is **not** a reliable "last substantive change" field: 12 of the 15 pre-2020 records
share an update date of 2024-08-0x, which is bulk record migration, not 12 separate revisions. The
database stores the field as published but the report does not read meaning into it.

### 4.2 Version ranges

- 100 of 106 Apple records state "This issue is fixed in … Safari X" in prose; 6 use the older
  format (`CVE-2017-7005`, `CVE-2018-4233`, `CVE-2018-4416`, `CVE-2022-32838`, `CVE-2023-41993`,
  `CVE-2023-42922`).
- 6 records carry **no machine-readable** version range in the `affected` block (`CVE-2007-2242`,
  `CVE-2009-3547`, `CVE-2016-1887`, `CVE-2017-7005`, `CVE-2018-4233`, `CVE-2018-4416`). Five fall
  back to "see CNA record" (`CVE-2018-4416` carries a prose version string instead), and **no version
  range was invented for them.**
- `CVE-2026-98432` (Linux) encodes affected versions as commit hashes, so its fix line is
  "upstream commits (see CNA record)" rather than eight hashes in a table cell.

### 4.3 Two CNA data-quality anomalies found

**(a) Prose fix version differs from the machine-readable bound** (5 records):

| CVE | "fixed in …" prose | machine `lessThan` | direction |
|---|---|---|---|
| CVE-2022-32893 | 15.6.1 | 15.6 | machine range too broad |
| CVE-2023-32439 | 16.5.1 | 16.5 | machine range too broad |
| CVE-2023-42916 | 17.1.2 | 17.1 | machine range too broad |
| CVE-2023-42917 | 17.1.2 | 17.1 | machine range too broad |
| CVE-2026-64718 | 26.6 | 27 | machine range too broad by a major-minor |

The database prints the prose fix version and keeps the machine bound visible in the CSV via the
affected column, so neither is silently preferred. Anyone automating "is firmware X affected" from
these records will get a different answer than the prose for these five.

**(b) Late publication relative to the fix version** (5 records, >45 days):

| CVE | fixed in | published | earliest publication for that fix version | gap |
|---|---|---|---|---|
| CVE-2023-43010 | Safari 17.2 | 2026-03-12 | 2023-12-12 | **821 d** |
| CVE-2023-42950 | Safari 17.2 | 2024-03-28 | 2023-12-12 | 107 d |
| CVE-2023-42956 | Safari 17.2 | 2024-03-28 | 2023-12-12 | 107 d |
| CVE-2026-43670 | Safari 26.5 | 2026-08-25 | 2026-05-11 | 106 d |
| CVE-2024-23271 | Safari 17.3 | 2024-04-24 | 2024-01-23 | 92 d |

This matters for the repo's own selection rule: `NEW_CVE_CANDIDATES_2026_11.md` treats "fixed after
the Safari 26.3 cutoff" as "unpatched on PS5". A record published in August for a May fix shows why
publication date and fix date are not interchangeable — and the rule itself remains unsupported.

---

## 5. Evidence behind each classification

Each row names the class of evidence that produced its 14.40 verdict:

| Evidence class | Records | What it can support | What it cannot |
|---|---|---|---|
| CNA record only | 59 | the upstream vulnerability exists | anything about the console |
| console behaviour (beacon-backed) | 55 | "this shape did not reproduce on this run" | absence of the bug; patch level |
| repo probe artifact, result not re-verified | 38 | that a probe file exists | any runtime claim |
| console fingerprint | 11 | a feature is absent/unsupported | a memory-safety conclusion |
| inference (fork age / microarchitecture) | 2 | an expectation | an observation |
| CNA + repo static note (CPU lineage / kernel lineage) | 4 | component identity and platform mismatch | PS5 applicability |

Two points about this table:

1. **No row's verdict rests on the User-Agent string.** The UA (`AppleWebKit/605.1.15`, `Version/17.0`)
   is recorded as a fingerprint only. Phase 1's correction stands: UA is a frozen fork string, not a
   security state.
2. The 38 "probe artifact" rows are the honest middle: a probe exists, but this pass did not re-read
   its beacon log, so no outcome is asserted. Previously some of these were described as
   "browser-testable" or "TESTED DEAD" in prose without a result column.

---

## 6. Upstream existence versus applicability to 14.40

This is the separation the brief asked for, and the cross-tab makes the gap visible:

| 14.40 applicability | L1 | L2 | L3 | Total |
|---|---|---|---|---|
| unknown — no 14.40 artifact at all | 1 | 0 | 35 | 36 |
| unknown — probe authored, result not re-verified | 0 | 0 | 38 | 38 |
| unknown — needs a UI/network-process/IPC precondition | 0 | 0 | 7 | 7 |
| unknown — decode / GPU dependency unestablished | 0 | 0 | 2 | 2 |
| unknown — probed on 14.40, negative but inconclusive | 2 | 0 | 0 | 2 |
| unknown — 14.10 verdict exists, not portable | 0 | 52 | 1 | 53 |
| unknown — policy/privacy, not a memory primitive | 0 | 0 | 14 | 14 |
| not reachable — measured-absent feature | 0 | 0 | 13 | 13 |
| not applicable — not in the PS5 stack | 0 | 0 | 4 | 4 |
| **Total** | **3** | **52** | **114** | **169** |

Reading the table:

- **0 records are established for 14.40.** Nothing in this database asserts that a given CVE is
  present, exploitable, or patched on 14.40.
- **152 records are unknown**, split by *why*: 36 have no artifact at all, 38 have a probe whose
  result was not re-verified, 7 need a process/IPC precondition nobody has examined, 2 depend on a
  decoder/GPU revision that was never established, 2 were actually probed on 14.40 (and the negative
  is inconclusive because the JIT state is unmeasured), 53 have only a **14.10** verdict, and 14 are
  policy/privacy issues never assessed for chain relevance.
- **13 are not reachable on the tested browser**, each on a specific measured feature: `WebAssembly`
  undefined (10 records), `<datalist>` unsupported (1), WebGPU never demonstrated (2 — these two are
  labelled inference, not observation).
- **4 are not applicable**: two Intel speculative-execution CVEs, one AMD Zen 2 errata, one Linux
  kernel bug. The console's kernel is FreeBSD-derived and its CPU is AMD; neither is a software fix.

The 53 FreeBSD-family rows deserve their own warning. The repository's triage document establishes that the
PS5 kernel is an **11.0.0-era fork**, so most 2024–2026 FreeBSD bugs concern code that never existed
in it. That reasoning was measured on **14.10** with a 13.60 dump and a FreeBSD 11.0.0 reference tree.
It is recorded in the database as `L2` + "14.10 verdict", never as a 14.40 conclusion, because no
14.40 kernel image or calibration exists.

---

## 7. Unknowns register

Recorded because they are not filled:

**Upstream side**

1. Six records have no machine-readable affected versions (§4.2). The ranges are absent as structured
   data in the CNA record — not lost in extraction — and one of the six carries only a prose sentence.
2. Apple publishes no CWE for any of its 106 records; the component names in the database are
   repo-derived from commit diffs and are marked `_(repo/commit)_`. They are not CNA statements.
3. Six older Apple records use prose-only fix statements. Where a machine bound exists the database
   prints it; where none exists the cell says "see CNA record" rather than a guessed version.
4. The 2026 corpus is a snapshot: CVE records are mutable, and `dateUpdated` does not reveal what
   changed.

**PS5 side**

5. **No 14.40 WebKit binary, dump, symbol table or build hash.** This single gap is why most of the
   152 `unknown` rows are unknown; it cannot be closed by more probing.
6. **No 14.40 kernel image or calibration.** All kernel statements are 14.10-scoped (53 rows,
   including the MITRE-assigned FreeBSD `sockargs()` bug CVE-2016-1887).
7. **JIT/FTL state on 14.40 is unmeasured**, so the two array-shape negatives (`CVE-2026-28905` via
   p833/p834) cannot exclude the bug even on the path they test.
8. **Most of the browser feature surface is unmeasured** (WebGL, `createImageBitmap`, IndexedDB,
   service workers, WebRTC, AudioWorklet…). Any reachability statement about those APIs is inference.
9. **38 probe files have no re-verified result** in this pass; their logs exist but were not re-read.
10. **No crash corpus for 14.40.** A crash would be a liveness datum, not a primitive.

Nothing above was resolved by assumption. Where a field could not be sourced, it says so.

---

## 8. Corrections this pass makes to the repository

| # | Previous statement | Status now |
|---|---|---|
| 1 | "163 unique CVE IDs" (Phase 1, two files) | **wrong**; recount = 169, method recorded in §1.1 |
| 2 | "~149 unverified / 14 claim-bearing" | **understated**; 30 claim-bearing by mechanical rule |
| 3 | Apple CVEs carry CWE-119/120/416 (Phase 1 table) | **analyst-derived**; Apple's CNA records carry 0 CWE |
| 4 | FreeBSD affected ranges in the Phase 1 table | **confirmed**; all 5 re-checked against the CNA and match exactly |
| 5 | `CVE-2026-28905` = "info leak" | still a **hypothesis**; CNA says memory handling / unexpected process crash |
| 6 | `NEW_CVE_CANDIDATES_2026_11.md` "unpatched on PS5: YES (fixed after cutoff)" | **unsupported**; rests on an unevidenced Safari-26.3 cherry-pick assumption |
| 7 | Probe existence treated as testability | **downgraded**; 38 rows now say "probe authored, result not re-verified" |

No new vulnerability was discovered in this pass, and no existing finding was upgraded. The pass only
made the existing record countable, sourceable and honest about its blanks.

---

## 9. What would change the answers

In order of leverage:

1. **A decrypted 14.40 WebKit module + build hash.** Converts `unknown` into present/absent for the
   36 no-artifact rows plus most of the probe-artifact rows; nothing else does.
2. **A JIT/FTL measurement on 14.40** (p835 `B-RATIO`, or p833 `A-JITRATIO`). Makes the
   `CVE-2026-28905` negatives informative instead of inconclusive.
3. **A 14.40 kernel image** (or a 14.40 syscall table). Makes the 53 FreeBSD-family rows decidable and
   retires the 14.10 portability caveat.
4. **A feature inventory** beyond `typeof` (WebGL, IDB, workers, `ImageDecoder`). Narrows the
   reachability column for the 14 policy rows and the 38 probe-artifact rows.

Until (1) exists, the correct answer to "is 14.40 affected by CVE-X" is `unknown`, and this database
says so 152 times rather than guessing.

---

## 10. Reproduction

```bash
# 1. inventory (the exact command used)
grep -rhoE 'CVE-[0-9]{4}-[0-9]{4,}' --exclude=host.out --exclude='*.log' \
     --exclude-dir=.git . | sort -u | wc -l        # -> 169

# 2. one record, official source
curl -s https://cveawg.mitre.org/api/cve/CVE-2026-64784 | head -c 400

# 3. the database
column -s, -t < findings/cve_database_2026-12-12.csv | less -S
```

Field semantics, evidence grades and the applicability vocabulary are defined at the top of
`findings/CVE_DATABASE_2026-12-12.md`. Phase 1's 14-row table
(`findings/CVE_REFERENCE_TABLE_2026-12-12.md`) is retained unchanged so the two passes can be
compared; where they differ, §8 lists the correction.

---

*Prepared 2026-12-12. Sources: CVE.org CNA records (169 lookups), the repository's committed probe
logs and findings, and the upstream commits already read in Phase 1. No console was contacted, no
probe was run, and no exploit, offset or calibration file was touched.*
