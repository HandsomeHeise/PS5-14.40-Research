#!/bin/bash
set -u
BIN="$HOME/wk-asan/bin"
export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0 LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1
export GSK_RENDERER=cairo GDK_BACKEND=x11
cd "$BIN"
timeout 20 ./MiniBrowser --features=help 2>&1 | grep -iE "canvas|font" | head -30
