#!/bin/bash
# Candidate-directed run: generate canvas/text/filter pages, run under ASAN over http.
set -u
PAGES=${1:-/tmp/wk-cand}
OUT=${2:-/tmp/wk-candres}
COUNT=${3:-48}
PORT=8099

rm -rf "$OUT" "$PAGES"; mkdir -p "$OUT" "$PAGES"
: > /tmp/srv.log
(cd /tmp && python3 -m http.server $PORT > /tmp/srv.log 2>&1 &)
sleep 1

python3 /mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/gen_pages_cand.py "$PAGES" "$COUNT" || exit 1
bash /mnt/c/Users/ztnq/Downloads/14.23ps/fuzz-wk/run_pages.sh "$PAGES" "$OUT" 15 "http://127.0.0.1:$PORT"

echo "--- beacons"
grep -oE 'GET /r\?[^ ]*' /tmp/srv.log | sed 's|GET /r?||' | python3 -c "
import sys, urllib.parse, collections
kinds=collections.Counter(); fails=[]; ran=set(); done=set()
for line in sys.stdin:
    m=urllib.parse.unquote(line.strip())
    kinds[m.split(' ')[0]]+=1
    if m.startswith('DONE'):
        done.add(m.split(' ')[1])
        if ' fails=0' not in m: fails.append(m)
    if m.startswith('RAN '): ran.add(m.split(' ')[2] if ' ' in m.split(' ')[2] else '')
    if m.startswith('ERR') or m.startswith('EXC'): fails.append(m)
print('beacons', dict(kinds))
print('pages with fails:', len(fails))
for f in fails[:20]: print(' ', f[:220])
"
echo "--- pages that never reached DONE"
grep -oE 'GET /r\?[^ ]*' /tmp/srv.log | sed 's|GET /r?||' | python3 -c "
import sys, urllib.parse, os, glob
done=set()
for line in sys.stdin:
    m=urllib.parse.unquote(line.strip())
    if m.startswith('DONE'): done.add(m.split(' ')[1])
for p in sorted(glob.glob('$PAGES/*.html')):
    b=os.path.basename(p)
    if b not in done: print(' no-done', b)
"
echo "--- asan artifacts"
ls -la "$OUT"/asan.* 2>/dev/null | head
pkill -f "http.server $PORT" 2>/dev/null
exit 0
