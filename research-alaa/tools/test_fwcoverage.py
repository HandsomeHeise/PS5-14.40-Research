#!/usr/bin/env python3
"""Tests for tools/fwcoverage.py. No console, no network, no real artifacts."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fwcoverage  # noqa: E402

OFFSETS_CALIBRATED = """const OFFSETS = {
  firmware: '14.10',
  calibrated: true,
  wk_client_ap: 0x324db28,
  wk_pivot: 0x2ab821e,
};
"""
OFFSETS_UNCALIBRATED = """// UNCALIBRATED SCAFFOLD
// To fill this in, copy the 14.10 numbers and set calibrated: true.
/* A block comment saying calibrated: true must not count either. */
const OFFSETS = {
  firmware: '14.40',
  calibrated: false,
  wk_client_ap: null,
  wk_pivot: null,
};
"""
INDEX = """<h3>kit</h3>
<a href="fp.html">1. fingerprint</a>
<a href="probes/p900.html">2. probe</a>
"""


def build_tree(root: Path) -> None:
    (root / "exploit/firmware/offsets").mkdir(parents=True)
    (root / "exploit/firmware/calibration").mkdir(parents=True)
    (root / "exploit/firmware/offsets/14.10.js").write_text(OFFSETS_CALIBRATED)
    (root / "exploit/firmware/offsets/14.40.js").write_text(OFFSETS_UNCALIBRATED)
    (root / "exploit/firmware/calibration/14.40.js").write_text(OFFSETS_UNCALIBRATED)
    (root / "probes/phase99").mkdir(parents=True)
    (root / "probes/phase99/p900.html").write_text("<html></html>")
    (root / "probes/top.lua").write_text("-- x")
    site = root / "exploit/host/document/en/ps5"
    site.mkdir(parents=True)
    (site / "index.html").write_text(INDEX)
    (site / "fp.html").write_text("<html>fp</html>")
    (root / "exploit/host/logs").mkdir(parents=True)
    (root / "exploit/host/logs/beacons_20261212_101500.log").write_text(
        "[10:15:00] P593%3Asame%3DSAME\n[10:15:01] FW=14.40\n"
    )
    (root / "exploit/host/logs/beacons_20261212_110000.log").write_text("[11:00:00] P900-OK\n")


class BuildReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        build_tree(self.root)
        self.report = fwcoverage.build_report(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_calibration_flags_are_read_from_files(self):
        by_fw = {r["firmware"]: r for r in self.report["offsets"]}
        self.assertTrue(by_fw["14.10"]["calibrated"])
        self.assertFalse(by_fw["14.40"]["calibrated"])

    def test_comment_text_cannot_set_calibrated_flag(self):
        # Regression: the real 14.40 header says "set calibrated: true" in prose.
        rec = next(r for r in self.report["offsets"] if r["firmware"] == "14.40")
        self.assertFalse(rec["calibrated"])
        self.assertFalse(self.report["coverage"]["14.40"]["offsets_calibrated"])

    def test_uncalibrated_entries_are_counted(self):
        rec = next(r for r in self.report["offsets"] if r["firmware"] == "14.40")
        self.assertEqual(rec["entries_null"], 2)
        self.assertTrue(rec["says_uncalibrated"])

    def test_coverage_marks_14_40_uncalibrated(self):
        cov = self.report["coverage"]["14.40"]
        self.assertTrue(cov["offsets_present"])
        self.assertFalse(cov["offsets_calibrated"])
        self.assertFalse(cov["calibration_declared_calibrated"])

    def test_missing_served_file_is_reported(self):
        self.assertEqual(self.report["served"]["missing"], ["probes/p900.html"])
        existing = next(e for e in self.report["served"]["entries"] if e["href"] == "fp.html")
        self.assertTrue(existing["exists"])

    def test_probe_inventory_counts_extensions_and_groups(self):
        probes = self.report["probes"]
        self.assertEqual(probes["total"], 2)
        self.assertEqual(probes["by_extension"], {".html": 1, ".lua": 1})
        self.assertEqual(probes["by_group"], {"(root)": 1, "phase99": 1})

    def test_percent_encoded_markers_are_decoded(self):
        self.assertIn("P593", self.report["markers"])
        self.assertIn("beacons_20261212_101500.log", self.report["markers"]["P593"])

    def test_only_fingerprint_logs_are_firmware_tagged(self):
        self.assertEqual(self.report["provenance"]["firmware_tagged_logs"], 1)
        self.assertEqual(self.report["provenance"]["unattributed_logs"], 1)
        self.assertEqual(self.report["logs_by_firmware"], {"14.40": ["beacons_20261212_101500.log"]})
        for cov in self.report["coverage"].values():
            self.assertIsNone(cov["console_log_probes"])

    def test_report_is_json_serialisable(self):
        json.dumps(self.report)


class CliTests(unittest.TestCase):
    def test_json_mode_emits_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_tree(root)
            import io
            from contextlib import redirect_stdout
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = fwcoverage.main(["--root", str(root), "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(buf.getvalue())["tool"], "fwcoverage")

    def test_missing_root_exits_2(self):
        code = fwcoverage.main(["--root", "/nonexistent/fwcover-root"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
