<div align="center">

# PS5 14.40 — WebKit Security Research

**Independent browser security research · Retail PlayStation 5**

![Platform](https://img.shields.io/badge/Platform-PlayStation%205-003791?style=for-the-badge&logo=playstation&logoColor=white)
![Firmware](https://img.shields.io/badge/Firmware-14.40-24292f?style=for-the-badge)
![WebKit](https://img.shields.io/badge/WebKit-605.1.15-2563eb?style=for-the-badge&logo=safari&logoColor=white)

![Status](https://img.shields.io/badge/Status-Research%20Only-eab308?style=flat-square)
![Probes](https://img.shields.io/badge/Probes%20run-27-2ea043?style=flat-square)
![Closed](https://img.shields.io/badge/Closed%20threads-20-6e7781?style=flat-square)
![Primitive](https://img.shields.io/badge/Read%20primitive-Not%20Achieved-da3633?style=flat-square)

[Overview](#-overview) · [Findings](#-findings) · [Current work](#-current-work) · [Repository](#-repository-layout) · [Disclosure](#-responsible-disclosure)

</div>

---

## 🚦 STATUS

**2026-12-09 — no console primitive. One engine bug found, and closed as ASAN-only.**

| | |
|:---|:---|
| Console primitive | ❌ none |
| Bugs found | **1** — JSC GC-shrink UAF; the 14.40 fork contains the same code |
| Bugs that survive a console test | **0** |
| Local harness | ✅ WebCore ASAN shell + one-process page loader, ~20 pages/s |
| Page fuzzing | 113,700 pages · 7 ASAN signals · all one bug · all closed |

### 🐛 Bugs found

| # | Bug | Location | In 14.40 fork | Console value |
|:--|:---|:---|:---|:---|
| 1 | `JSArrayBufferView::finishCreation` reads `butterfly()->indexingHeader()->arrayBuffer()` out of a MarkedBlock already freed by `BlockDirectory::shrink()`, in the same synchronous stack | `JSArrayBufferView.cpp:189`, `JSArrayBufferView.h:250`, `BlockDirectory.cpp:303` | ✅ same code | ⚪ **none** — free and read are the same thread and stack, so there is no window to reclaim the block; glibc keeps the 16 KB chunk mapped; only ASAN observes it |

Reproducer: [`fuzz-wk/gen_shrink_variants6.py`](14.40-research/fuzz-wk/gen_shrink_variants6.py)
(`pad1` / `pad8`), deterministic 10/10 on the local 627 ASAN shell.
Analysis: [`12-JSC-GC-SHRINK-UAF.md`](14.40-research/docs/12-JSC-GC-SHRINK-UAF.md).

---

## 📌 Research status

| Target | Details |
|:---|:---|
| Platform | Retail PlayStation 5 |
| System software | `14.40.00` (auto-update, observed 2026-12-03) |
| Browser | `AppleWebKit/605.1.15` |
| Sony WebKit fork | `616.1.27.211.1` (Safari 17.0 branch) |
| Build configuration | JIT / Wasm / WebGL / WebGPU / WebAudio / OffscreenCanvas / Workers / XSLT / IsoHeap compiled out |

| Research milestone | Status |
|:---|:---|
| Regression pass (14.23 primitives on 14.40) | ✅ **Done — 43720 and 673f4df both closed** |
| Reachable-surface census | ✅ **Done** (fingerprint + API census) |
| Local JSC oracle fuzzing | ✅ **Done — 10 surfaces, 0 findings** |
| Local WebCore / MiniBrowser build | ✅ **Done — ASAN shell, 627.1.10, headless** |
| Local WebCore page fuzzing | ✅ **113,700 pages — 1 real bug, closed as ASAN-only** |
| JS-visible pointer / heap address | ❌ **Not achieved** |
| Arbitrary memory read/write | ❌ **Not achieved** |
| Userland code execution | ❌ **Not achieved** |
| Kernel primitive | ❌ **Not demonstrated** |

> [!IMPORTANT]
> **Research only.** Nothing in this repository executes code on the console. 14.23's canvas
> write primitive and FontProxy crash were both closed by the 14.40 branch; this firmware has
> supplied no replacement yet.

---

## 🔎 Overview

14.40 is not an increment on the 14.23 findings — it is a fresh branch, and the 14.23 work
(`CVE-2026-43720`, the `FontProxy` `measureText()` UAF) was treated as unverified until the
console said otherwise. It said otherwise: both are closed.

With JIT, Wasm, WebGL and IsoHeap compiled out, the reachable surface is the interpreter and
the DOM, and the useful question is not "which public bug exists" but "which bug is still
reachable on this exact build". Two classes of result are kept:

- ✅ **Console-confirmed** — observed on retail 14.40 and recorded in the beacon logs.
- 🟡 **Source-confirmed / theory** — read from Sony's published WebKit source, or untested.
  Labelled, and never promoted to confirmed by repetition.

Negative results are kept and are the bulk of the value: 20 threads were measured and closed,
and the shape of the remaining blocker is defined by what those measurements returned.

---

## 🐛 Findings

| ID | Finding | Status on 14.40 |
|---|---|---|
| CVE-2026-43720 | Canvas `getContext()` reentry → same-type 2D reclaim → numeric write | 🔒 **Closed** — guard returns null for `bitmaprenderer` after `2d`, no alias |
| `673f4df` (research reference) | Canvas `FontProxy` `measureText()` reentry UAF | 🔒 **Closed** — reentry fires, state stack stays coherent |
| CVE-2026-112697 | `CSSStyleSheet` fan-out UAF | 🟡 Source-confirmed; no reentrant trigger found |
| CVE-2026-313577 | `CSSFontFace::iterateClients` missing runtime guard | 🟡 Source-confirmed; not driven |
| CVE-2026-112640 | `FontCascadeFonts` dangling reference | ⚪ Unreachable — worker + OffscreenCanvas path absent |
| — | XSLT import-chain UAF (627 fix, `Document.cpp`) | ⚪ Unreachable — `XSLTProcessor` undefined, libxslt not in the image |
| — | Pixel buffer conversion OOB read (627 `PixelBufferConversion`) | ⚪ Closed from JS — every out-of-bounds `getImageData` reads zeroed |
| — | Autoscroll `LocalFrame&` lifetime (627 `AutoscrollController`) | ⚪ Inert — console cursor never emits a move with the button held |
| — | JSC `finishCreation` GC-shrink UAF (local 627 shell, code shared with 14.40) | ⚪ **ASAN-only** — freed block reclaimed by the same stack that reads it; no primitive |
| — | JSC string / typed-array length mismatch | ❌ **Not found** — 27 probes, 3 fuzz campaigns, 0 divergences |
| — | Kernel primitive on 14.x | ⚪ **None public**; no 14.x offset table |

Details, evidence and reproduction: [`14.40-research/docs/`](14.40-research/docs/).

### Why the 14.23 chain does not carry

43720's primitive was a *write*: a stale `CanvasRenderingContext2D` wrapper reading and writing
a live context's numeric state. It never produced a read, because every pointer-valued field
came back as a double and the build flushes pointer denormals to zero (DAZ). 14.40 closed the
reentry itself, and nothing in the new branch has reopened a non-float channel. The gate is
still the same one: a legal access that returns bytes derived from a pointer.

---

## 🧬 Userland research status

Read this as a chain, not a scoreboard.

| Stage | Status | Evidence |
|---|---|---|
| 14.23 canvas reentry still works | ❌ **Closed** | probe 01/02/08, guard returns null |
| `FontProxy` reentry still crashes | ❌ **Closed** | probe 15, 40 saves/restores inside `measureText`, coherent |
| Reachable API surface mapped | ✅ **Confirmed** | probe 00/05 census |
| Out-of-bounds `getImageData` leaks heap | ❌ **Closed** | probe 16, all outside pixels zero |
| Decoder leaves frame undefined | ❌ **Closed** | probes 19/20, 90-file corpus, identical hashes |
| SVG filter reads past source | ❌ **Closed** | probe 21, 17 variants, 0 flagged |
| Intl / URL / Segmenter divergence | ❌ **Closed** | probe 25, 1080 cases |
| Array hole → uninitialised slot | ❌ **Closed** | probe 26, 117 cases |
| DataView / ArrayBuffer bounds | ❌ **Closed** | probe 27, 797 cases |
| JS-visible pointer / heap address | ❌ **Missing** | every console route measured empty |
| Arbitrary read/write | 🚧 **Blocked** | nothing to aim with |
| Control-flow hijack / code exec | ❌ **Not achieved** | no leak, no target, no chain |

### ❌ Negative results

Each row was measured on 14.40 and closed for a stated reason. Full table with logs:
[`09-CLOSED-THREADS.md`](14.40-research/docs/09-CLOSED-THREADS.md).

| # | Thread | Probes | Result |
|---|---|---|---|
| 1 | canvas `getContext` reentry (43720) | 01, 02, 08 | closed — no alias, no crash |
| 2 | `FontProxy` `measureText` reentry | 03, 15 | closed — state stack coherent |
| 3 | JSC string / typed-array surface | 04, 06, 11 | closed — `typedarray.from` gap is DoS only |
| 4 | CSS surface sweep | 07 | closed — no divergence |
| 5 | canvas text + filter | 17 | closed — clean after deep save stack |
| 6 | ImageBitmap lifetime | 09 | closed — path not usable |
| 7 | Workers | 10 | closed — no `Worker` constructor |
| 8 | module then-tamper | 12 | closed — no stale namespace |
| 9 | Proxy poly-proto | 13 | crash only — constant-address deref, DoS |
| 10 | private-name string base | 14 | crash only — SEGV `0x5`, DoS |
| 11 | canvas pixel init | 16 | closed — out-of-bounds reads zeroed |
| 12 | image decoders | 19, 20 | closed — 90-file corpus, identical hashes |
| 13 | XSLT import UAF | 18 | closed — XSLT not compiled in |
| 14 | SVG filter from transparent source | 21 | closed — 0 flagged |
| 15 | pointer / drag lifetime | 22 | closed — no press-hold drag on console |
| 16 | YARR index/length/text | 23 | closed — 880 cases × 11 runs, 0 fails |
| 17 | text codecs, base64, URI, `fromCharCode` | 24 | closed — 586 cases, 0 fails |
| 18 | Intl `formatToParts` / Segmenter / URL / Collator | 25 | closed — 1080 cases, 0 fails |
| 19 | array holes / uninitialised slots | 26 | closed — 117 cases, 0 fails |
| 20 | DataView / ArrayBuffer bounds | 27 | closed — 797 cases, 0 fails |

### 🚧 Remaining blocker

One primitive, from the source tree already on disk:

- a DOM, CSSOM, canvas, font, streams or interpreter bug that returns a **number derived from
  a pointer** and is not reset by the reclaiming constructor; or
- a UAF that reaches a **pointer-typed field** (vtable, `m_canvas`, buffer pointer) instead of
  numeric state; or
- a bug that gives control flow **without** needing an address (rarer on this build).

Everything upstream of the leak is already proven or already closed. The leak is the gate.

---

## 🔬 Current work

**Local WebCore target, so DOM bugs stop being console-only.** JSC is already fuzzed to the
point of diminishing returns on this build; the interpreter surface is clean and the remaining
candidates are DOM-side. A WebCore build with a controllable shell is required to iterate
without a console reboot per test.

```
source      upstream WebKit 627.1.10 (Sony fork 616.1.27 is local, diffed against it)
storage     WSL distro VHDX moved to D: — plain ext4, no 9p, no loop device
build       ~/wk-asan   Release + ASAN + -g1
config      no JIT/DFG/FTL, no Wasm, no WebGL/WebGPU, no media/pdfjs, no spellcheck,
            no sandbox, MiniBrowser ON, -j6
size        ~20 GB tree, 1.5–2.5 h on 12 cores
status      configure in progress — http://127.0.0.1 UI not used; MiniBrowser is the target
```

Once `MiniBrowser` exists it runs headless and pages are driven through it with
consistency oracles (length vs backing store, hash stability, byte-exact fills), the same
method that closed probes 26 and 27 on the console.

### Local JSC oracle campaign (2026-12-08)

`fuzz-wk/fuzz_oracle3.sh` — 6 workers, 900 s, `max_len` 256, per-input timeout 5 s, ASAN,
against the local 616 fork. Ten parametric oracle surfaces (string/typed array, RegExp, JSON,
BigInt, YARR, DataView bounds, array holes, Proxy invariants, Intl `formatToParts`, string
length/index) plus a raw-JS mode where half the inputs are actual script text.

| Metric | Result |
|:---|---:|
| Executions | ~216,000 (6 × ~36,000) |
| Coverage | 79,564 / 154,617 features peak |
| Corpus | ~4,500 seeds per worker |
| Oracle failures | 0 |
| ASAN reports | 0 |
| Artifacts | 0 |

Raw-JS mode lifted coverage from ~59k to ~79k. No divergence in the surfaces the console
actually runs (no JIT, no Wasm).

### Differential: fork 616.1.27 vs upstream 627.1.10

| Battery | Cases | Divergences |
|:---|---:|---:|
| `diff_battery.js` (script-visible outputs) | 602 | 1 |
| `diff_corpus.js` (generated cases) | 6,975 | 15 (same one) |
| `bigint_stress.js` | 3,648 | 0 |

The single divergence is `replace(/a{0,3}?/g)` on astral subjects: 616 steps over surrogate
pairs, 627 steps per code unit. Both outputs are valid strings with consistent lengths; this
is spec-wording, not memory safety. Conclusion: outside the JIT, 616 and 627 behave
near-identically, so a fixed memory bug in 627 will not announce itself through output.

---

## 📂 Repository layout

```
14.40-research/          console harness, probes, docs, evidence
  probes/
    00-fingerprint.html      UA, feature census, build flags
    05-api-census.html       reachable-surface map
    25-intl-url.html         Intl/URL/Segmenter oracle (1080 cases)
    26-array-holes.html      array hole / uninitialised slot oracle
    27-dataview-bounds.html  DataView / ArrayBuffer bounds oracle (797 cases)
    archive/                 20 closed probes
  tools/
    ps5_guide_host.py    DNS + HTTPS + beacon server
    report.py            beacon JSONL -> markdown summary
    make_image_corpus.py truncated / byte-flipped image corpus
  docs/                  findings, source audit, harness guide, closed threads
  results/               beacon logs and generated reports (gitignored)

fuzz/                    libpng / libwebp libFuzzer + ASAN pipeline (Windows)
fuzz-wk/                 JSC oracle fuzzer, differential batteries, WebKit build scripts
```

The Sony fork source (several GB) is not redistributed here. `/mnt/d/webkit` points at an
upstream 627 checkout; the fork is referenced by version only.

---

## ⚙️ Quick start — Console harness

Requirements: Python 3.9+, `cryptography`, admin/root for ports 53 and 443, console and PC on
the same LAN.

```powershell
cd 14.40-research
pip install cryptography
.\RUN-ALL.bat
```

The server prints its LAN IP. On the console:

1. Settings > Network > Set Up Internet Connection > Advanced Settings
2. DNS Settings > **Manual** > Primary = the printed IP, Secondary `0.0.0.0`
3. Settings > User's Guide

The guide opens the local probe index. Every event is posted to `/api/beacon` and appended to
`results/beacons-<stamp>.jsonl` as it happens, so a renderer crash cannot take the evidence
with it.

Full setup: [`14.40-research/docs/04-HARNESS.md`](14.40-research/docs/04-HARNESS.md).

## 🧪 Quick start — Local WebKit build

```bash
# source on disk, build tree inside the WSL ext4 (which lives on D:)
bash fuzz-wk/build_wk_d.sh
```

Produces `~/wk-asan/bin/MiniBrowser` — Release + ASAN, no JIT/Wasm/WebGL/media, the closest
local approximation of the console's build flags. Gates that had to be turned off explicitly
on this tree: `ENABLE_SPELLCHECK`, `USE_JPEGXL`, `USE_AVIF`, `ENABLE_WEBXR`.

## 🎯 Quick start — JSC oracle fuzzer

```bash
bash fuzz-wk/build_fuzzer.sh     # links against the local 616 JSC
bash fuzz-wk/fuzz_oracle3.sh     # 6 workers, 900 s, 10 oracle surfaces
bash fuzz-wk/fuzz_report.sh      # coverage / oracle / artifact summary
```

`fork_jsc_fuzz.cpp` reports a wrong value as `ORACLE` and aborts on purpose, so libFuzzer
keeps the input. Half the inputs (high bit set) are treated as raw JS source for
coverage-guided mutation; the rest are parametric oracle cases.

## 🔬 Fuzzing results

| Target | Executions | Observed result |
|:---|---:|:---|
| libpng | 3,200,000 | ✅ no findings in recorded runs |
| libwebp | 360,000 | ✅ no findings in recorded runs |
| JSC oracle (10 surfaces) | ~216,000 | ✅ 0 oracle, 0 ASAN, 0 artifacts |
| YARR sweep | 880 × 11 | ✅ identical to fork |

Scripts and corpora are included; binaries, build trees and logs are not committed.

---

## 📋 Methodology and limitations

- ✅ **Confirmed** means observed on 14.40 and present in `results/`.
- 📚 **Inherited** means observed by earlier public research; cited, not re-claimed.
- 🟡 **Theory** means untested. The label stays attached.
- A probe that cannot measure is called **inert**, never **clean**. Two probes here were
  rewritten after measuring nothing (`15` null test, `18` early latch).
- Local results do not promote to console results. The fork and 627 are both approximations of
  the shipping build; only the console decides.
- The harness serves diagnostic pages, not exploit stages. It does not touch game memory,
  firmware, or the kernel.
- No pointer leak was found. That is the blocker, not a missing bug.

## 🛡️ Responsible disclosure

> [!WARNING]
> Findings are prepared for coordinated disclosure to the vendor. Report issues privately and
> allow time for remediation before publishing technical details. Nothing in this repository
> is a ready-to-use exploit chain.

## 📄 License

The research code and documentation in this repository are provided for study and
reproduction. No license is granted beyond what is stated here; add one before redistributing.
Sony's WebKit source remains under its original license and is not redistributed by this
repository.

---

<div align="center">

**Independent research · Evidence-driven validation · Responsible disclosure**

*Not affiliated with or endorsed by Sony Interactive Entertainment.*

</div>
