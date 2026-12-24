"""Tests for tools/fwscan.py — synthetic artifacts only, no console, no network."""

from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import fwscan  # noqa: E402  (path set above for cwd-independent runs)


def build_elf64() -> bytes:
    """Minimal ELF64 with .text + .shstrtab (no program headers)."""
    shstr = b"\x00.text\x00.shstrtab\x00"
    shoff = 0x40
    shentsize = 64
    str_off = shoff + 3 * shentsize
    data = bytearray(str_off + len(shstr) + 4)

    data[0:4] = b"\x7fELF"
    data[4] = 2            # 64-bit
    data[5] = 1            # little-endian
    data[6] = 1            # version
    data[7] = 0            # SysV ABI
    struct.pack_into(
        "<HHIQQQIHHHHHH", data, 16,
        2,        # ET_EXEC
        0x3E,     # x86-64
        1,
        0x401000, # entry
        0,        # phoff
        shoff,
        0,
        64,
        56,       # phentsize
        0,        # phnum
        64,
        3,        # shnum
        2,        # shstrndx
    )
    # section 0: null
    struct.pack_into("<IIQQQQIIQQ", data, shoff, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    # section 1: .text
    struct.pack_into("<IIQQQQIIQQ", data, shoff + 64,
                     1, 1, 6, 0x401000, str_off + len(shstr), 4, 0, 0, 16, 0)
    # section 2: .shstrtab
    struct.pack_into("<IIQQQQIIQQ", data, shoff + 128,
                     7, 3, 0, 0, str_off, len(shstr), 0, 0, 1, 0)
    data[str_off:str_off + len(shstr)] = shstr
    return bytes(data)


def build_pup(entries, extra: int = 0) -> bytes:
    header = bytearray(0x20)
    struct.pack_into("<H", header, 0x18, len(entries))
    table = b"".join(struct.pack("<IIQQQ", *entry) for entry in entries)
    body = b"\xaa" * extra
    return bytes(header) + table + body


class TestPrimitives(unittest.TestCase):
    def test_sha256_matches_hashlib(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.bin"
            path.write_bytes(b"abc")
            self.assertEqual(fwscan.digest_file(path),
                             hashlib.sha256(b"abc").hexdigest())

    def test_entropy_bounds(self):
        self.assertEqual(fwscan.shannon_entropy(b"\x00" * 1024), 0.0)
        self.assertAlmostEqual(fwscan.shannon_entropy(bytes(range(256))), 8.0, places=6)

    def test_format_identification(self):
        cases = {
            b"\x7fELF" + b"\x00" * 60: "ELF",
            b"PK\x03\x04" + b"\x00" * 60: "ZIP",
            b"\x1f\x8b\x08\x00" + b"\x00" * 60: "gzip",
            b"MZ" + b"\x00" * 62: "PE",
            b"SLB2" + b"\x00" * 60: "SLB2",
        }
        for blob, expected in cases.items():
            self.assertEqual(fwscan.identify_format(blob, Path("x"))["format"], expected)

    def test_component_hints(self):
        self.assertEqual(fwscan.component_hint("5_kernel.bin"), "kernel image candidate")
        self.assertEqual(fwscan.component_hint("12_version_name.xml"), "version metadata")
        self.assertEqual(fwscan.component_hint("nope.dat"), "unknown")


class TestElf(unittest.TestCase):
    def test_elf_header_and_sections(self):
        parsed = fwscan.parse_elf(build_elf64())
        self.assertEqual(parsed["bits"], 64)
        self.assertEqual(parsed["machine"], "x86-64")
        self.assertEqual(parsed["type"], "EXEC")
        self.assertEqual(parsed["entry"], 0x401000)
        self.assertEqual([s["name"] for s in parsed["sections"]], ["", ".text", ".shstrtab"])
        self.assertTrue(parsed["stripped"])
        self.assertFalse(parsed["has_dynsym"])
        self.assertEqual(parsed["wx_segments"], 0)

    def test_truncated_elf_raises_parse_error(self):
        with self.assertRaises(fwscan.ParseError):
            fwscan.parse_elf(b"\x7fELF\x02\x01\x01")

    def test_inspect_survives_bad_elf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.elf"
            path.write_bytes(b"\x7fELF" + b"\x00" * 200)
            record = fwscan.inspect_path(path)
            self.assertEqual(record["status"], "analyzed")
            self.assertIsNone(record["elf"])
            self.assertIn("elf_error", record)


class TestPup(unittest.TestCase):
    def test_pup_table(self):
        blob = build_pup([
            (0x00100000, 0, 0x60, 4, 8),
            (0x00200000, 0, 0x64, 4, 4),
        ], extra=8)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.pup"
            path.write_bytes(blob)
            parsed = fwscan.parse_pup(path, len(blob))
            self.assertEqual(parsed["segment_count"], 2)
            self.assertEqual(parsed["segments"][0]["id"], 1)
            self.assertEqual(parsed["segments"][0]["ratio"], 2.0)
            self.assertEqual(parsed["warnings"], [])

    def test_pup_eof_warning(self):
        blob = build_pup([(0, 0, 0x60, 0x1000, 0x2000)], extra=4)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "y.pup"
            path.write_bytes(blob)
            parsed = fwscan.parse_pup(path, len(blob))
            self.assertTrue(parsed["warnings"])

    def test_implausible_count_rejected(self):
        blob = bytearray(0x40)
        struct.pack_into("<H", blob, 0x18, 999)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "z.pup"
            path.write_bytes(bytes(blob))
            with self.assertRaises(fwscan.ParseError):
                fwscan.parse_pup(path, len(blob))

    def test_valid_pup_is_labelled_after_table_validation(self):
        blob = build_pup([(0, 0, 0x60, 4, 8)], extra=4)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ok.dec"
            path.write_bytes(blob)
            record = fwscan.inspect_path(path)
            self.assertEqual(record["format"], "PUP container (repo-derived layout)")
            self.assertEqual(record["class"], "container-with-validating-segment-table")

    def test_non_pup_dec_gets_structured_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake.dec"
            path.write_bytes(b"\x00" * 64)
            record = fwscan.inspect_path(path)
            self.assertIsNone(record["pup_layout"])
            self.assertIn("pup_error", record)


class TestInventoryAndCompare(unittest.TestCase):
    def test_inventory_sorted_and_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            (root / "b.bin").write_bytes(b"\x7fELF" + b"\x00" * 60)
            (root / "a.txt").write_text("hello", encoding="utf-8")
            (root / "sub" / "c.bin").write_bytes(b"\x00" * 1024)
            manifest = fwscan.inventory(root)
            self.assertEqual(manifest["file_count"], 3)
            self.assertEqual([f["path"] for f in manifest["files"]],
                             ["a.txt", "b.bin", "sub/c.bin"])
            self.assertEqual(manifest["by_format"]["ELF"], 1)
            self.assertEqual(manifest["by_class"]["zero-filled (heuristic)"], 1)

    def test_inventory_shallow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            (root / "a.txt").write_text("x", encoding="utf-8")
            (root / "sub" / "b.txt").write_text("y", encoding="utf-8")
            self.assertEqual(fwscan.inventory(root, recursive=False)["file_count"], 1)

    def test_missing_path_is_unavailable(self):
        record = fwscan.inspect_path(Path("/nonexistent/fwscan-test.bin"))
        self.assertEqual(record["status"], "unavailable")
        self.assertIn("error", record)

    def test_compare_detects_added_removed_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keep.bin").write_bytes(b"same")
            (root / "change.bin").write_bytes(b"old")
            (root / "gone.bin").write_bytes(b"bye")
            before = fwscan.inventory(root)
            (root / "change.bin").write_bytes(b"new")
            (root / "gone.bin").unlink()
            (root / "added.bin").write_bytes(b"hi")
            after = fwscan.inventory(root)
            diff = fwscan.compare_manifests(before, after)
            self.assertEqual(diff["added"], ["added.bin"])
            self.assertEqual(diff["removed"], ["gone.bin"])
            self.assertEqual([c["path"] for c in diff["changed"]], ["change.bin"])
            self.assertEqual(diff["unchanged"], 1)
            self.assertEqual(diff["summary"]["changed"], 1)

    def test_compare_manifest_json_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.bin").write_bytes(b"abc")
            manifest = fwscan.inventory(root)
            restored = json.loads(json.dumps(manifest, indent=2, sort_keys=True))
            self.assertEqual(fwscan.compare_manifests(manifest, restored)["summary"],
                             {"added": 0, "removed": 0, "changed": 0, "unchanged": 1})


if __name__ == "__main__":
    unittest.main(verbosity=2)
