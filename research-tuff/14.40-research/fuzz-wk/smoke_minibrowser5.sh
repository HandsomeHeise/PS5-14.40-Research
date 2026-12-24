#!/bin/bash
# Smoke: verify the ASAN WebCore actually executes script, via a loopback fetch beacon.
cd "$HOME/wk-asan/bin" || exit 1
PORT=8099
rm -f /tmp/srv.log /tmp/mb.log

cat > /tmp/smoke.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>pending</title>
<body><h1 id=h>boot</h1>
<script>
  function beacon(msg) {
    var img = new Image();
    img.src = 'http://127.0.0.1:8099/hit?' + encodeURIComponent(msg);
  }
  window.onerror = function(m) { beacon('ERR ' + m); };
  beacon('BOOT');
  var dv = new DataView(new ArrayBuffer(64));
  dv.setUint32(0, 0xdeadbeef, true);
  var words = [];
  for (var i = 0; i < 500; i++) words.push('w' + i);
  var canvas = document.createElement('canvas');
  var ctx = canvas.getContext('2d');
  ctx.fillStyle = '#123456';
  ctx.fillRect(0, 0, 8, 8);
  var px = ctx.getImageData(0, 0, 1, 1).data;
  beacon('RAN dv=' + dv.getUint32(0, true).toString(16) + ' n=' + words.length +
         ' px=' + [px[0], px[1], px[2], px[3]].join(','));
</script>
EOF

(cd /tmp && python3 -m http.server $PORT > /tmp/srv.log 2>&1 &)
sleep 1

export DISPLAY=:0
export WEBKIT_EXEC_PATH="$HOME/wk-asan/bin"
export LD_LIBRARY_PATH="$HOME/wk-asan/lib"
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0
export LIBGL_ALWAYS_SOFTWARE=1
export WEBKIT_DISABLE_DMABUF_RENDERER=1
export GSK_RENDERER=cairo
export GDK_BACKEND=x11

timeout 20 ./MiniBrowser file:///tmp/smoke.html > /tmp/mb.log 2>&1
echo "rc=$?"
echo "--- server hits"
grep -o 'GET [^ ]*' /tmp/srv.log | head -10
echo "--- browser log (filtered)"
grep -vE "libEGL|MESA: error|MESA-LOADER" /tmp/mb.log | head -20
echo "--- asan"
grep -c 'AddressSanitizer' /tmp/mb.log
pkill -f "http.server $PORT" 2>/dev/null
