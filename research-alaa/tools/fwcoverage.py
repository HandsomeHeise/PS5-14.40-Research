#!/usr/bin/env python3
"""Read-only firmware coverage audit for the PS5 research tree.

Answers three questions from files, never from prose:

1. Which firmware versions have *calibrated* exploit artifacts?
2. Which probe pages are served, and do the served files exist?
3. Which probe markers actually appear in captured beacon logs?

The important audit constraint: beacon logs do not record the console
firmware.  This tool therefore never attributes a log to a firmware.  It
reports the logs as evidence whose firmware provenance must come from the run
record, and it makes that gap explicit in ``provenance``.

Usage:
    python3 tools/fwcoverage.py                 # human table
    python3 tools/fwcoverage.py --json          # machine-readable
    python3 tools/fwcoverage.py --root /path    # audit another checkout
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote

TOOL_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[1]

# Files that carry a machine-readable calibration flag.
OFFSET_DIR = Path("exploit/firmware/offsets")
CALIB_DIR = Path("exploit/firmware/calibration")
PROBE_DIR = Path("probes")
SITE_INDEX = Path("exploit/host/document/en/ps5/index.html")
LOG_DIR = Path("exploit/host/logs")

FIRMWARE_FIELD = re.compile(r"""firmware\s*:\s*['"]([0-9]+\.[0-9]+)['"]""")
CALIBRATED_FIELD = re.compile(r"""calibrated\s*:\s*(true|false)\b""")
NULL_FIELD = re.compile(r"""^\s*[A-Za-z_][A-Za-z0-9_]*\s*:\s*null\s*,?\s*$""", re.M)
HEX_FIELD = re.compile(r"""^\s*[A-Za-z_][A-Za-z0-9_]*\s*:\s*0x[0-9a-fA-F]+\s*,?\s*$""", re.M)
ANCHOR = re.compile(r"""<a\s+href="([^"]+)"[^>]*>(.*?)</a>""", re.S)
MARKER = re.compile(r"""\b(P\d{3}[A-Z]?|GATE-STAGE|FW=\d+\.\d+|WEBKIT=[\d.]+)\b""")
TAG = re.compile(r"\[(\d{2}:\d{2}:\d{2})\]")
LOG_DATE = re.compile(r"beacons_(\d{8})_\d{6}\.log$")


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def strip_js_comments(text: str) -> str:
    """Drop /* */ and // comments so prose cannot satisfy a field regex.

    The 14.40 offsets header literally contains the sentence "set
    calibrated: true", which is an instruction, not the field value.
    """
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def parse_calibration_file(path: Path) -> dict:
    """Extract the declared firmware and calibrated flag from an offsets file."""
    raw = read_text(path)
    text = strip_js_comments(raw)
    fw = FIRMWARE_FIELD.search(text)
    flag = CALIBRATED_FIELD.search(text)
    record = {
        "file": path.name,
        "firmware": fw.group(1) if fw else None,
        "calibrated": (flag.group(1) == "true") if flag else None,
        "entries_null": len(NULL_FIELD.findall(text)),
        "entries_hex": len(HEX_FIELD.findall(text)),
        "says_uncalibrated": "UNCALIBRATED" in raw.upper(),
    }
    # A filename/firmware mismatch would silently mis-key offsets.
    stem = path.stem
    record["filename_matches_field"] = (record["firmware"] == stem) if record["firmware"] else None
    return record


def parse_served(root: Path) -> dict:
    """Guide entries and whether each target exists on disk."""
    index = root / SITE_INDEX
    if not index.is_file():
        return {"index": rel(root, index), "present": False, "entries": [], "missing": []}
    base = index.parent
    entries = []
    for href, label in ANCHOR.findall(read_text(index)):
        target = (base / href).resolve()
        inside = target.is_relative_to(base.resolve())
        exists = inside and target.is_file()
        entries.append({
            "href": href,
            "label": re.sub(r"<[^>]+>", "", label).strip(),
            "target": rel(root, target) if inside else href,
            "exists": exists,
            "bytes": target.stat().st_size if exists else 0,
            "inside_site": inside,
        })
    return {
        "index": rel(root, index),
        "present": True,
        "entries": entries,
        "missing": [e["href"] for e in entries if not e["exists"]],
    }


def parse_log(path: Path) -> dict:
    """Decode one beacon log. Never guesses a firmware for it."""
    text = read_text(path)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    decoded = unquote(text)
    markers = sorted(set(MARKER.findall(decoded)))
    firmware = sorted({m.split("=", 1)[1] for m in markers if m.startswith("FW=")})
    times = TAG.findall(decoded)
    date = LOG_DATE.search(path.name)
    return {
        "file": path.name,
        "date": date.group(1) if date else None,
        "lines": len(lines),
        "first_time": times[0] if times else None,
        "last_time": times[-1] if times else None,
        "markers": markers,
        "firmware": firmware,
        "declares_firmware": bool(firmware),
    }


def inventory_probes(root: Path) -> dict:
    """Count probe artifacts by extension and phase directory."""
    base = root / PROBE_DIR
    if not base.is_dir():
        return {"present": False, "total": 0, "by_extension": {}, "by_group": {}}
    by_ext: dict[str, int] = {}
    by_group: dict[str, int] = {}
    total = 0
    for path in base.rglob("*"):
        if not path.is_file():
            continue
        total += 1
        by_ext[path.suffix.lower()] = by_ext.get(path.suffix.lower(), 0) + 1
        group = path.relative_to(base).parts[0] if len(path.relative_to(base).parts) > 1 else "(root)"
        by_group[group] = by_group.get(group, 0) + 1
    return {"present": True, "total": total, "by_extension": dict(sorted(by_ext.items())), "by_group": dict(sorted(by_group.items()))}


def build_report(root: Path) -> dict:
    offsets = []
    for path in sorted((root / OFFSET_DIR).glob("*.js")):
        offsets.append(parse_calibration_file(path))
    calibration = []
    for path in sorted((root / CALIB_DIR).glob("*.js")):
        calibration.append(parse_calibration_file(path))

    served = parse_served(root)
    probes = inventory_probes(root)
    logs = [parse_log(p) for p in sorted((root / LOG_DIR).glob("beacons_*.log"))]

    versions = sorted({r["firmware"] for r in offsets + calibration if r["firmware"]})
    coverage = {}
    for fw in versions:
        off = next((r for r in offsets if r["firmware"] == fw), None)
        cal = next((r for r in calibration if r["firmware"] == fw), None)
        coverage[fw] = {
            "offsets_present": off is not None,
            "offsets_calibrated": bool(off and off["calibrated"]),
            "offsets_null_entries": off["entries_null"] if off else None,
            "calibration_present": cal is not None,
            "calibration_declared_calibrated": bool(cal and cal["calibrated"]),
            "console_log_probes": None,  # deliberately not attributed, see provenance
        }

    marker_logs: dict[str, list[str]] = {}
    for log in logs:
        for marker in log["markers"]:
            marker_logs.setdefault(marker, []).append(log["file"])

    logs_by_firmware: dict[str, list[str]] = {}
    for log in logs:
        for fw in log["firmware"]:
            logs_by_firmware.setdefault(fw, []).append(log["file"])

    return {
        "tool": "fwcoverage",
        "version": TOOL_VERSION,
        "root": str(root),
        "offsets_dir": rel(root, root / OFFSET_DIR),
        "offsets": offsets,
        "calibration": calibration,
        "coverage": coverage,
        "probes": probes,
        "served": served,
        "beacon_logs": logs,
        "markers": {k: sorted(set(v)) for k, v in sorted(marker_logs.items())},
        "logs_by_firmware": logs_by_firmware,
        "provenance": {
            "firmware_tagged_logs": sum(1 for log in logs if log["declares_firmware"]),
            "unattributed_logs": sum(1 for log in logs if not log["declares_firmware"]),
            "total_logs": len(logs),
            "note": (
                "A log identifies firmware only if its fingerprint beacon emitted "
                "FW=<version>. An unattributed log is evidence of a renderer run "
                "but not proof of which firmware produced it; cite the run record."
            ),
        },
    }


def render(report: dict) -> None:
    print("== calibration artifacts ==")
    for rec in report["offsets"]:
        print("  offsets      %-6s calibrated=%-5s hex=%-3d null=%-3d %s" % (
            rec["firmware"], rec["calibrated"], rec["entries_hex"], rec["entries_null"], rec["file"]))
    for rec in report["calibration"]:
        print("  calibration  %-6s calibrated=%-5s %s" % (rec["firmware"], rec["calibrated"], rec["file"]))

    print("\n== coverage by firmware ==")
    for fw, cov in report["coverage"].items():
        verdict = "calibrated" if cov["offsets_calibrated"] else "NOT calibrated"
        print("  %-6s %-14s null_entries=%s calibration=%s" % (
            fw, verdict, cov["offsets_null_entries"], cov["calibration_declared_calibrated"]))

    print("\n== probes ==")
    p = report["probes"]
    print("  total=%d  by_extension=%s" % (p["total"], p["by_extension"]))

    print("\n== served guide ==")
    s = report["served"]
    if not s["present"]:
        print("  index missing: %s" % s["index"])
    else:
        print("  entries=%d missing=%d" % (len(s["entries"]), len(s["missing"])))
        for href in s["missing"]:
            print("  MISSING  %s" % href)

    print("\n== beacon logs ==")
    for log in report["beacon_logs"]:
        print("  %-30s %-8s lines=%-4d fw=%-6s markers=%s" % (
            log["file"], log["date"], log["lines"],
            ",".join(log["firmware"]) or "?", ",".join(log["markers"][:6]) or "-"))
    print("  firmware-tagged logs: %d/%d (unattributed %d)" % (
        report["provenance"]["firmware_tagged_logs"], report["provenance"]["total_logs"],
        report["provenance"]["unattributed_logs"]))
    print("  note: %s" % report["provenance"]["note"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(ROOT), help="repository root (default: this tool's repo)")
    ap.add_argument("--json", action="store_true", help="emit the full report as JSON")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print("error: not a directory: %s" % root, file=sys.stderr)
        return 2

    report = build_report(root)
    if args.json:
        json.dump(report, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
    else:
        render(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
