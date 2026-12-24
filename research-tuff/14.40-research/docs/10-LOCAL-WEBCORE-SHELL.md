# Local WebCore shell (2026-12-09)

Until now every WebCore-side probe was console-only: a page, a beacon, and a verdict
inferred from whether something died. That can close a thread, but it cannot see a read
past a freed object that happens not to crash. This is the local ASAN build that can.

## What was built

Upstream `627.1.10` (git at `/mnt/d/webkit` inside WSL, distro `UbuntuD` on `D:`), GTK port.

```
build type     Release + ASAN (-g1), clang, -j6
tree           ~/wk-asan, 6.4 GB
binary         ~/wk-asan/bin/MiniBrowser + WebKitWebProcess / WebKitNetworkProcess / WebKitGPUProcess
media          ENABLE_VIDEO=ON  ENABLE_WEB_CODECS=ON  USE_GSTREAMER=ON  USE_GSTREAMER_GL=ON
off            JIT, Wasm, WebGL, media source/stream/recorder/capture, WebXR, JPEGXL, AVIF
```

Script: `fuzz-wk/build_wk_d.sh`.

## Three walls that had to come down

### 1. Media flags are a coherent set, not a menu

Lean-looking flips break compilation, and the failures are misleading:

| flag set | failure |
|---|---|
| `ENABLE_VIDEO=OFF`, `USE_GSTREAMER` default ON | `gst/gst.h` not found: no GStreamer include dir is propagated once VIDEO is off |
| `ENABLE_VIDEO=OFF`, `USE_GSTREAMER=OFF` | `MediaSamplesDecoder.cpp` still compiles unconditionally and only has a forward declaration of `VideoFrame` -> 14 errors on `RefPtr<VideoFrame>` |
| `ENABLE_VIDEO=ON`, `USE_GSTREAMER_GL=OFF` | `VideoFrameGStreamer.cpp`: `MemoryType::DMABuf` and `gst_dmabuf_memory_get_fd` are inside `#if USE(GSTREAMER_GL)` |

There is also a traps: `WEBKIT_OPTION_DEPEND(ENABLE_VIDEO USE_GSTREAMER)` means a stale
cached `USE_GSTREAMER=OFF` silently forces `ENABLE_VIDEO` back off no matter what you pass
on the command line. Delete `CMakeCache.txt` when flipping these.

Final answer: turn media fully on. `ENABLE_VIDEO` + `ENABLE_WEB_CODECS` + `USE_GSTREAMER(_GL)`
and keep only media *source/stream/recorder/capture* off.

### 2. Helper process path

```
Unable to spawn a new child process: Failed to spawn ".../WebKitWebProcess" (No such file or directory)
```

`ProcessExecutablePathGLib.cpp` only honours `WEBKIT_EXEC_PATH` inside
`#if ENABLE(DEVELOPER_MODE)`, and a Release build has that off, so the lookup falls through
to the compile-time `PKGLIBEXECDIR` (`/usr/local/libexec/webkitgtk-6.0`) which does not
exist on this box and cannot be created without root.

Patch: `fuzz-wk/patch_execpath.sh` moves the `WEBKIT_EXEC_PATH` check out of the
`DEVELOPER_MODE` block. One TU plus a relink (~10 ninja steps), not a rebuild.

### 3. Headless

WSLg gives `DISPLAY=:0`, `XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir`. Zink/EGL has no device
(`MESA: error: ZINK: failed to choose pdev`), no `xvfb`, no sudo password. Working set:

```
GDK_BACKEND=x11  DISPLAY=:0  LIBGL_ALWAYS_SOFTWARE=1
WEBKIT_DISABLE_DMABUF_RENDERER=1  GSK_RENDERER=cairo  ASAN_OPTIONS=detect_leaks=0
```

`broadwayd` is a dead end here: it listens, but GTK4 still reports `Failed to open display`.
rc `124` from `timeout` is the normal healthy outcome — MiniBrowser is a GUI event loop and
is expected to still be running when the budget expires.

## Two harness facts worth writing down

**`file://` hides every exception.** Pages loaded from disk are an opaque origin, so
`window.onerror` reports `Script error. @0` with no type and no line. Serve the page
directory over `http://127.0.0.1:8099` and the same throw becomes
`TypeError: Argument 1 ('path') to CanvasRenderingContext2D.isPointInStroke must be an
instance of Path2D @23`. Every diagnostic below came from that switch.

**`CanvasFilters` is a setting, not a compile flag.** `ctx.filter` does not exist unless
`CanvasFiltersEnabled` is on, and `UnifiedWebPreferences.yaml` defaults it **false**. A
filter page then silently does nothing (or spins in a `while (ctx.filter !== 'none')` loop).
14.40 has filters on — probe 17 proved `blur(5px)` survived a 15-deep save stack — so the
local shell has to match it. MiniBrowser exposes the switches, no rebuild needed:

```
--features=+CanvasFilters,-OffscreenCanvas,-CanvasLayers,-HTMLInCanvas
```

## Results

**Generic DOM matrix** (`gen_pages.py`: `dv`, `cons`, `hash`, `dom`) — 200 pages, 200 beacons,
0 ASAN, 0 oracle failures. Covers DataView/TypedArray byte-exact fill and readback, CSS getter
round-trips, canvas `toDataURL`/`getImageData`, hash stability, URL normalization, tree
mutate/clone/adopt/fragment/range.

**Candidate-directed** (`gen_pages_cand.py`, aimed at candidates C and D in
`08-WEBCORE-HUNT.md`) — 200 pages, 200 beacons, 0 ASAN, 0 failures:

| family | shape |
|---|---|
| `mtext` | `FontFace` load pending, `then` getter replaced on `FontFace.prototype`, 3-60 tagged saves pushed past inline capacity from inside the getter, `measureText` before/after — the probe 03 / probe 15 v2 shape |
| `filt` | `ctx.filter` + `fillText`/`strokeText` over 0-33 saves, alpha-0-with-colour oracle, blur-0 margin oracle, `getImageData` readback |
| `state` | save/restore coherence under reentrant callbacks, `createImageData` dimension overflow (`1e6` and `-1`), `putImageData` staleness, OOB `getImageData` zeroing |
| `fonts` | `measureText` and `TextMetrics` fields across font setter invalidation, unrealizable `10px ""`, `1e9px` strings |

### What this rules out

Candidate D's on-screen `measureText` shape and candidate C's filter-side pixel path do not
produce an ASAN report on 627 when driven exactly the way the console probes drive them. The
stale-object reads the console could not see are not happening there.

### What it does not rule out

- `ImageLoader::decode()` never settling on a partial PNG (probe 20). That is a promise
  liveness bug, not a memory error; ASAN is the wrong instrument, and the page just hangs.
- Decoder-side `convertImagePixels` callers other than filters (`FilterImage::copyImageBytes`,
  the JPEG XL decoder — compiled out here and on 14.40).
- Anything needing `OffscreenCanvas`, WebGL, or JIT, all off in both this shell and 14.40.

## Running it

```
# generic matrix
wsl -d UbuntuD -e bash /mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/run_local_dom.sh \
    /tmp/wk-pages /tmp/wk-results 200

# candidate-directed
wsl -d UbuntuD -e bash /mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/run_candidates.sh \
    /tmp/wk-cand /tmp/wk-candres 200
```

One MiniBrowser process per page, `timeout` bounded, `ASAN_OPTIONS=log_path=$OUT/asan`
so a report can never be lost in a killed page's stdout. `results.tsv` carries
`page / rc / asan / suspect / log`; a page that never emitted `DONE` is reported separately,
because a hang and a pass look identical otherwise.
