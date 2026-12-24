# 12 — JSC GC-shrink use-after-free (627 local shell)

Status: **closed, no primitive**. Recorded because it is a genuine engine defect, not
because it leads anywhere for 14.40.

## What it is

`JSArrayBufferView::finishCreation` reads `butterfly()->indexingHeader()->arrayBuffer()`
(`JSArrayBufferView.cpp:189/190`, `IndexingHeader.h:69`). The butterfly is allocated by
`ConstructionContext` and held only as a raw `Butterfly*` (`JSArrayBufferView.h:250`) —
it is not rooted at that point.

The view cell is allocated right afterwards. If that allocation runs the collector, the
sweep epilogue calls `BlockDirectory::shrink()`, which frees the MarkedBlock the fresh
butterfly lives in, because nothing has marked it yet. `finishCreation` then reads the
freed block.

```
free   runEndPhase -> sweepSynchronously -> MarkedSpace::freeBlock -> ~Handle
       -> FastMallocAlignedMemoryAllocator::freeAlignedMemory -> ::free     [thread T0]
read   JSArrayBufferView::finishCreation -> arrayBuffer                     [thread T0]
```

Region is a 16384-byte MarkedBlock, read at +336..400.

## Trigger

Canvas, `createImageData(16 MB)` then `.data` (only wasteful typed arrays reach the
`addReference` case), with the heap held over budget and the small-cell padding swept so
the view's cell allocation lands on the allocator slow path.

`fuzz-wk/` artefacts: `gen_shrink_variants6.py` (`pad1`/`pad8`), `rate_variants.sh`.

Deterministic on the local 627 ASAN shell: 10/10 for `pad1` and `pad8`, one report per
run. Small-cell churn alone: 0/6. Concurrent collector disabled: 0/6.
`JSC_collectContinuously=true`: 5/6.

## Why it is not usable on a console

- `SystemHeap::free` is `::free` (glibc). A 16 KB chunk stays in the arena, so the read
  does not fault. No ASAN on console means nothing observes it.
- Free and read are on the same thread in the same stack, with no JS and no allocation
  between them. There is no window in which the block can be reclaimed with controlled
  data, so `arrayBuffer()` cannot be made to return an attacker-chosen pointer.
- The chunk is untouched when read, so it still contains the original IndexingHeader and
  a live ArrayBuffer pointer. The read returns the correct value through freed memory.

Net: a robustness/correctness defect worth reporting upstream, with no memory-safety
consequence reachable from page JS.

## Present in the 14.40 fork

Same code exists in the Sony 1400 source: `JSArrayBufferView.cpp:189`,
`JSArrayBufferView.h:250`, `BlockDirectory.cpp:303`, `ImageData.idl:39`. So this is not a
627 regression — but per the above it does not become a console vector by being shared.
