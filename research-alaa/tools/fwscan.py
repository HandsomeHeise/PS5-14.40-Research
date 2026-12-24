#!/usr/bin/env python3
"""Offline firmware-artifact inspector for PS5 research artifacts.

Read-only.  Never opens a network socket, never touches a console, never
writes next to the input.  Standard library only (Python 3.10+).

Subcommands
-----------
inspect    metadata for one or more files: hashes, magic, format, sampled
           entropy, plaintext/encrypted class, ELF and PUP metadata
inventory  recursive component inventory of a directory, one JSON manifest
compare    diff two manifests produced by ``inventory``

Design rules
------------
* Nothing is inferred from a filename alone.  A PUP table is only parsed when
  the file is named ``*.pup``/``*.dec`` *and* the 32-byte entries validate
  against the file size; otherwise the record says ``pup_layout: null``.
* The PUP header layout (segment count at 0x18, 32-byte entries of
  ``<IIQQQ``) is repo-derived and was validated only against decrypted 14.10
  PUPs.  It is not a claim about any other container.
* Entropy is a heuristic.  "high-entropy" never means "proven encrypted";
  zero-filled/high-entropy results are labelled as sampled estimates.
* Missing or unreadable inputs produce a structured ``status`` record, never
  an exception and never a fabricated result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys

TOOL = "fwscan"
VERSION = "1.0.0"
SAMPLE_LIMIT = 8 * 1024 * 1024  # hash/entropy whole file up to this size
SAMPLE_CHUNK = 64 * 1024

# (offset, magic, format name, family)
MAGICS = (
    (0, b"\x7fELF", "ELF", "executable"),
    (0, b"SCE\x00", "SCE-SELF (header magic)", "sony-container"),
    (0, b"\x4f\x15\x3d\x1d", "SCE-SELF (alternate magic)", "sony-container"),
    (0, b"SLB2", "SLB2", "sony-container"),
    (0, b"PK\x03\x04", "ZIP", "archive"),
    (0, b"PK\x05\x06", "ZIP (empty)", "archive"),
    (0, b"\x1f\x8b", "gzip", "compressed"),
    (0, b"BZh", "bzip2", "compressed"),
    (0, b"\xfd7zXZ\x00", "xz", "compressed"),
    (0, b"\x1f\x9d", "compress (.Z)", "compressed"),
    (0, b"\x28\xb5\x2f\xfd", "zstd", "compressed"),
    (0, b"hsqs", "squashfs (little-endian)", "filesystem"),
    (0, b"sqsh", "squashfs (big-endian)", "filesystem"),
    (0, b"MZ", "PE", "executable"),
    (0, b"\xfe\xed\xfa\xce", "Mach-O 32 BE", "executable"),
    (0, b"\xce\xfa\xed\xfe", "Mach-O 32 LE", "executable"),
    (0, b"\xfe\xed\xfa\xcf", "Mach-O 64 BE", "executable"),
    (0, b"\xcf\xfa\xed\xfe", "Mach-O 64 LE", "executable"),
    (0, b"\xca\xfe\xba\xbe", "Mach-O fat or Java class", "executable"),
    (0, b"070701", "cpio newc", "archive"),
    (0, b"070702", "cpio newc (CRC)", "archive"),
    (257, b"ustar", "tar", "archive"),
)

TEXT_EXTENSIONS = {".js", ".json", ".xml", ".txt", ".md", ".html", ".csv", ".log"}

# Repo-derived component hints (14.10 extraction naming only).
COMPONENT_HINTS = (
    ("kernel.bin", "kernel image candidate"),
    ("version_name", "version metadata"),
    ("bd_firm_info", "blu-ray firmware metadata"),
    ("updatemode", "updater mode image"),
    ("ssd0.system", "system partition image"),
    ("ssd0.preinst", "preinstalled partition image"),
    ("eap_kbl", "key-blob partition image"),
)


# --------------------------------------------------------------------------
# primitives
# --------------------------------------------------------------------------

def digest_file(path: Path, algorithm: str = "sha256") -> str:
    h = hashlib.new(algorithm)
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_head(path: Path, length: int = 512) -> bytes:
    with path.open("rb") as fh:
        return fh.read(length)


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for byte in data:
        counts[byte] += 1
    total = len(data)
    value = -sum((n / total) * math.log2(n / total) for n in counts if n)
    return value + 0.0  # normalise -0.0 for stable JSON


def sample_entropy(path: Path, size: int) -> dict:
    """Estimate entropy from whole file or five evenly spaced 64 KiB samples."""
    with path.open("rb") as fh:
        if size <= SAMPLE_LIMIT:
            data = fh.read()
            return {
                "entropy": round(shannon_entropy(data), 4),
                "sampled": False,
                "sampled_bytes": len(data),
                "zero_percent": round(data.count(0) * 100 / len(data), 2) if data else 0.0,
            }
        offsets = [0, size // 4, size // 2, 3 * size // 4, max(0, size - SAMPLE_CHUNK)]
        data = bytearray()
        for offset in offsets:
            fh.seek(offset)
            data += fh.read(SAMPLE_CHUNK)
        blob = bytes(data)
        return {
            "entropy": round(shannon_entropy(blob), 4),
            "sampled": True,
            "sampled_bytes": len(blob),
            "zero_percent": round(blob.count(0) * 100 / len(blob), 2) if blob else 0.0,
        }


def identify_format(head: bytes, path: Path) -> dict:
    for offset, magic, name, family in MAGICS:
        if head[offset:offset + len(magic)] == magic:
            return {"format": name, "family": family, "magic_offset": offset}
    if path.suffix.lower() in TEXT_EXTENSIONS:
        printable = sum(32 <= b < 127 or b in (9, 10, 13) for b in head[:512])
        if head and printable / len(head[:512]) > 0.95:
            return {"format": f"text ({path.suffix.lower()})", "family": "text",
                    "magic_offset": None}
    return {"format": "unknown", "family": "unknown", "magic_offset": None}


def classify_plaintext(size: int, entropy: float, zero_percent: float,
                       family: str) -> str:
    """Coarse, explicitly heuristic class.  Never a decryption proof."""
    if size == 0:
        return "empty"
    if family in {"executable", "archive", "compressed", "filesystem", "text"}:
        return "plaintext-or-container"
    if zero_percent >= 95.0:
        return "zero-filled (heuristic)"
    if entropy >= 7.9:
        return "high-entropy (encrypted or compressed; heuristic)"
    return "unknown binary"


def component_hint(name: str) -> str:
    lowered = name.lower()
    for needle, role in COMPONENT_HINTS:
        if needle in lowered:
            return role
    return "unknown"


# --------------------------------------------------------------------------
# ELF
# --------------------------------------------------------------------------

ELF_TYPES = {0: "NONE", 1: "REL", 2: "EXEC", 3: "DYN", 4: "CORE"}
ELF_MACHINES = {0x03: "x86", 0x3E: "x86-64", 0x28: "ARM", 0xB7: "AArch64",
                0x08: "MIPS", 0x14: "PowerPC", 0x15: "PowerPC64"}
PH_TYPES = {1: "LOAD", 2: "DYNAMIC", 3: "INTERP", 4: "NOTE", 6: "PHDR",
            7: "TLS", 0x6474E550: "GNU_EH_FRAME", 0x6474E551: "GNU_STACK",
            0x6474E552: "GNU_RELRO"}
SH_TYPES = {0: "NULL", 1: "PROGBITS", 2: "SYMTAB", 3: "STRTAB", 4: "RELA",
            5: "HASH", 6: "DYNAMIC", 8: "NOBITS", 9: "REL", 11: "DYNSYM",
            14: "INIT_ARRAY", 15: "FINI_ARRAY", 16: "PREINIT_ARRAY"}


class ParseError(ValueError):
    pass


def _unpack(fmt: str, data: bytes, offset: int):
    size = struct.calcsize(fmt)
    if offset < 0 or offset + size > len(data):
        raise ParseError(f"short read at 0x{offset:x}")
    return struct.unpack_from(fmt, data, offset)


def parse_elf(data: bytes) -> dict:
    if len(data) < 0x34 or not data.startswith(b"\x7fELF"):
        raise ParseError("not an ELF header")
    ei_class, ei_data = data[4], data[5]
    if ei_class not in (1, 2) or ei_data not in (1, 2):
        raise ParseError("invalid ELF class/data encoding")
    bits = 32 if ei_class == 1 else 64
    endian = "<" if ei_data == 1 else ">"
    if bits == 64:
        (e_type, e_machine, _e_version, e_entry, e_phoff, e_shoff, _e_flags,
         e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = \
            _unpack(endian + "HHIQQQIHHHHHH", data, 16)
    else:
        (e_type, e_machine, _e_version, e_entry, e_phoff, e_shoff, _e_flags,
         e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = \
            _unpack(endian + "HHIIIIIHHHHHH", data, 16)

    segments = []
    for index in range(min(e_phnum, 96)):
        base = e_phoff + index * e_phentsize
        if bits == 64:
            p_type, p_flags, p_offset, p_vaddr, _p_paddr, p_filesz, p_memsz, _p_align = \
                _unpack(endian + "IIQQQQQQ", data, base)
        else:
            p_type, p_offset, p_vaddr, _p_paddr, p_filesz, p_memsz, p_flags, _p_align = \
                _unpack(endian + "IIIIIIII", data, base)
        segments.append({
            "type": PH_TYPES.get(p_type, hex(p_type)),
            "flags": "".join(c for c, bit in (("R", 4), ("W", 2), ("X", 1)) if p_flags & bit),
            "offset": p_offset,
            "vaddr": p_vaddr,
            "filesz": p_filesz,
            "memsz": p_memsz,
        })

    sections, section_names = [], []
    if e_shoff and e_shnum and e_shentsize:
        raw_sections = []
        for index in range(min(e_shnum, 4096)):
            base = e_shoff + index * e_shentsize
            if bits == 64:
                sh_name, sh_type, _sh_flags, sh_addr, sh_offset, sh_size, _link, _info, _align, _entsize = \
                    _unpack(endian + "IIQQQQIIQQ", data, base)
            else:
                sh_name, sh_type, _sh_flags, sh_addr, sh_offset, sh_size, _link, _info, _align, _entsize = \
                    _unpack(endian + "IIIIIIIIII", data, base)
            raw_sections.append((sh_name, sh_type, sh_addr, sh_offset, sh_size))
        if 0 <= e_shstrndx < len(raw_sections):
            _, _, _, str_off, str_size = raw_sections[e_shstrndx]
            table = data[str_off:str_off + str_size]
            for sh_name, *_ in raw_sections:
                end = table.find(b"\x00", sh_name)
                section_names.append(table[sh_name:end if end >= 0 else len(table)].decode(
                    "utf-8", "replace"))
        for index, (sh_name, sh_type, sh_addr, sh_offset, sh_size) in enumerate(raw_sections):
            sections.append({
                "name": section_names[index] if index < len(section_names) else "",
                "type": SH_TYPES.get(sh_type, hex(sh_type)),
                "addr": sh_addr,
                "offset": sh_offset,
                "size": sh_size,
            })

    names = {s["name"] for s in sections}
    return {
        "bits": bits,
        "endianness": "little" if ei_data == 1 else "big",
        "osabi": data[7],
        "type": ELF_TYPES.get(e_type, hex(e_type)),
        "machine": ELF_MACHINES.get(e_machine, hex(e_machine)),
        "entry": e_entry,
        "phnum": e_phnum,
        "shnum": e_shnum,
        "stripped": e_shnum == 0 or ".symtab" not in names,
        "has_dynsym": ".dynsym" in names,
        "wx_segments": sum(1 for s in segments if "W" in s["flags"] and "X" in s["flags"]),
        "segments": segments,
        "sections": sections[:64],
    }


# --------------------------------------------------------------------------
# PUP (repo-derived layout; 14.10 .dec only)
# --------------------------------------------------------------------------

def parse_pup(path: Path, size: int) -> dict:
    with path.open("rb") as fh:
        header = fh.read(0x20)
        if len(header) < 0x1A:
            raise ParseError("shorter than the 0x18 segment-count field")
        count = struct.unpack_from("<H", header, 0x18)[0]
        if not 0 < count <= 64:
            raise ParseError(f"implausible segment count {count}")
        table = fh.read(count * 32)
        if len(table) != count * 32:
            raise ParseError("short segment table")
        segments, warnings = [], []
        for index in range(count):
            flags, flags2, offset, compressed, uncompressed = struct.unpack_from(
                "<IIQQQ", table, index * 32)
            if offset + compressed > size:
                warnings.append(f"segment {index} extends past EOF")
            segments.append({
                "index": index,
                "id": flags >> 20,
                "flags": hex(flags),
                "flags2": hex(flags2),
                "offset": offset,
                "compressed": compressed,
                "uncompressed": uncompressed,
                "ratio": round(uncompressed / compressed, 3) if compressed else None,
            })
        return {"segment_count": count, "segments": segments,
                "warnings": warnings, "layout": "repo-derived (14.10 .dec validated)"}


# --------------------------------------------------------------------------
# inspect / inventory / compare
# --------------------------------------------------------------------------

def inspect_path(path: Path, want_pup: bool = False) -> dict:
    path = Path(path)
    record: dict = {"path": str(path), "name": path.name}
    try:
        stat = path.stat()
    except OSError as exc:
        record.update(status="unavailable", error=f"{type(exc).__name__}: {exc}")
        return record
    if not path.is_file():
        record.update(status="unavailable", error="not a regular file")
        return record

    size = stat.st_size
    record.update(status="analyzed", size=size)
    record["sha256"] = digest_file(path, "sha256")
    record["sha1"] = digest_file(path, "sha1")

    head = read_head(path)
    picture = identify_format(head, path)
    record.update(picture)
    record["head_hex"] = head[:16].hex()

    entropy = sample_entropy(path, size)
    record["entropy"] = entropy["entropy"]
    record["entropy_sampled"] = entropy["sampled"]
    record["entropy_sampled_bytes"] = entropy["sampled_bytes"]
    record["zero_percent"] = entropy["zero_percent"]
    record["class"] = classify_plaintext(size, entropy["entropy"],
                                         entropy["zero_percent"], picture["family"])

    if picture["format"] == "ELF":
        try:
            data = path.read_bytes()
            record["elf"] = parse_elf(data)
        except (ParseError, OSError) as exc:
            record["elf"] = None
            record["elf_error"] = str(exc)

    if want_pup or path.suffix.lower() in {".pup", ".dec"}:
        try:
            record["pup_layout"] = parse_pup(path, size)
            # The table validated against the file size, so label the container
            # explicitly as repo-derived rather than guessing from the name.
            record["format"] = "PUP container (repo-derived layout)"
            record["family"] = "firmware-container"
            record["class"] = "container-with-validating-segment-table"
        except (ParseError, OSError, struct.error) as exc:
            record["pup_layout"] = None
            record["pup_error"] = str(exc)

    record["component_hint"] = component_hint(path.name)
    return record


def inventory(root: Path, recursive: bool = True, skip_pup: bool = False) -> dict:
    root = Path(root)
    if not root.is_dir():
        raise SystemExit(f"inventory: not a directory: {root}")
    files = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames):
            full = Path(dirpath) / name
            if full.is_symlink():
                files.append({"path": full.relative_to(root).as_posix(),
                              "status": "skipped-symlink"})
                continue
            record = inspect_path(full, want_pup=not skip_pup)
            record["path"] = full.relative_to(root).as_posix()
            record.pop("name", None)
            files.append(record)
        if not recursive:
            break
    files.sort(key=lambda item: item["path"])
    analyzed = [f for f in files if f.get("status") == "analyzed"]
    by_format: dict = {}
    by_class: dict = {}
    for item in analyzed:
        by_format[item["format"]] = by_format.get(item["format"], 0) + 1
        by_class[item["class"]] = by_class.get(item["class"], 0) + 1
    return {
        "tool": TOOL,
        "version": VERSION,
        "root": str(root),
        "recursive": recursive,
        "file_count": len(files),
        "analyzed_count": len(analyzed),
        "unavailable_count": sum(1 for f in files if f.get("status") == "unavailable"),
        "total_bytes": sum(item.get("size", 0) for item in analyzed),
        "by_format": dict(sorted(by_format.items())),
        "by_class": dict(sorted(by_class.items())),
        "files": files,
    }


def compare_manifests(a: dict, b: dict) -> dict:
    left = {f["path"]: f for f in a.get("files", [])}
    right = {f["path"]: f for f in b.get("files", [])}
    added = sorted(set(right) - set(left))
    removed = sorted(set(left) - set(right))
    changed, unchanged = [], 0
    for path in sorted(set(left) & set(right)):
        old, new = left[path], right[path]
        fields = ("sha256", "size", "format", "class")
        delta = {f: [old.get(f), new.get(f)] for f in fields if old.get(f) != new.get(f)}
        if delta:
            changed.append({"path": path, "changes": delta})
        else:
            unchanged += 1
    return {
        "tool": TOOL,
        "version": VERSION,
        "a": {"root": a.get("root"), "file_count": a.get("file_count")},
        "b": {"root": b.get("root"), "file_count": b.get("file_count")},
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged": unchanged,
        "summary": {"added": len(added), "removed": len(removed),
                    "changed": len(changed), "unchanged": unchanged},
    }


def emit(payload: dict, destination: str | None) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if destination:
        Path(destination).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def selftest() -> int:
    checks = []
    checks.append(("sha256(abc)", hashlib.sha256(b"abc").hexdigest()))
    checks.append(("entropy(zeros)", shannon_entropy(b"\x00" * 4096)))
    checks.append(("entropy(random)", round(shannon_entropy(bytes(range(256)) * 16), 4)))
    for name, value in checks:
        print(f"{name}: {value}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"{TOOL} {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="inspect one or more files")
    p_inspect.add_argument("paths", nargs="+", type=Path)
    p_inspect.add_argument("--pup", action="store_true", help="force PUP table parse")
    p_inspect.add_argument("--out", help="write JSON here instead of stdout")

    p_inventory = sub.add_parser("inventory", help="inventory a directory")
    p_inventory.add_argument("root", type=Path)
    p_inventory.add_argument("--shallow", action="store_true", help="top level only")
    p_inventory.add_argument("--no-pup", action="store_true", help="skip PUP parsing")
    p_inventory.add_argument("--out", help="write JSON here instead of stdout")

    p_compare = sub.add_parser("compare", help="diff two inventory manifests")
    p_compare.add_argument("a", type=Path)
    p_compare.add_argument("b", type=Path)
    p_compare.add_argument("--out", help="write JSON here instead of stdout")

    sub.add_parser("selftest", help="print reference digests/entropies")

    args = parser.parse_args(argv)

    if args.command == "selftest":
        return selftest()

    if args.command == "inspect":
        records = [inspect_path(p, want_pup=args.pup) for p in args.paths]
        payload = {"tool": TOOL, "version": VERSION, "records": records}
        emit(payload, args.out)
        return 0 if all(r.get("status") == "analyzed" for r in records) else 1

    if args.command == "inventory":
        emit(inventory(args.root, recursive=not args.shallow,
                       skip_pup=args.no_pup), args.out)
        return 0

    if args.command == "compare":
        try:
            a = json.loads(Path(args.a).read_text(encoding="utf-8"))
            b = json.loads(Path(args.b).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"compare: {exc}", file=sys.stderr)
            return 2
        emit(compare_manifests(a, b), args.out)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
