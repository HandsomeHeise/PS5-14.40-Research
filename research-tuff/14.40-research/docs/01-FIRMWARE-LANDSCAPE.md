# 14.40 — firmware landscape

## Timeline (observed / public)

| Date | Firmware | Note |
|---|---|---|
| 2026-11-02 | 14.22 | one-line "security fixes" |
| 2026-11-17 | 14.23 | floor for online play; GTA VI requirement |
| 2026-12-03 | 14.40 | auto-update observed on the research console |

## What 14.23 research established

- Sony's `WebKit-1400` fork source was located and is the authoritative reference for
  layout: `../webkit-src/WebKit-1400/WebKit-1400/`.
- `CanvasRenderingContext2DBase::State` uses `AffineTransform` (6 doubles), not
  `TransformationMatrix`. Every offset in the older `CANVAS_STATE_GEOMETRY` doc after the
  transform is ~80 bytes fat.
- 43720 same-type reclaim is a real bidirectional float64 write (lineWidth, globalAlpha,
  transform, lineDash all cross-written). Confirmed by beacon logs.
- 673f4df FontProxy measureText UAF is a real crash. The resume path is float-locked:
  `FontCascade::width()` dereferences `m_fonts`, so a sprayed non-canonical mark crashes
  and a real pointer still only surfaces as a float.
- 312202 FontFace 192B leak is patched on 14.20+.
- APNG truncated-zlib leak decodes as zero-filled, not garbage.

## What 14.40 is

Unknown. Sony shipped no detail. Two possibilities matter:

1. 14.40 is 14.23 plus the fixes for the bugs above. Then the whole 14.23 primitive set is
   dead and the branch starts at the surface map.
2. 14.40 is 14.23 plus unrelated fixes, and the canvas bugs survive. Then the regression
   pass reopens the write and the read hunt continues from there.

The rig distinguishes these in one run. Do not skip it.

## Rules

- A "patched" label needs a beacon. Absence of a crash is not a patch; it can be a trigger
  that did not fire.
- Keep negative results. They are the map.
