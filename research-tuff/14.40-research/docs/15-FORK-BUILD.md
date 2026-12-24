# 15 — Building the 14.40 fork locally (and the four things that stop it)

The point of building 605-era Sony source instead of fuzzing 627 is that only this build can
carry a fork-only bug to a verdict. Getting it to link and run a page turned out to need four
fixes, each of which fails in a way that looks like something else. Recorded here so the next
build does not repeat the search.

## Toolchain and layout

```
source    /home/ztnq/src/WebKit-1400        (ext4; /mnt/c/9p made a single TU take ~50 min)
build     /home/ztnq/wk-1400e              (clang 21, -O3 -DNDEBUG, ASAN, GTK3)
port      GTK with ENABLE_X11_TARGET=ON, ENABLE_WAYLAND_TARGET=OFF
```

`-O3 -DNDEBUG` matters: `ASSERT` and `ASSERT_WITH_SECURITY_IMPLICATION` are compiled out, so
every unchecked `ImageBackingStore::pixelAt` is a real OOB write in the binary the console
runs, not a debug-only trip.

## 1. XSLT does not compile against current libxslt

```
XSLStyleSheetLibxslt.cpp:139: no matching constructor for 'XMLDocumentParserScope'
XSLTProcessorLibxslt.cpp:131: no matching function for call to 'xmlSetStructuredErrorFunc'
```

libxslt changed the structured-error callback to take `const xmlError*`; the 605 tree still
declares `xmlError*`. `Source/cmake/OptionsPlayStation.cmake` ships XSLT off, so configure
with `-DENABLE_XSLT=OFF` and move on.

## 2. gst_fft symbols are referenced but not linked

```
libwebkit2gtk-4.1.so.0.11.0: undefined reference to `gst_fft_f32_new'
```

`Source/WebCore/platform/audio/gstreamer/FFTFrameGStreamer.cpp` is compiled under
`USE(GSTREAMER)` regardless of WebAudio, but `Source/WebCore/platform/GStreamer.cmake` only
appends `GSTREAMER_FFT_LIBRARIES` to the link when `ENABLE_WEB_AUDIO` is on. Two ways out;
both were applied:

```
-DCMAKE_CXX_STANDARD_LIBRARIES="-lgstfft-1.0"     # appended after the objects
#if ENABLE(WEB_AUDIO) ... #endif                  # around FFTFrameGStreamer.cpp
```

## 3. VectorMath is only compiled with WebAudio

After the FFT library was linked:

```
undefined reference to `WebCore::VectorMath::multiplyByScalar(float const*, float, float*, unsigned long)'
```

`VectorMath.cpp` is listed in `Sources.txt` but `AudioChannel.cpp`, `StereoPanner.cpp` and
`FFTFrameGStreamer.cpp` are the only compiled users, and the definition ends up out of the
build. Guarding the FFTFrame TU out (fix 2) removes the last reference, so the link closes
with `ENABLE_WEB_AUDIO=OFF` — which is what PlayStation sets anyway:

```
OptionsPlayStation.cmake:256: WEBKIT_OPTION_DEFAULT_PORT_VALUE(ENABLE_WEB_AUDIO PRIVATE OFF)
```

## 4. Helpers are looked for in /usr/local/libexec

`Shared/glib/ProcessExecutablePathGLib.cpp` reads `WEBKIT_EXEC_PATH` only under
`ENABLE(DEVELOPER_MODE)`. A Release build with DEVELOPER_MODE off goes straight to the
compile-time `PKGLIBEXECDIR`:

```
ERROR: Unable to spawn a new child process: Failed to spawn child process
"/usr/local/libexec/webkit2gtk-4.1/WebKitNetworkProcess" (No such file or directory)
```

No sudo, so the fallback was patched to honour `WEBKIT_EXEC_PATH` when it is set:

```cpp
if (const char* execDirectory = g_getenv("WEBKIT_EXEC_PATH")) {
    String processPath = FileSystem::pathByAppendingComponent(...);
    if (FileSystem::fileExists(processPath))
        return processPath;
}
```

## 5. No display backend at all

With `-DENABLE_X11_TARGET=OFF -DENABLE_WAYLAND_TARGET=OFF` the build has neither
`PLATFORM(X11)` nor `PLATFORM(WAYLAND)` nor `PLATFORM(PLAYSTATION)`, so
`PlatformDisplay::createPlatformDisplay()` falls through to
`RELEASE_ASSERT_NOT_REACHED()`. The symptom is a silent `SIGABRT` right after the first
`PAGE` line, with no ASAN report and no stderr text:

```
#6 createPlatformDisplay () at PlatformDisplay.cpp:164
```

Rebuild with `-DENABLE_X11_TARGET=ON`. The PlayStation port takes the
`PlatformDisplayPlayStation` branch instead, so this one is a local-harness problem, not a
fork bug.

## Running it

```
BIN=$HOME/wk-1400e/bin
WEBKIT_EXEC_PATH=$BIN LD_LIBRARY_PATH=$HOME/wk-1400e/lib \
WK_NOWIN=1 DISPLAY=:0 ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:symbolize=1 \
LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 GSK_RENDERER=cairo GDK_BACKEND=x11 \
$BIN/wkbatch 2500 page.html...
```

`WK_NOWIN` keeps the toplevel unrealized, so a batch of thousands of pages maps no windows.

## Harness notes

`build_wkbatch3.sh` links `wkbatch` against this tree, which is GTK3 and `webkit2gtk-4.1`.
Two differences from the GTK4 build the 627 harness used:

- `gtk_init_check()` / `gtk_window_new()` take arguments in GTK3
  (`gtk_init_check(&argc, &argv)`, `gtk_window_new(GTK_WINDOW_TOPLEVEL)`);
- `JavaScriptCore/Headers` has to be on the include path for `<JavaScriptCore/JSBase.h>`.

## First runs on the fork

Smoke (three pages, one of them the WebP canvas page):

```
rc=0 ok=3 timeout=0 asan=0
```

Then the full 40,000-page replay corpus (`/tmp/wk-corpus-big`, seed 777, mutated from the
LayoutTests seed pool) through the fork, chunks of 250, timeout 3000 ms:

```
pages=40000 bin=/home/ztnq/wk-1400e/bin
asan-logs=0  timeouts=9  chunks-ok=160
```

No ASAN report. Nine pages hang, which is the same rate the 627 build showed on this corpus,
so nothing fork-specific so far. The fork-side mutation campaign is running against the same
376-seed SVG pool.

One caveat on interpretation: this build is ASAN, so `ENABLE(SECURITY_ASSERTIONS)` is 1
(`PlatformEnable.h`: `ASAN_ENABLED || !NDEBUG`) and `ASSERT_WITH_SECURITY_IMPLICATION` aborts
instead of continuing. A signal that only shows up here as an assertion failure may still be a
real OOB in the console binary -- see `14-WEBP-FRAME-CANVAS.md` for the worked example.
