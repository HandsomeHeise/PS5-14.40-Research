#!/usr/bin/env python3
"""
Turn upstream WebKit regression tests into a console-runnable corpus.

Every memory-safety fix in WebKit lands with a LayoutTest. If a firmware
predates the fix, that test crashes the renderer. So the cheapest way to find
an unpatched bug on an unknown firmware is to replay the corpus.

Reads the patches already fetched into webkit-notes/patches/, extracts every
added LayoutTests/**/*.html that is self-contained, and writes them under
exploit/host/document/en/ps5/corpus/ with a manifest the runner page reads.

Excluded on purpose:
  imported/w3c/**     -- huge re-imports, mostly feature tests, not crash tests
  tests > 200 KB
  tests referencing external scripts/resources this tree does not serve

Usage:
    python tools/make_corpus.py
    python tools/make_site.py
"""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCHES = ROOT.parent / "webkit-notes" / "patches"
OUT = ROOT / "exploit" / "host" / "document" / "en" / "ps5" / "corpus"

MAX_BYTES = 200_000


def added_files(patch_text):
    """Yield (path, content) for files added by this patch."""
    lines = patch_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("+++ b/"):
            path = line[6:].strip()
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith("diff --git "):
                if lines[i].startswith("+"):
                    body.append(lines[i][1:])
                i += 1
            yield path, "\n".join(body)
            continue
        i += 1


def subject(patch_text):
    m = re.search(r"^Subject: \[PATCH\] (.*)$", patch_text, re.M)
    if not m:
        return ""
    first = m.group(1).strip()
    nxt = patch_text[m.end():].lstrip("\n").split("\n", 1)
    if nxt and nxt[0] and not nxt[0].startswith(("http", "rdar", "Reviewed", "---")):
        first += " " + nxt[0].strip()
    return re.sub(r"\s+", " ", first)[:160]


def main():
    if not PATCHES.is_dir():
        print("no patches at %s -- fetch them first" % PATCHES)
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.html"):
        old.unlink()

    manifest = []
    skipped = {"w3c": 0, "big": 0, "external": 0, "empty": 0}

    for patch in sorted(PATCHES.glob("*.patch")):
        text = patch.read_text(errors="replace")
        subj = subject(text)
        for path, content in added_files(text):
            if not path.startswith("LayoutTests/") or not path.endswith(".html"):
                continue
            if "imported/w3c" in path:
                skipped["w3c"] += 1
                continue
            if not content.strip():
                skipped["empty"] += 1
                continue
            if len(content) > MAX_BYTES:
                skipped["big"] += 1
                continue
            if re.search(r'<script[^>]+src=|@import|<link[^>]+stylesheet', content, re.I):
                skipped["external"] += 1
                continue

            idx = len(manifest)
            name = "%02d-%s" % (idx, re.sub(r"[^a-z0-9]+", "-", path.split("/")[-1][:-5].lower())[:44])
            (OUT / (name + ".html")).write_text(content, encoding="utf-8")
            manifest.append({
                "i": idx,
                "file": name + ".html",
                "test": path,
                "commit": patch.stem,
                "subject": subj,
            })

    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")

    print("corpus: %d tests" % len(manifest))
    print("skipped: %s" % skipped)
    crashy = [m for m in manifest if "crash" in m["test"].lower()]
    print("crash-named: %d" % len(crashy))
    for m in crashy[:12]:
        print("  %s  %s" % (m["file"], m["test"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
