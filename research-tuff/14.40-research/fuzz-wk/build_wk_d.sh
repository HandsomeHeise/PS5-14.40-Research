#!/bin/bash
# Lean GTK WebKit + MiniBrowser, ASAN, no JIT/Wasm/WebGL/media, Release (small tree).
# Source: /mnt/d/webkit (upstream 627, symlinked to the C: checkout).
# Build:  $HOME/wk-asan inside the WSL ext4 (which lives on D: after the distro move).
set -o pipefail
SRC=/mnt/d/webkit
BUILD=$HOME/wk-asan

mkdir -p "$BUILD" || exit 1
cd "$BUILD" || exit 1

cmake -S "$SRC" -B "$BUILD" -GNinja \
  -DPORT=GTK \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_C_FLAGS="-g1" -DCMAKE_CXX_FLAGS="-g1 -isystem /usr/include/gstreamer-1.0" \
  -DENABLE_SANITIZERS=address \
  -DENABLE_JIT=OFF -DENABLE_DFG_JIT=OFF -DENABLE_FTL_JIT=OFF \
  -DENABLE_WEBASSEMBLY=OFF \
  -DENABLE_WEBGL=OFF -DENABLE_WEBGPU=OFF \
  -DENABLE_VIDEO=ON -DENABLE_MEDIA_SOURCE=OFF -DENABLE_MEDIA_STREAM=OFF \
  -DENABLE_WEB_CODECS=ON -DUSE_GSTREAMER=ON -DUSE_GSTREAMER_GL=ON \
  -DENABLE_MEDIA_RECORDER=OFF -DENABLE_MEDIA_CAPTURE=OFF \
  -DENABLE_MEDIA_CONTROLS=OFF -DENABLE_PICTURE_IN_PICTURE=OFF \
  -DENABLE_ENCRYPTED_MEDIA=OFF \
  -DENABLE_WEB_AUDIO=OFF -DENABLE_WEB_RTC=OFF \
  -DENABLE_PDFJS=OFF -DENABLE_WEBDRIVER=OFF \
  -DENABLE_INTROSPECTION=OFF -DENABLE_DOCUMENTATION=OFF \
  -DENABLE_GAMEPAD=OFF -DENABLE_SPEECH_SYNTHESIS=OFF \
  -DENABLE_SPELLCHECK=OFF \
  -DUSE_JPEGXL=OFF -DUSE_AVIF=OFF -DENABLE_WEBXR=OFF \
  -DENABLE_BUBBLEWRAP_SANDBOX=OFF -DENABLE_SANDBOX_EXTENSIONS=OFF \
  -DENABLE_MINIBROWSER=ON \
  > "$BUILD/configure.log" 2>&1
rc=$?
echo "CONFIGURE_RC=$rc"
if [ $rc -ne 0 ]; then
  grep -iE 'error|could not|not found|missing|required' "$BUILD/configure.log" | head -40
  tail -20 "$BUILD/configure.log"
  exit $rc
fi
echo "CONFIGURE OK"
ninja -C "$BUILD" -j6 MiniBrowser > "$BUILD/build.log" 2>&1
rc=$?
echo "BUILD_RC=$rc"
tail -25 "$BUILD/build.log"
exit $rc
