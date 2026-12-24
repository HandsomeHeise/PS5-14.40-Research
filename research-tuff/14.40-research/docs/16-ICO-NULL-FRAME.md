# 16 — ICO/PNG null-frame dereference (fork-only, fixed before 627)

Campaign 5 ran the image-byte mutator inside the 14.40 fork build. It produced 451 ASAN
reports in 800 iterations, all one bug. It reproduces 3/3 standalone, and it does **not**
reproduce on the 627 build -- so the console's engine already has the fix. Recorded because it
is the first signal fork-side fuzzing has produced, and because it shows how the two builds
are used to date a bug.

## Signal

```
==ERROR: AddressSanitizer: SEGV on unknown address 0x000000000000
The signal is caused by a READ memory access.
    #0 WebCore::ScalableImageDecoderFrame::operator=()  ScalableImageDecoderFrame.cpp:46
    #1 WebCore::ICOImageDecoder::decodeAtIndex(unsigned long)  ICOImageDecoder.cpp:216
    #2 WebCore::ICOImageDecoder::decode(...)              ICOImageDecoder.cpp:158
    #3 WebCore::ICOImageDecoder::frameBufferAtIndex(...)  ICOImageDecoder.cpp:101
    #4 WebCore::ScalableImageDecoder::createFrameImageAtIndex
    ...
    #10 WebCore::CanvasRenderingContext2DBase::drawImage
SUMMARY: AddressSanitizer: SEGV ... in ScalableImageDecoderFrame::operator=
```

Every one of the 451 isolates has that exact SUMMARY. The page is an `<img src="data:image/x-icon;base64,...">` whose ICO
directory entry claims an embedded PNG, plus a `drawImage()` to force the decode.

## Cause

`ICOImageDecoder::decodeAtIndex()` at line 216 of the 605/fork tree:

```cpp
m_frameBufferCache[index] = *m_pngDecoders[index]->frameBufferAtIndex(0);
```

If the embedded PNG has not parsed its own header yet -- which is the normal state when only
part of the icon has arrived -- the sub-decoder returns null and this dereferences address 0.
`operator=` then reads `other.m_decodingStatus` from `this == 0`, hence the SEGV at line 46
rather than inside the ICO code.

## Fix, and why it is not console-reachable

Upstream added the guard in `24545f4fcb` ("[non-cocoa][fuzz] Frame cache evicted or unparsed
frames dereferenced", 2026-08-29):

```cpp
// firstFrameBuffer() is null until the sub-decoder has parsed its own header, which has not
// happened yet when only part of the embedded PNG has arrived.
auto* frameBuffer = static_cast<PNGImageDecoder*>(m_pngDecoders[index].get())->firstFrameBuffer();
if (!frameBuffer)
    return false;
m_frameBufferCache[index] = *frameBuffer;
```

The 627 build has it. Same page, same harness, both builds:

```
== /home/ztnq/wk-asan      rc=0  OK        (627, console-era)
== /home/ztnq/wk-1400e     rc=3  TIMEOUT + ASAN SEGV   (605 fork)
```

Verdict: a real null-pointer dereference in the Sony fork's ICO decoder, fixed upstream before
the WebKit revision the console ships. Not a console bug. It does confirm the fork campaign can
surface fork-only defects, and gives a clean example of the fork/627 differential as a dating
tool rather than a hit detector.
