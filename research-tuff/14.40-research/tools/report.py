#!/usr/bin/env python3
"""Turn a beacon JSONL file into a readable report.

    python tools/report.py                       # newest results/beacons-*.jsonl
    python tools/report.py results/beacons-....jsonl
    python tools/report.py --all                 # every log, one report each

Writes results/report-<stamp>.md next to the log and prints a short summary.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def load(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def expand(entries: list[dict]) -> list[dict]:
    """Flatten batch envelopes so each observation is one row."""
    rows = []
    for e in entries:
        data = e.get("data")
        if e.get("event") == "batch" and isinstance(data, list):
            rows.extend(d for d in data if isinstance(d, dict))
        else:
            rows.append(e)
    return rows


def render(path: Path, entries: list[dict]) -> tuple[str, dict]:
    rows = expand(entries)
    probes: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        probes[r.get("probe") or "?"].append(r)

    firmware = "unknown"
    lines = [f"# Beacon report - {path.name}", ""]
    md = lines.append

    md(f"Source log: `{path}`  ")
    md(f"Raw entries: {len(entries)}  ")
    md(f"Expanded observations: {len(rows)}")
    md("")

    for probe, items in probes.items():
        for it in items:
            ua = it.get("ua") or ""
            if "PlayStation 5/" in ua:
                try:
                    firmware = ua.split("PlayStation 5/")[1].split(")")[0].split(";")[0].strip()
                except IndexError:
                    pass

        md(f"## {probe}")
        md("")
        md("| event | value |")
        md("|---|---|")
        for it in items:
            event = str(it.get("event") or "?")
            data = it.get("data")
            if it.get("body"):
                value = str(it["body"])[:200]
            elif isinstance(data, dict):
                parts = []
                for k, v in data.items():
                    if k in ("t", "probe", "event"):
                        continue
                    parts.append(f"{k}={v}")
                value = ", ".join(parts)
            elif data is None:
                value = ""
            else:
                value = str(data)
            md(f"| `{event}` | {value.replace('|', '/')[:400]} |")
        md("")

    # Interpretations that are safe to make from a beacon alone.
    md("## Observed facts")
    md("")
    sig = {}
    for r in rows:
        ev = r.get("event") or ""
        d = r.get("data")
        if isinstance(d, dict):
            sig[ev] = d

    if "witness" in sig:
        w = sig["witness"]
        md(f"- bitmaprenderer outer: getterCalls={w.get('getterCalls')}, "
           f"innerCreated={w.get('innerCreated')}, outerCreated={w.get('outerCreated')}, "
           f"sameObject={w.get('sameObject')}")
    if "control" in sig:
        c = sig["control"]
        md(f"- 2d outer control: getterCalls={c.get('getterCalls')}, "
           f"innerCreated={c.get('innerCreated')}, outerCreated={c.get('outerCreated')}, "
           f"sameObject={c.get('sameObject')}")
    checks = [r for r in rows if r.get("event") == "check"]
    if checks:
        passed = sum(1 for r in checks if (r.get("data") or {}).get("pass"))
        md(f"- compat checks: {passed}/{len(checks)} passed")
    census = [r for r in rows if r.get("event") == "census"]
    if census:
        hits = [r for r in census if (r.get("data") or {}).get("hit")]
        md(f"- reentry census: {len(hits)}/{len(census)} entry points evaluated getters")
        for r in hits:
            md(f"  - {(r.get('data') or {}).get('label')}")
    if "done" in sig:
        md(f"- probe run completed: {sig['done']}")
    if not any(k in sig for k in ("witness", "control", "check", "census", "done")):
        md("- no recognised probe events; the page may not have finished loading")

    md("")
    md("## What this does not prove")
    md("")
    md("- No memory-safety conclusion follows from any row above.")
    md("- A getter hit or a replaced context is behaviour, not a use-after-free proof.")
    md("- Absence of an event can mean the step was skipped, not that it failed safely.")
    md("")

    return "\n".join(lines), {"firmware": firmware, "probes": list(probes), "rows": len(rows)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", type=Path)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)

    if args.all:
        paths = sorted(RESULTS.glob("beacons-*.jsonl"))
    elif args.log:
        paths = [args.log]
    else:
        paths = sorted(RESULTS.glob("beacons-*.jsonl"))[-1:]
    if not paths:
        print("no beacon logs in", RESULTS)
        return 1

    for path in paths:
        entries = load(path)
        if not entries:
            print(f"empty: {path}")
            continue
        text, meta = render(path, entries)
        out = path.with_name("report-" + path.stem.replace("beacons-", "") + ".md")
        out.write_text(text, encoding="utf-8")
        print(f"{path.name}: {meta['rows']} observations, probes={meta['probes']} -> {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
