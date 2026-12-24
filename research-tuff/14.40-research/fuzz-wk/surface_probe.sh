#!/bin/bash
# What canvas/font surfaces does this build actually expose?
set -u
BIN="$HOME/wk-asan/bin"
cat > /tmp/surf.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>s</title>
<script>
function b(m){var i=new Image();i.src='http://127.0.0.1:8099/r?'+encodeURIComponent(m);}
var out=[];
function t(n,v){ out.push(n+'='+v); }
t('FontFace', typeof FontFace);
t('fonts', typeof document.fonts);
t('FontFaceSet', typeof FontFaceSet);
t('canvas', !!document.createElement('canvas').getContext('2d'));
t('filter', typeof document.createElement('canvas').getContext('2d').filter);
t('ctxFilterProp', 'filter' in document.createElement('canvas').getContext('2d'));
t('measureText', typeof document.createElement('canvas').getContext('2d').measureText);
t('ImageData', typeof ImageData);
t('XSLT', typeof XSLTProcessor);
t('OffscreenCanvas', typeof OffscreenCanvas);
t('Path2D', typeof Path2D);
t('createImageBitmap', typeof createImageBitmap);
t('UserAgent', navigator.userAgent);
window.onload=function(){ b('SURF '+out.join(' ')); };
</script>
EOF
: > /tmp/srv.log
(cd /tmp && python3 -m http.server 8099 > /tmp/srv.log 2>&1 &)
sleep 1
export DISPLAY=:0 WEBKIT_EXEC_PATH="$BIN" LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0 LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1
export GSK_RENDERER=cairo GDK_BACKEND=x11
( cd "$BIN" && timeout 15 ./MiniBrowser file:///tmp/surf.html >/tmp/surf.log 2>&1 )
echo "rc=$?"
grep -oE 'GET /r\?[^ ]*' /tmp/srv.log | sed 's|GET /r?||' | python3 -c "
import sys, urllib.parse
for l in sys.stdin: print(urllib.parse.unquote(l.strip())[:600])
"
pkill -f "http.server 8099"
