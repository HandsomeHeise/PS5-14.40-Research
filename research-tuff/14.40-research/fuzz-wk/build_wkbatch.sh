#!/bin/bash
# Build wkbatch: one-process page loader against the ASAN WebKitGTK build.
set -eu
SRC=$(dirname "$(readlink -f "$0")")
BUILD="$HOME/wk-asan"
OUT="$BUILD/bin/wkbatch"

INC="-I$BUILD/WebKitGTK/DerivedSources -I$BUILD/WebKitGTK/Headers -I$BUILD/JavaScriptCoreGLib/Headers -I$BUILD/JavaScriptCoreGLib/DerivedSources"
INC="$INC $(pkg-config --cflags gtk4 libsoup-3.0)"
LIBS="-L$BUILD/lib -lwebkitgtk-6.0 -ljavascriptcoregtk-6.0 $(pkg-config --libs gtk4 libsoup-3.0)"

clang -O1 -g1 -fsanitize=address -fno-omit-frame-pointer \
  $INC "$SRC/wkbatch.c" -o "$OUT" $LIBS

echo "built $OUT"
ldd "$OUT" | grep -E "webkitgtk|javascriptcore" | sed 's/^/  /'
