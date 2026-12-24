#!/usr/bin/env python3
"""
Compute the WebKit chain readiness score from beacon evidence.

The score is never an opinion: it is the sum of the weights of the ladder
stages that a beacon explicitly marked PASS. Stages that are blocked behind a
failed precondition are reported as BLOCKED, stages no page can observe are
UNMEASURED, and neither counts as zero or as pass.

Usage:
    python3 tools/readiness.py                         # newest beacons_*.log
    python3 tools/readiness.py exploit/host/logs/beacons_20261212_092136.log
    python3 tools/readiness.py --all                   # every log, newest first

Weights are the same table documented in
probes/phase13_webkit/p835-readiness-gate.html.
"""

import argparse
import glob
import os
import pathlib
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "exploit" / "host" / "logs"

LADDER = [
    ("0", "renderer entry primitive", 25),
    ("1", "JIT/OSR state established", 10),
    ("2", "JS-visible renderer read", 20),
    ("3", "info leak / module base", 15),
    ("4", "module / write aiming", 10),
    ("5", "kernel read", 10),
    ("6", "kernel R/W + escape", 10),
]
WEIGHT = {sid: w for sid, _, w in LADDER}
NAME = {sid: n for sid, n, _ in LADDER}

STAGE_RE = "GATE-STAGE"


def decode(line):
    """Beacon lines are percent-encoded; decode the tag part only."""
    try:
        return urllib.parse.unquote(line)
    except Exception:
        return line


def parse_stage(text):
    """
    'GATE-STAGE 0 entry-primitive w=25 status=PASS evidence=...' -> dict
    Returns None when the line does not describe a stage.
    """
    if STAGE_RE not in text:
        return None
    body = text.split(STAGE_RE, 1)[1].strip()
    parts = body.split()
    if not parts:
        return None
    out = {"id": parts[0], "status": None, "evidence": "", "reason": ""}
    for p in parts[1:]:
        if p.startswith("status="):
            out["status"] = p.split("=", 1)[1].upper()
        elif p.startswith("evidence="):
            out["evidence"] = p.split("=", 1)[1]
        elif p.startswith("reason="):
            out["reason"] = " ".join(parts[parts.index(p):][1:])
    return out


def read_stages(path):
    stages, verdicts, totals = {}, {}, []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            text = decode(line)
            st = parse_stage(text)
            if st and st["status"]:
                stages[st["id"]] = st
                continue
            for tag in ("B-VERDICT", "C-VERDICT", "D-VERDICT", "A-FEAT", "GATE-TOTAL"):
                if tag in text:
                    verdicts[tag] = text.split(tag, 1)[1].strip()
    return stages, verdicts


def render(path, stages, verdicts):
    print("log: %s" % path)
    if not stages:
        print("  no p835 GATE-STAGE beacons in this log — nothing measured.")
        return None
    score = 0
    measured = 0
    print("  %-3s %-32s %-8s %4s  %s" % ("id", "stage", "status", "w", "evidence / reason"))
    for sid, name, weight in LADDER:
        st = stages.get(sid)
        if st is None:
            print("  %-3s %-32s %-8s %4d  %s" % (sid, name, "MISSING", weight, "stage not emitted"))
            continue
        status = st["status"]
        if status == "PASS":
            score += weight
        if status in ("PASS", "FAIL"):
            measured += 1
        note = st["evidence"] or st["reason"] or ""
        print("  %-3s %-32s %-8s %4d  %s" % (sid, name, status, weight, note))
    print("  " + "-" * 72)
    print("  readiness: %d/100  (stages measured: %d/7)" % (score, measured))
    if verdicts:
        print("  raw verdicts:")
        for k in ("A-FEAT", "B-VERDICT", "C-VERDICT", "D-VERDICT"):
            if k in verdicts:
                print("    %-10s %s" % (k, verdicts[k][:110]))
    if score < 100:
        print("  note: BLOCKED/UNMEASURED stages are not failures of the probe;")
        print("        they need a live entry primitive, which is what is missing.")
    return score


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", nargs="?", help="beacon log to parse (default: newest)")
    ap.add_argument("--all", action="store_true", help="parse every beacon log, newest first")
    args = ap.parse_args()

    if args.log:
        paths = [args.log]
    else:
        paths = sorted(glob.glob(str(LOG_DIR / "beacons_*.log")), reverse=True)
        if not paths:
            print("no beacon logs under %s" % LOG_DIR, file=sys.stderr)
            return 2
        paths = paths if args.all else paths[:1]

    any_stage = False
    for p in paths:
        stages, verdicts = read_stages(p)
        if render(p, stages, verdicts) is not None:
            any_stage = True
        print()
    if not any_stage:
        print("No log contains a p835 gate run yet. Open guide entry 7 on the")
        print("console, then re-run this tool.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
