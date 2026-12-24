#!/bin/bash
# Full local loop: generate DOM pages, serve them, run them through ASAN MiniBrowser.
set -u
PAGES=${1:-/tmp/wk-pages}
OUT=${2:-/tmp/wk-results}
COUNT=${3:-40}
PORT=8099

rm -rf "$OUT"; mkdir -p "$OUT"
rm -rf "$PAGES"; mkdir -p "$PAGES"
: > /tmp/srv.log
(cd /tmp && python3 -m http.server $PORT > /tmp/srv.log 2>&1 &)
sleep 1

python3 /mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/gen_pages.py "$PAGES" "$COUNT" || exit 1
bash /mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/run_pages.sh "$PAGES" "$OUT" 20
rc=$?

echo "--- beacon results"
grep -oE 'GET /r\?[^ ]*' /tmp/srv.log | sed 's|GET /r?||' | python3 -c "
import sys, urllib.parse, collections
c = collections.Counter()
fails = 0
for line in sys.stdin:
    m = urllib.parse.unquote(line.strip())
    c[m.split(' ')[0]] += 1
    if ' fails=0' not in m and m.startswith('DONE'):
        fails += 1
        print('FAIL', m[:200])
print('beacons', dict(c), 'pages_with_fails', fails)
"
echo "--- asan files"
ls "$OUT"/asan.* 2>/dev/null | head
pkill -f "http.server $PORT" 2>/dev/null
exit 0
