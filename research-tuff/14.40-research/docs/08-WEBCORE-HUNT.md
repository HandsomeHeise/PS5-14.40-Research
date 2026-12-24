# WebCore: what 627 hardened and what the fork still has (2026-12-03)

No upstream git history locally (`/mnt/d/webkit` is a shallow clone, one commit), so the
method is a straight source diff: fork `Source/WebCore` (616.1.27 + Sony patches) against
`/mnt/d/webkit/Source/WebCore` (627.1.10), harvesting added lines that name a bug class.

Scan: `fuzz-wk/scan_webcore_fixes.sh` over canvas, html/canvas, platform/graphics,
image-decoders, dom, css, rendering, svg, xml, loader, editing, page.

19 files came back. After reading the hunks, four are real candidates and the rest are
renames, `[[unlikely]]` churn, or WTF vector type changes.

## Candidates

### A. XSLT import chain use-after-free — `Document.cpp`

627 added, in `Document::applyPendingXSLTransformsTimerFired()`:

```cpp
// Don't attempt to compile a stylesheet whose import chain is still loading.
// Compiling a partially-loaded tree can cause libxslt to free imported docs
// that WebKit still references, leading to use-after-free.
if (protect(processingInstruction->sheet())->isLoading())
    continue;
```

The fork has no such check: it compiles an `XSLStyleSheet` with `xsl:import`/`xsl:include`
that is still fetching. libxslt frees the imported document, WebKit keeps its pointer.
Reachable by a page with an `xml-stylesheet` PI (or the `XSLTProcessor` JS API) plus a
stylesheet that imports a resource which never completes.

Status: real heap UAF class, needs verification that 14.40 enables XSLT and that the
import timer can fire while loading. Next probe: PI-based trigger with a slow import,
then a transform; witness is a crash or a corrupted transform result. Mounting a JS-visible
witness is the hard part — the free is libxslt's `xmlDoc`.

### B. Renderer lifetime across style updates — `page/EventHandler.cpp`

627 wraps the renderer lookup in a scope:

```cpp
// The style updates below can rebuild the render tree and destroy the renderer if style
// is dirty (e.g. mousemove handler mutates the DOM). We scope the renderer lifetime so it
// isn't dangling (and CheckedPtr does not assert).
{
    CheckedPtr renderer = targetNode->renderer();
    ...
    m_autoscrollController->startAutoscrollForSelection(renderer);
```

Fork holds a raw `RenderObject*` across `updateSelectionForMouseDrag()`, which can run
script (selectionchange) and dirty style. Needs drag/autoscroll on a list box and a JS
listener that mutates DOM. Gamepad cursor on PS5 still synthesises mouse events, so the
path exists, but the primitive is only as good as the freed RenderObject we can reclaim.

### C. Pixel conversion size and initialisation — `platform/graphics/PixelBufferConversion.cpp`

627 added:

```cpp
RELEASE_ASSERT(hasEnoughBytesForConversion(source, destinationSize), "Source buffer is too small ...");
RELEASE_ASSERT(hasEnoughBytesForConversion(destination, destinationSize), "Destination buffer is too small ...");
zeroImagePixels(...);   // destination must read as transparent black rather than uninitialised
destinationRow[x + 3] = 255;  // do not expose uninitialised memory
```

Fork does an unchecked `memcpy(destination.rows, source.rows, source.bytesPerRow * height)`
and never zero-fills. If any caller can hand a view smaller than `destinationSize`, that is
an OOB write into the destination, or an OOB read of source into an ImageData we can read
back. That is the class we want most: an OOB *read* here is a JS-visible heap leak.

Reachability is the open question. The canvas callers
(`CanvasRenderingContext2DBase::roundTripThroughPremultipliedRepresentationForQuantization`,
`ImageBufferBackend::getPixelBuffer/putPixelBuffer`) compute sizes from the same rect they
pass, so they are consistent. `FilterImage::copyImageBytes` and the JPEG XL decoder are the
other two. Fork has JPEGXL compiled out (Sony config), so filters are the path.

### D. Canvas text and filter edges — `CanvasRenderingContext2DBase`

627 has crash tests the fork does not: `canvas-filter-fillText-crash`,
`canvas2d-measuretext-uaf`, `offscreen-canvas2d-measuretext-uaf`,
`offscreen-canvas-measuretext-font-metrics-uaf`, `canvas-imagedata-dimension-no-overflow`,
`check-stale-putImageData`. Offscreen variants are dead on PS5 (no OffscreenCanvas,
probe 00). The on-screen `measureText` shape is exactly probe 03: the `FontFace.prototype.then`
getter reentering `save()` inside the measurement loop. 14.40 survives it, but "survives"
in a non-ASAN build does not mean the stale object was not read.

## New probes

| Probe | What it proves |
|---|---|
| 15 `canvas-state-reentry` | whether the state stack a reentrant font callback grows is still coherent after `measureText` — every state tagged with unique width/join/cap/miter/dash/font, then read back |
| 16 `canvas-pixel-init` | whether a partially out-of-bounds `getImageData` returns zeroed pixels or heap contents — the direct test of candidate C seen from JS |
| 17 `canvas-text-filter` | filter after a deep save stack + fillText, unrealizable font, `isPointInStroke` bounds, TextMetrics field set |

Probe 16 is the one that can hand us a read primitive on its own: non-zero bytes in an
all-outside `getImageData` means the result buffer was never written, and the bytes are
whatever was in the heap at that allocation.

---

# Console results, probes 15-17 (2026-12-03)

Log: `results/beacons-20261203-192118.jsonl`

## 16 - pixel initialisation: CLOSED

Every out-of-bounds region comes back as zeros, and the only non-zero bytes are the part of
the rect that really is inside the canvas.

```
far-positive        256 B  nonzero=0
far-negative        256 B  nonzero=0
all-outside-left   1024 B  nonzero=0
huge-offset-one-px    4 B  nonzero=0
createImageData   16384 B  nonzero=0
edge-overflow       256 B  nonzero=64   <- the 4x4 in-canvas corner, colour 3f7fbf
sampled 48 outside reads: 0 non-zero runs
```

So `ImageBufferBackend::getPixelBuffer` + `zeroFill()` behave on 14.40, and
`createImageData` is zeroed too. Candidate C's unguarded `memcpy` is not reachable through
`getImageData` / `createImageData`. That route to a JS-visible read is dead. The filter and
decoder callers of `convertImagePixels` are still unaudited, but they were not reachable
from any of these APIs.

## 17 - canvas text / filter: clean

```
filter after 15 saves + fillText  drew nz=47, filter still blur(5px)
unrealizable font '10px ""'       width=24, font falls back to 10px sans-serif
isPointInStroke after mutation    true/true/true
TextMetrics                        w=131 asc=13 desc=3, 12 fields
1e9px font                         w=0, font string preserved
```

No crash, no stale value, no filter/state interaction. Nothing here.

## 15 - v1 was a null test

v1 awaited `face.loaded` before measuring, so the font was already resolved when
`measureText` ran: `reentries=0`, `saves=0`, and the whole probe measured nothing. The
reentry only exists while the face is still loading, which is the 627 test shape and probe
03's shape. Rewritten as v2: register the face, set it as the canvas font, measure
immediately, and inside the `then` getter capture the state stack, push 40 tagged states
past the inline capacity, read the top, pop them, and read again.

v1 numbers, for the record: `stack-before` matched the top tag exactly
(`2.25|round|square|7|5,8,2`), measureText width=23, state unchanged after.

## Probe 18 - XSLT import chain (candidate A)

Files: `probes/xslt/host.xml` (PI -> `sheet.xsl`), `probes/xslt/sheet.xsl`
(`xsl:import href="/slow/xsl?delay=4"`), `probes/xslt/host-include.xml` +
`sheet-include.xsl` (same stall, `xsl:include`), `probes/xslt/host-control.xml` +
`sheet-fast.xsl` (no import, proves XSLT runs at all).

Host side: `/slow/xsl?delay=<0..20>` sleeps then returns a minimal stylesheet. It is served
at the origin root, outside the guide prefix, so the URL inside the XSL resolves without the
`/document/pb/ps5` prefix. `.xsl` is forced to `application/xml` via `extensions_map`.

Page: `probes/18-xslt-import-uaf.html`. Up to 8 cycles, three same-origin documents per cycle
(control, import, include), loaded as hidden iframes with unique nonces, polled at 200 ms for
`TRANSFORMED` / `RAW`, then removed. Per-frame verdict, text, readyState and ms are beaconed;
a heartbeat every 2 s plus `cycle-start` before the frames exist means a death is localisable
to the exact cycle and variant.

Verdicts: `transformed` = correct output; `raw` = transform never ran (PI ignored or XSLT
off); `empty`/`other` = output produced from a bad tree, which is the partial-compile shape;
no further beacons = process died on a freed imported doc.
## Probe 18 result - candidate A is DEAD (2026-12-03)

Log: `results/beacons-20261203-193640.jsonl`

```
surface  {"xsltProcessor":"undefined","domParser":"function",
          "xmlDoc":"application/xml",
          "err":"ReferenceError: Can't find variable: XSLTProcessor"}
```

All 24 frames across 8 cycles stayed `RAW`. The PI is never honoured, the stylesheet is
never fetched, and the JS API is not in the build - `ENABLE_XSLT` is off in Sony's
configuration. No `XSLTProcessor`, no `Document::applyPendingXSLTransformsTimerFired`, no
libxslt. Candidate A cannot be reached on 14.40 by any route, and the 616-vs-627 diff for
`XSLTProcessorLibxslt.cpp` is irrelevant to this firmware.

First run was an invalid measurement of my own making: the poll treated `raw` as a terminal
verdict, so every frame latched at ~203 ms, before `readyState` had even moved. Fixed by
polling to a 9 s deadline with `raw` as an intermediate state. Verdict is unaffected: XSLT
is simply not compiled in.
## Candidate E - image decoders leave the rest of the frame undefined

The canvas buffer path is clean (probe 16), but a decoder that fails midway can hand back a
partially written frame, and `drawImage` publishes it to JS through `getImageData`. 627 hardens
exactly this area: `PixelBufferConversion` zero-fills and forces alpha, and the fork has no
`hasEnoughBytesForConversion` guard.

Probe 19 (`probes/19-img-truncated-decode.html`) decodes a 90-file corpus: PNG (RGBA + RGB),
JPEG, GIF, WebP lossy + lossless, BMP, TIFF, ICO, each at full, 7 truncations, header-only, and
a byte-flipped copy. Generator: `tools/make_image_corpus.py` (PIL), manifest at
`probes/images/manifest.json`.

Per file, two independent decodes (fresh `Image`, unique query so nothing is cached). Signals:

- `hash a != hash b` -> the decoder wrote different bytes for identical input, i.e. part of the
  frame came from whatever was in the allocation. Heap spray of `0x5a` happens before every
  decode so a leak is also recognisable byte-wise (`marker`).
- `alpha == 0 && rgb != 0` -> transparent pixel carrying colour, which premultiplication
  cannot produce; the bytes are decoder heap.
- 32 px margin outside the 128x128 draw non-zero -> draw wrote outside the image.

Costs ~180 decodes, sequential, no crash expected.
## Probe 20 - decode() on a partial PNG never settles (2026-12-03)

Log: `results/beacons-20261203-195909.jsonl`

Phase A (decode + draw): full PNG `decode:ok`, then `begin`/`loaded` for `t012` and silence
for 20 s -> watchdog `crash-suspected`.

Phase B (draw, no decode): all ten png-alpha files complete. Full draws (nz=13824), every
truncated file draws `nz=0` with the same hash.

Phase C (decode, no draw): same stop at `t012`.

So drawImage is not involved. The stop is `HTMLImageElement.decode()` not settling: the promise
neither resolves nor rejects for a truncated PNG, and the probe awaited it forever. That is a
promise-liveness bug, not a crash - the view was idle, not dead.

Suspected site: `ImageLoader::decode()` appends the promise to `m_decodingPromises` and calls
`BitmapImage::decode(callback)`; if the decoder reaches a terminal-but-not-complete state the
callback is never invoked and the queue is never drained. Worth reading `BitmapImage::decode` +
`ImageDecoder::decode` for the incomplete-frame branch.

Positive result from phase B: truncated PNGs draw as fully transparent. No uninitialised pixels
reach the canvas on that path.

## Probe 21 - SVG filters do not fabricate pixels (2026-12-03)

Log: `results/beacons-20261203-231440.jsonl`

Gate (all three had to pass before any variant counted):
- ctl solid, no filter      nz=9216  (= 96x96 source box exactly)
- ctl solid + blur2         nz=11200 (> box, blur spread)
- ctl transparent, no filter nz=0

Gate passed. 17 variants, 0 flagged.

Every input-referencing primitive returned `nz=0`, `a0=0`, identical hash to the
transparent control across both renders with a 0x5a spray between them:
blur2/8/40, offset61, shadow, dilate12, erode12, displace, tile, colormatrix,
component-transfer, merge-chain, blend, huge-region-blur (1100% region),
user-space (600x600 userSpaceOnUse region).

Generators behaved: turbulence nz=16346, flood nz=16384, both margin=0, so all
generated content stayed inside the 128x128 draw rect.

Conclusion: the filter pipeline premultiplies correctly and does not read past
the source extent when the source is fully transparent, including when the
filter region is forced far outside the viewport. Thread CLOSED, no leak.

Two probe bugs fixed on the way (both had made v1 inert):
- v1 used a nested <image href="data:..."> inside an SVG loaded as a CSS image;
  the SVG-as-image external-resource rule silently drops it, so every filter ran
  on an empty source and the control also read 0. Source is now inline vector.
- v1 emitted duplicate filter region attributes when an override was supplied,
  producing an XML parse error on the two custom-region variants.

## Candidate B - sourceless in the fork (2026-12-03)

Read the actual hunk against the fork.

What 627 changed in `handleMouseDraggedEvent`:
- scoped the `renderer` lookup in a `CheckedPtr` block
- `startAutoscrollForSelection` now returns bool and the flag is only cleared on success
- added `event.event().inputSource() == MouseEventInputSource::Touch -> return false`

Fork keeps a raw `RenderObject* renderer`, but it is **not used after**
`startAutoscrollForSelection(renderer)`; the following block re-hit-tests and calls
`updateSelectionForMouseDrag`, neither of which touches that pointer. So the renderer
scoping is defensive, not a fork bug. `m_autoscrollRenderer` is already a WeakPtr in the
fork too, so the timer cannot resurrect it.

The one real lifetime difference is in `AutoscrollController::autoscrollTimerFired`:

    fork: LocalFrame& frame = m_autoscrollRenderer->frame();   // reference
    627:  Ref frame = m_autoscrollRenderer->frame();           // strong

Fork then calls `frame.eventHandler().updateSelectionForMouseDrag()`, which can run
selectionchange script. If that script detaches the frame (the autoscroll started in an
iframe that the iframe's own script removes from the parent), the `LocalFrame&` is dangling
and the next `frame.eventHandler()` is a use-after-free on a destroyed LocalFrame.

Reachability, not the bug, is the question. It needs a real press-and-hold drag with the
button still down while the pointer moves, started inside a subframe. Probe 22 is the
reachability test: it counts pointerdown/move/up, mousedown/move/up with buttons&1, drag,
selectionchange and scroll, on the top document and inside an iframe.

If `press=false` or `moveDown=0` on 14.40, candidate B cannot be started from the console
cursor and is closed as inert. If both are non-zero, B is live and the next probe is the
iframe-removal sequence under drag.

## Probe 22 - pointer census: no drag on 14.40 (2026-12-03)

Log: `results/beacons-20261203-232718.jsonl`

Top document, ~1100 cursor samples over the session:

- `pointermove`/`mousemove` 1094 each - the cursor streams moves normally
- `mousedown` 38, `pointerup` 34, `mouseup` 34 - presses work
- `mousemove` with `buttons & 1`: **0**. every press is down+up at the same point
  (e.g. down 27,405 -> up 27,406, one pixel apart)
- `dragstart` 0, `drag` 0, `selectstart` 9, `selectionchange` 7, `scroll` 10
- iframe receives its own down/up but likewise no move-while-down

So the console cursor emits a discrete click, never a press-and-hold drag. Candidate B needs
`handleMouseDraggedEvent` to run, which requires mouse move with the left button still down.
That never happens here, so the `LocalFrame&` lifetime gap in `autoscrollTimerFired` is
unreachable from the browser cursor.

Candidate B: CLOSED as inert on 14.40. Keep the source note for the record - if a
press-hold input path ever appears (USB mouse, remote play, a future pad mapping), this is
the sequence to retry: iframe containing a listbox, drag started inside it, child script
removes the iframe from the parent inside `selectionchange`.

Useful side facts for later probes: selectionchange and scroll are reachable from a click,
so selection- and scroll-driven code paths are live even though drag is not.
