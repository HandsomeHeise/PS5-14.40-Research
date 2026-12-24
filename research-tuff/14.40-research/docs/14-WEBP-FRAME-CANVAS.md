# 14 — WebP frame-vs-canvas write (14.40 fork)

Status: **an OOB heap write in the 14.40 fork's WebCore, reproduced under ASAN with a libwebp
whose demuxer does not clamp frames to the canvas. That clamp exists in every libwebp release
from v0.6.0 onward, so a stock libwebp makes the input fail cleanly before WebCore sees it. This
is a WebCore hardening gap, not (yet) a console-reachable bug; it needs a console whose libwebp
lacks or weakens `CheckFrameBounds`.**

## The code

`Source/WebCore/platform/image-decoders/webp/WEBPImageDecoder.cpp`, `applyPostProcessing`.
The 14.40 fork:

```cpp
if (!WebPIDecGetRGB(decoder, &decodedHeight, &decodedWidth, 0, 0))
    return;
if (decodedHeight <= 0)
    return;

const IntRect& frameRect = buffer.backingStore()->frameRect();
ASSERT_WITH_SECURITY_IMPLICATION(decodedWidth == frameRect.width());
ASSERT_WITH_SECURITY_IMPLICATION(decodedHeight <= frameRect.height());
const int left = frameRect.x();
const int top = frameRect.y();

for (int y = 0; y < decodedHeight; y++) {
    const int canvasY = top + y;
    for (int x = 0; x < decodedWidth; x++) {
        const int canvasX = left + x;
        auto* address = buffer.backingStore()->pixelAt(canvasX, canvasY);
        ...
    }
}
```

`pixelAt` in `ImageBackingStore.h` is arithmetic plus an ASSERT:

```cpp
uint32_t* pixelAt(int x, int y) const
{
    ASSERT(inBounds(IntPoint(x, y)));
    return m_pixelsPtr + y * m_size.width() + x;
}
```

The fork's own build flags for WebCore are `-O3 -DNDEBUG`, so both `ASSERT` and
`ASSERT_WITH_SECURITY_IMPLICATION` compile out. The loop is therefore an unchecked write into
the frame buffer.

`decodedWidth` comes from libwebp and is the frame's own pixel width. `frameRect` is the ANMF
rectangle *intersected with the canvas* (`initFrameBuffer`):

```cpp
IntRect frameRect(webpFrame->x_offset, webpFrame->y_offset, webpFrame->width, webpFrame->height);
frameRect.intersect({ { }, size() });
```

When a frame is larger than the canvas the container declares, `decodedWidth` stays at the
frame width while `frameRect.width()` is the clipped one. Every row then writes
`decodedWidth - frameRect.width()` pixels beyond the row, and the last rows write past the
end of the backing store.

## What upstream does now

627 has the same function with the copy clamped and the frame buffer size checked:

```cpp
const int copyWidth = std::min(decodedWidth, frameRect.width());
const int copyRows  = std::min(decodedRows,  frameRect.height());
```

and `frameBufferAtIndex` gained

```cpp
if (index >= m_frameBufferCache.size())
    return nullptr;
```

`LayoutTests/fast/images/webp-frame-exceeds-canvas.html` was added as the regression test.
Its own comment states the invariant: *"must not write outside the frame buffer"*.

## Why the test asset does not reproduce here

`LayoutTests/fast/images/resources/awebp-frame-exceeds-canvas.webp` is a 948-byte,
ten-frame animation: VP8X canvas 32x32, every ANMF frame 63x63 at 0,0.

libwebp 1.5.0 refuses the file at the demuxer, so `parseHeader` never gets a canvas and the
decoder never runs. Measured directly (not through WebKit):

```
$ ./demux awebp-frame-exceeds-canvas.webp
demuxState=-1 demux=NULL
$ ./demux awebp00.webp
demuxState=2 canvas=63x63 frames=10 first=63x63@0,0
```

and in the browser: `awebp00.webp` → `naturalWidth 63`, the exceeds-canvas asset → `error`.

So the bounds check that protects the vulnerable loop lives in libwebp, not WebKit.

## What decides it on the console

The PlayStation port compiles WebP on:

```
Source/cmake/OptionsPlayStation.cmake:336:  SET_AND_EXPOSE_TO_BUILD(USE_WEBP ON)
```

and links Sony's own libwebp, not the host's. If that libwebp is old enough to hand WebCore
the demuxer frame without clamping it to the canvas — which is exactly why WebKit added the
clamp in the first place — the unclamped loop above runs and writes past the frame buffer.

The check is one page load. Build the file with a permissive demuxer or take the LayoutTests
asset as-is:

```html
<img src="awebp-frame-exceeds-canvas.webp">
<script>
addEventListener('load', () => {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  c.getContext('2d').drawImage(document.images[0], 0, 0);
});
</script>
```

Web process dies, or survives → verdict. `getComputedTextLength`-style probing cannot answer
this one; only a decoder that accepts the container can.

## Files

```
demux.c                   libwebp demux verdict for a file
webp_chunks.py            RIFF/VP8X/ANMF layout dump
gen_webp_poc.py           page that draws the asset twice and reads pixels back
probe_webp_load.sh        file:// vs data: vs octet-stream, naturalWidth per case
probe_webp_any.sh         normal animated WebP vs the oversized-frame asset
```

## Other fork-vs-627 decoder deltas measured in the same pass

- `ICOImageDecoder::decodeAtIndex` (fork) does `m_frameBufferCache[index] =
  *m_pngDecoders[index]->frameBufferAtIndex(0);`. Upstream null-checks that pointer, because
  a PNG sub-decoder whose header has not arrived returns `nullptr`. A 26-byte icon whose
  entry is exactly the four bytes `\x89PNG` reaches it. Null dereference in WebProcess —
  crash, not corruption.
- `BMPImageReader::readInfoHeader` negates `biHeight` without rejecting `INT32_MIN`
  (upstream added the check). On 64-bit the resulting negative height is later rejected by
  `ImageBackingStore::isOverSize`, so it is signed-overflow UB, not an overflow write.
- `PNGImageDecoder` (fork) has no frame-count or decoded-pixel cap; upstream added
  `cMaxFrameCount = (1 << 18) - 1` and `cMaxDecodedPixels`. APNG with a huge frame count is
  an allocation DoS in the fork.

## Small-rect bypass — tried, does not work on libwebp 1.5

The demuxer validates the ANMF rectangle against the canvas, so the obvious dodge is a
32x32 ANMF rect (inside a 32x32 canvas) whose embedded VP8L chunk decodes at 63x63. If libwebp
only checked the rectangle, the fragment it hands WebCore would still report the larger
bitstream size. It does not:

```
$ python3 gen_anim_smallrect.py awebp00.webp anim-smallrect.webp
wrote anim-smallrect.webp (96 bytes) VP8L=20 anmf_rect=32x32
$ /tmp/demuxchk anim-smallrect.webp
state=-1 demux=(nil)
```

libwebp parses the frame bitstream during `WebPDemuxPartial` and rejects a mismatch with the
ANMF rect. So on this libwebp the only way to get `decodedWidth > frameRect.width()` into
`applyPostProcessing` is the original oversized-rect asset, and that is rejected before
`parseHeader`. Verdict still needs the console's libwebp.

## Proving the precondition with a permissive demuxer

The rejection is a demuxer policy, not a decoder limit. Rebuilding libwebp 1.5.0 with
`CheckFrameBounds()` forced to return 1 (`/tmp/webpperm`, same sonames) reproduces the
pre-clamp behaviour the 14.40 decoder was written against:

```
$ LD_LIBRARY_PATH=/tmp/webpperm/lib /tmp/framechk awebp-frame-exceeds-canvas.webp
canvas=32x32 anmf=63x63 frag=28
status=0 decoded=63x63 (backing store would be 32x32)

$ env -u LD_LIBRARY_PATH /tmp/framechk awebp-frame-exceeds-canvas.webp
demux rejected
```

With that pair -- backing store 32x32 from the canvas, `WebPIDecGetRGB` 63x63 from the frame
-- `applyPostProcessing` writes `pixelAt(0..62, 0..62)` into a 32x32 buffer. That is the
heap-buffer-overflow the fix clamps.

### First run on the fork: the guard fires

The fork's ASAN build first hit the two lines above them:

```
ASSERTION FAILED: decodedWidth == frameRect.width()
WebCore/platform/image-decoders/webp/WEBPImageDecoder.cpp(271)
WebCore::WEBPImageDecoder::applyPostProcessing

Thread 1 received signal SIGABRT
#5 WTFCrashWithSecurityImplication ()
#6 applyPostProcessing () at WEBPImageDecoder.cpp:271
#7 decodeFrame () at WEBPImageDecoder.cpp:204
...
#15 drawImage () at CanvasRenderingContext2DBase.cpp:1650
```

That is the geometry mismatch itself, confirmed from the console's own code path:
`decodedWidth = 63`, `frameRect.width() = 32`, reached from a `drawImage`. Two things follow.

- `ASSERT_WITH_SECURITY_IMPLICATION` is not `ASSERT`: it survives `NDEBUG` when
  `ENABLE(SECURITY_ASSERTIONS)` is on. `PlatformEnable.h:444` turns that on for `ASAN_ENABLED
  || !NDEBUG`. So *this local build* aborts at the guard instead of writing.
- The console release is neither ASAN nor debug, so `ENABLE(SECURITY_ASSERTIONS)` is 0 and the
  two lines compile to `((void)0)`. The unclamped loop then runs unchecked -- the OOB write.

`patch_webp_assert.sh` removes exactly those two assert lines (documented, console parity), so
the ASAN build can see the loop's write instead of stopping at the guard.

### The write

```
==349260==ERROR: AddressSanitizer: heap-buffer-overflow
WRITE of size 4 at 0x75560bc6d100 thread T0
0x75560bc6d100 is located 0 bytes after 4096-byte region [0x75560bc6c100,0x75560bc6d100)
    #0 setPixel ImageBackingStore.h:142
    #1 WebCore::WEBPImageDecoder::applyPostProcessing WEBPImageDecoder.cpp:287
    #2 WebCore::WEBPImageDecoder::decodeFrame WEBPImageDecoder.cpp:204
    ...
    #10 WebCore::CanvasRenderingContext2DBase::drawImage CanvasRenderingContext2DBase.cpp:1650
SUMMARY: AddressSanitizer: heap-buffer-overflow ImageBackingStore.h:142 in setPixel
```

The 4096-byte region is `32 * 32 * 4`, the canvas-sized backing store. The write is `setPixel`
at `pixelAt(32, 0)`, the first column past the row. From there the loop keeps going to
`(62, 62)`: `62 * 32 + 62 = 2046` words, so the last write lands about 4 KB past the end. The
written value is the decoded frame's own RGBA pixel, i.e. attacker-controlled 32-bit data, not
a fixed marker -- this is a controlled heap overflow, not a null deref.

Same input against the stock libwebp: `EVAL loaderror`, process alive. The entire delta between
"page errors" and "out-of-bounds write" is the demuxer clamp.

## Reachability: the demuxer clamp is old, not new

`CheckFrameBounds()` is present in every libwebp tag checked, back to v0.6.0:

```
v0.6.0  CheckFrameBounds=2  call_with_exact=1
v0.6.1  CheckFrameBounds=2  call_with_exact=1
v1.0.0  CheckFrameBounds=2  call_with_exact=1
v1.2.4  CheckFrameBounds=2  call_with_exact=1
v1.5.0  CheckFrameBounds=2  call_with_exact=1
```

and it compares the *bitstream-derived* frame size against the canvas. That is why all three
crafted variants are rejected by the stock demuxer: the oversized ANMF asset, an ANMF rect that
fits but whose VP8L chunk is larger, and a still VP8X with a larger VP8L chunk. With the clamp
removed all three reach `WebPDemuxGetFrame` as 63x63 frames on a 32x32 canvas.

Consequence: on a stock libwebp the demuxer guarantees `frame.width <= canvas`, so
`frameRect.width() == decodedWidth` always and the loop never runs past the buffer. The
`ASSERT_WITH_SECURITY_IMPLICATION` in the fork is a defense-in-depth guard against a decoder
that breaks that invariant, not a live exploit on its own. Verdict for the console reduces to a
single question that only the console can answer: does its libwebp enforce the clamp?

## AVIF dimension mismatch — real gap, but AVIF is off

627's `AVIFImageReader::decodeFrame` added

```cpp
if (IntSize(m_avifDecoder->image->width, m_avifDecoder->image->height) != imageSize) {
    m_decoder->setFailed();
    return;
}
```

so a later AVIF frame with a different size is rejected before
`avifImageYUVToRGB` writes it into a buffer sized from the first frame. The fork has no such
check and would write `image->height` rows of `image->width` pixels into a first-frame-sized
backing store — a direct heap overflow. It is unreachable here and on the console:

```
cmakeconfig.h:  #define USE_AVIF 0
OptionsPlayStation.cmake:249: WEBKIT_OPTION_DEFAULT_PORT_VALUE(USE_AVIF PRIVATE OFF)
```

Crossed off.
