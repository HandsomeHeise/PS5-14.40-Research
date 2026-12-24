# 14.40 — regression result (2026-12-03, first run)

Log: `results/beacons-20261203-183421.jsonl`
Console: `PlayStation 5/14.40`, `AppleWebKit/605.1.15`, origin `manuals.playstation.net`.

## Verdict

| Probe | Result | Meaning |
|---|---|---|
| 00 fingerprint | ok | 14.40 / 605.1.15 confirmed. no WebAssembly, no SAB, no OffscreenCanvas, no WebGL, no indexedDB. |
| 01 canvas reentry | **getter reenters, outer context refused** | 43720's free step is gone. |
| 02 same-type reclaim | **no alias, no cross-write** | 43720 closed via 01's guard. |
| 03 FontProxy reentry | **then getter fires inside measureText, no crash** | 673f4df no longer crashes; resume path guarded. |
| 04 JSC surface | **probe bug — OOM kill** | `repeat(0x7fffffff)` == MaxLength, 2 GiB alloc. fixed; rerun. |
| 05 API census | ok | see below |
| 06 typed array | ok | RAB resize correct, detached views correct, no lifetime bug |
| 07 CSS | ok | `replaceSync` does not call a patched `cssRules` getter (hits=0) |

## 01 / 02 — the canvas change

```
01 witness bmr-outer : getterCalls=1 innerCreated=true outerCreated=false same=null
01 control 2d-outer  : getterCalls=0 innerCreated=false outerCreated=true
02 uaf               : inner=true outer=false same=null
02 stale-read        : lineWidth=1.25 globalAlpha=1 alias=false
02 stale-write       : after=9.75 spray0=2.5
```

The getter still re-enters `getContext('2d')` and creates a live context. The **outer**
`getContext('bitmaprenderer', settings)` now returns `null`. With no outer context there is
no replace, no free of the 2d slot, and the 200-context spray has nothing to reclaim. The
stale wrapper keeps its own value (1.25) and the write stays local (9.75 on the wrapper,
2.5 on the spray). That is a closed primitive, not a missed spray.

The exact guard shape (before conversion vs after conversion) is what probe 08 maps.

## 03 — FontProxy

```
then-enter armed=false hits=1
then-enter armed=true  hits=2      <- fires inside the measure loop
fire-result: thenHits=1 saves=18 widths=5 ms=2 faceStatus=loaded
post-read: width=5
```

The thenable getter still runs while `armed` (inside the `measureText` loop) and the 18
`save()` calls still migrate the state stack. The call then returns width 5 and a second
`measureText` succeeds. On 14.23 this shape killed the renderer. So the resume-after-free is
fixed (likely the FontProxy / state is now retained across the reentry). Even if it were
still live, the return channel is a float, and 14.23 already proved that is not a read.

## 04 — rig bug, not a firmware finding

`repeat-overflow` used `"a".repeat(0x7fffffff)`. That is exactly `JSString::MaxLength`, so the
engine attempts a 2 GiB allocation and the panel dies. The watchdog blacklisted the probe.
Fixed: now uses `0x80000000` (one past MaxLength, throws) plus a bounded 1 MiB rope test.

## 05 — surface notes

- Present: `CanvasRenderingContext2D` (getTransform/setLineDash/roundRect), `ImageBitmapRenderingContext`, `Path2D`, `FontFace`/`FontFaceSet`, `Intl.Segmenter`, `ArrayBuffer.prototype.resize`, `BigInt64Array`, `Atomics`, `CSSStyleSheet.replaceSync`, `ShadowRoot`, `customElements`, `MessageChannel`/`BroadcastChannel`, `structuredClone`, `SharedWorker`, `WebSocket`, `MediaSource`, `caches`.
- Absent: `WebAssembly`, `SharedArrayBuffer`, `OffscreenCanvas`, `WebGL*`, `ArrayBuffer.prototype.transfer`, `Document.prototype.adoptedStyleSheets` (but `document.adoptedStyleSheets` works), `indexedDB`, `navigator.storage`, `showOpenFilePicker`, `RTCPeerConnection`, `WebTransport`, `WebCodecs`.

## 06 — typed array

Correct everywhere tested: `resize` updates view lengths, shrink zeroes out-of-range
access (`u63=undefined`), transfer/detach yields `len=0`, `set` overlap is memmove-safe,
`subarray` bounds correct. No length/backing-store mismatch. `transfer` is missing entirely.

## 07 — CSS

`replaceSync` does not read `cssRules`, so a patched getter never fires (`hits=0`). Sheet
adoption on `document` and `ShadowRoot` works. No reentry surface found here.

## Next

Run 04 (fixed) and 08. Everything else on the first list is closed or clean.

---

# Second run — 08 + 04 (2026-12-03)

Log: `results/beacons-20261203-183706.jsonl`

## 08 — the guard, mapped

```
bmr-after-2d        : getterCalls=1 inner=true outer=false
2d-after-bmr        : getterCalls=0 inner=false outer=true
bmr-after-2d-reset  : getterCalls=1 inner=true resetDone=true afterResetCtor=recreated outer=false
2d-after-2d-reset   : getterCalls=0 inner=false outer=true
same-type-repeat    : same=true
```

Read it carefully:

- A canvas that already holds a 2d context **never** yields a bitmaprenderer, even after
  `canvas.width` reset the 2d state (`afterResetCtor=recreated`). The reset does not clear
  the guard.
- The reverse direction is not even evaluated: a `2d` request does **not** run the
  dictionary getter (`getterCalls=0`), so there is no reentry to exploit there. The only
  kind that evaluates the dictionary is `bitmaprenderer`, and it refuses after a context
  exists. Both directions dead.

Conclusion: **43720 is fully closed on 14.40.** Canvas has no live reentry path left.

## 04 — JSC surface, clean

All 21 steps correct: `repeat(0x80000000)` throws `RangeError` before allocating,
`repeat(1<<19)` builds a 1 MiB rope (length/charCode consistent), `join`, `split`,
`replace`, `sort`, `splice`, `structuredClone` of typed arrays/DataView/Error all report
lengths that match their contents. `symbol-tostring` returns 17 as expected.

No length-vs-backing-store mismatch. The string/array read class is not present at this
level of probing.

## Board after two runs

| Gate | Status |
|---|---|
| G1 reentry (canvas) | present, but no context change possible |
| G2 free (canvas) | **closed** |
| G3/G4 reclaim/write | unreachable without G2 |
| FontProxy resume | guarded, no crash |
| G5 read (string/array) | not found in the surface sweep |
| New surface | 09 image/bitmap lifetime, 10 worker/message |

Next probes added: **09** (ImageBitmap detach / resize lifetime) and **10** (worker
structured-clone and transfer edge cases). Then the JSC build for real fuzzing.


---

# Local fork JSC — build and first results (2026-12-03)

The 1400 fork's JavaScriptCore now builds under clang 21 + ASAN +
`-fsanitize=fuzzer-no-link`.

```
~/fork-jsc-build/bin/jsc                    ok
~/fork-jsc-build/lib/libjavascriptcoregtk-4.1.so
fuzz-wk/fork_jsc_fuzz                       linked against the shared lib
```

Configure flags that were required on top of the plain GTK line:
`ENABLE_SPELLCHECK=OFF`, `USE_JPEGXL=OFF`, `ENABLE_WEBDRIVER=OFF`,
`ENABLE_WEB_CRYPTO=OFF`, `USE_OPENGL_OR_ES=OFF`, `ENABLE_BUBBLEWRAP_SANDBOX=OFF`,
`ENABLE_JOURNALD_LOG=OFF`, and clang 21 needs
`-Wno-missing-template-arg-list-after-template-kw` (LLIntData.h).

## TypedArray.from + resizable buffer (627 regression, absent in fork)

The 627 test `typedarray-from-oob.js` fails on the fork exactly as it does on
the unpatched upstream:

```
Exception: Error: Int32Array: 1024 callbacks (expected <= 5)
```

So the fork does not carry that guard. But the consequence is **not** memory
unsafety. Direct measurement on the fork:

```
shrink  (resize 64 -> 8 mid-loop)  : k=4 -> 5, k>=5 -> undefined
grow    (resize 64 -> 1 MiB)       : k=4..9 -> correct values, no ASAN report
grow + 0xEE spray of the old store : re-read values unchanged, spray untouched
```

Every element access after the resize goes through a bounds check that reloads
the current length; the loop simply keeps running and yields `undefined`.
The 627 fix is spec conformance and a DoS cap, not a read primitive.

**Verdict: probe 11 is a conformance witness, not a leak. Do not chase it.**

## Next

- `fuzz-wk/sweep_627_tests.sh` runs all 2160 stress tests that exist in 627 but
  not in the fork against the fork's jsc, flagging ASAN reports and signals.
- Probe 12 (module loader `.then` tampering) is staged: getter, proxy and plain
  wrapper variants around `import()` of a served module chain, logging any
  internal loader object that reaches userland.
