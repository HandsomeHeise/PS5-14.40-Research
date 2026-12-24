#!/usr/bin/env python3
"""
Assemble the tree that exploit/host/host.py serves.

host.py serves from exploit/host/, and main.js loads its modules relative to
/document/en/ps5/. Nothing in the repository lays that tree out, so this script
mirrors exploit/ into it:

    exploit/host/document/en/ps5/index.html        <- chain entry
    exploit/host/document/en/ps5/fp.html           <- fingerprint entry
    exploit/host/document/en/ps5/src/*.js          <- chain sources
    exploit/host/document/en/ps5/src/firmware/...  <- firmware files

Re-run after editing anything under exploit/. It deletes and rewrites
document/en/ps5/src/, so never edit the mirror by hand.

Usage:
    python tools/make_site.py
    python exploit/host/host.py --port 443 --dns
"""

import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "exploit"
DEST = SRC / "host" / "document" / "en" / "ps5"

COPY_FILES = ["core.js", "main.js", "userland.js"]
COPY_DIRS = ["webkit", "native", "firmware", "poc"]
PROBE_FILES = [
    "phase13_webkit/p446-fontface-uaf.js",
    "phase13_webkit/p447-fontface-faithful.js",
]
PROBE_HTML = [
    ("phase13_webkit/p563-fontface-reclaim-leak.html", "p563.html"),
    ("phase13_webkit/p590-two-uaf-test.html", "p590.html"),
    ("phase13_webkit/p593-canvas-uaf-repro.html", "p593.html"),
    ("phase13_webkit/p833-28905-sparse-source-rearm.html", "p833.html"),
    ("phase13_webkit/p834-28905-dense-inmap-observer.html", "p834.html"),
    ("phase23_info_leak/p832_apng_malformed_decoder.html", "p832.html"),
    ("phase13_webkit/p835-readiness-gate.html", "p835.html"),
]

INDEX = """<!doctype html>
<meta charset="utf-8">
<title>ps5 14.40</title>
<style>body{background:#111;color:#ccc;font:14px/1.8 monospace;padding:24px}
a{color:#6cf;text-decoration:none;display:block;padding:6px 0}</style>
<h3>14.40 probe kit</h3>
<a href="fp.html">1. fingerprint (done)</a>
<a href="probes/p563.html">2. FontFace reclaim test (done - clean)</a>
<a href="uaf.html">2b. upstream regression variants</a>
<a href="src/poc/p563i.html">2c. instrumented reclaim test (done - getter fired, clean)</a>
<a href="src/poc/fontload.html">2d. font-load baseline (done - fonts load fine)</a>
<a href="probes/p590.html">2e. two-UAF trigger (done - UAF1-NOHIT)</a>
<a href="probes/p593.html">2f. Canvas UAF CVE-2026-43720 (done - patched)</a>
<a href="probes/p833.html">5. CVE-2026-28905 sparse-source re-arm -- RUN THIS</a>
<a href="probes/p834.html">5b. CVE-2026-28905 dense-source in-map observer -- RUN THIS AFTER 5</a>
<a href="probes/p832.html">6. malformed APNG decoder (p832) -- RUN THIS</a>
<a href="probes/p835.html">7. readiness gate (p835) -- SCORECARD</a>
<a href="src/poc/p332.html">4. bug 331938: select text-transform UAF (done - uninformative)</a>
<a href="chain.html">3. chain / ARW stage (blocked)</a>
<p>4 is the first candidate from the post-branch fix sweep.</p>
"""

CHAIN = """<!doctype html>
<meta charset="utf-8">
<title>ps5</title>
<style>body{background:#111;color:#ccc;font:12px/1.4 monospace}pre{white-space:pre-wrap}</style>
<pre id="console">chain entry</pre>
<script src="src/main.js"></script>
"""

FP = """<!doctype html>
<meta charset="utf-8">
<title>fp</title>
<pre id="out">no js</pre>
<script>
// Thin wrapper so the fingerprint probe can be opened from the guide entry.
location.replace('src/poc/fingerprint.html');
</script>
"""

UAF = """<!doctype html>
<meta charset="utf-8">
<title>uaf</title>
<style>body{background:#111;color:#ccc;font:13px/1.5 monospace}
button{font:inherit;padding:6px 14px;margin:4px}</style>
<pre id="out">renderer-only UAF existence test. no chain, no native, no kernel.</pre>
<button onclick="run('p446')">p446 upstream</button>
<button onclick="run('p447')">p447 faithful</button>
<script>
// Each probe is the upstream WebKit regression test, not an exploit. A
// vulnerable engine kills this renderer; a patched one survives.
function run(name) {
  var out = document.getElementById('out');
  out.textContent = name + ' fired -- if the page dies, the bug is present';
  var s = document.createElement('script');
  s.src = 'probes/' + name + '.js?' + Date.now();
  document.head.appendChild(s);
}
</script>
"""

STUB = """<!doctype html>
<meta charset="utf-8">
<title>moved</title>
<script>location.replace('/document/en/ps5/');</script>
"""


def main():
    if not (SRC / "main.js").is_file():
        print("cannot find exploit/main.js under %s" % SRC, file=sys.stderr)
        return 1

    src_dest = DEST / "src"
    if src_dest.exists():
        shutil.rmtree(src_dest)
    src_dest.mkdir(parents=True)

    for name in COPY_FILES:
        shutil.copy2(SRC / name, src_dest / name)
    for name in COPY_DIRS:
        shutil.copytree(SRC / name, src_dest / name)

    (DEST / "index.html").write_text(INDEX, encoding="utf-8")
    (DEST / "chain.html").write_text(CHAIN, encoding="utf-8")
    (DEST / "fp.html").write_text(FP, encoding="utf-8")
    (DEST / "uaf.html").write_text(UAF, encoding="utf-8")

    probe_dest = DEST / "probes"
    if probe_dest.exists():
        shutil.rmtree(probe_dest)
    probe_dest.mkdir(parents=True)
    copied = 0
    for rel in PROBE_FILES:
        source = ROOT / "probes" / rel
        if not source.is_file():
            print("  skip (not in checkout): probes/%s" % rel)
            continue
        shutil.copy2(source, probe_dest / source.name)
        copied += 1

    # A real font for the url()-based trigger. Without it the only src form the
    # font probes use is local(), which may simply not resolve in this WebView.
    font_src = pathlib.Path("/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf")
    if font_src.is_file():
        shutil.copy2(font_src, src_dest / "poc" / "font.otf")
        print("  font:        %s (%d bytes)" % (font_src.name, font_src.stat().st_size))
    else:
        print("  WARNING: %s missing -- url() font tests will 404" % font_src)

    for rel, dest_name in PROBE_HTML:
        source = ROOT / "probes" / rel
        if not source.is_file():
            print("  skip (not in checkout): probes/%s" % rel)
            continue
        shutil.copy2(source, probe_dest / dest_name)
        # The guide re-opens the last URL it visited. Leave a redirect at the
        # old top-level path so a console stuck on a finished probe lands back
        # on the menu instead of a dead page.
        (DEST / dest_name).write_text(STUB, encoding="utf-8")
        print("  probe:       /document/en/ps5/probes/%s" % dest_name)

    total = sum(1 for _ in src_dest.rglob("*") if _.is_file())
    print("site assembled: %s" % DEST)
    print("  src files: %d" % total)
    print("  probes:      %d" % copied)
    print("  chain:       /document/en/ps5/chain.html")
    print("  fingerprint: /document/en/ps5/fp.html")
    print("  uaf test:    /document/en/ps5/uaf.html")
    print("  firmware:    %s" % ", ".join(sorted(p.stem for p in (src_dest / "firmware" / "offsets").glob("*.js"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
