# Firmware artifact tooling — `fwscan` (2026-12-12)

Read-only, standard-library-only inspector for firmware research artifacts.
No console contact, no network, no decryption keys, no writes beside the
input. This documents what was built, what was measured, and what it does not
claim.

## Why this exists

`tools/pup14/*` already hashes and inventories a 14.10 PUP run, but each script
is tied to one private artifact path (`artifacts/pup14/...`), several require
WSL or a pinned unpacker binary, and none of them has tests or emits a
stable manifest. There was no way to answer "what is this file?" for an
arbitrary artifact, or "what changed between these two extractions?" without
console-era assumptions.

`tools/fwscan.py` is that missing layer. It deliberately reuses the repo's
existing PUP segment table (`<H` count at `0x18`, 32-byte `<IIQQQ` entries,
`tools/pup14/check_block_offsets.py`) instead of inventing a layout, and
labels it as 14.10-validated only.

## Capability map

| Requirement | Implementation |
|---|---|
| Cryptographic hashing | streaming SHA-256 and SHA-1, 4 MiB blocks |
| File-format identification | 20 signature rules incl. ELF, SCE-SELF (both magics), SLB2, ZIP, gzip/xz/zstd/bzip2, squashfs, PE, Mach-O, cpio, tar, plus text-suffix fallback |
| Metadata extraction | size, magic hex, format/family, sampled Shannon entropy, zero-fill %, coarse plaintext/encrypted class |
| Binary metadata | ELF header (class/endianness/OSABI/type/machine/entry), program headers with RWX flags, section names/types, stripped + dynsym + W^X counts |
| Component inventory | recursive manifest with per-format/per-class totals and repo-derived component hints (`kernel.bin`, `version_name`, `bd_firm_info`, `updatemode`, `ssd0.*`, `eap_kbl`) |
| Firmware version comparison | `compare` diffs two manifests: added, removed, changed (sha256/size/format/class), unchanged |
| Structured output | deterministic JSON (`sort_keys`, sorted file list), optional `--out` |
| Reproducible analysis | no timestamps, no absolute paths inside per-file records, no environment-dependent ordering |
| Error handling | missing/unreadable/unstatable input returns `status: unavailable` with the error; bad ELF/PUP gets a structured `*_error` and never aborts the run; implausible PUP counts rejected |

## Measured results (2026-12-12, this tree)

- Unit suite: **17 tests, all pass**, from either repo root or `tools/`
  (`python3 -m unittest tools.test_fwscan`).
- Wired into `tools/verify_offline.py`: suite grows 502 → 503 tests; `fwscan`
  contributes 17 passing tests inside it.
- Real-file smoke: `exploit/native/boot.js` → `text (.js)`, entropy 5.3886,
  SHA-256 `2a06fd8d…0452a`; `exploit/firmware` inventory → 9 files, all
  `text (.js)`, 9 `plaintext-or-container`.
- Synthetic fixtures (built in the tests, not claimed as real firmware):
  ELF64 with `.text` + `.shstrtab` parses to `x86-64`/`EXEC`/entry
  `0x401000`, `stripped=true`, two named sections; PUP with two segments
  parses `id`, ratio, and emits an EOF warning when a segment overruns;
  high-entropy random data classifies as
  `high-entropy (encrypted or compressed; heuristic)`; a `.dec` file with no
  valid table reports `pup_layout: null` + `pup_error`.

Full offline suite status is **not** green and was not made green by this
change: 503 tests, 10 failures, 69 errors, 9 skipped, all pre-existing. The
errors are dominated by 68 `FileNotFoundError`s for artifacts this trimmed
tree does not vendor (`details/*.txt`, `findings/dumps_13.60/kernel_text.bin`,
several `probes/phase*/…` files), plus 15 stale assertions and one
`ModuleNotFoundError`. `capstone` and `lupa` are also absent from this host;
the optional Lua/disassembly tests that need them cannot run here.

## What it does NOT do

- **No decryption.** It never claims a file is encrypted; high entropy is
  labelled "encrypted or compressed; heuristic". It cannot decrypt a PUP and
  does not embed console keys.
- **No PUP semantics.** Segment IDs are reported as the numeric field
  (`flags >> 20`), not named components; no offset is invented. Parsing is
  attempted only for `*.pup`/`*.dec` or `--pup`, and only when the table
  validates against file size.
- **No SELF/ELF-image decoding.** SCE containers are identified by magic
  only; no header fields are parsed.
- **No nested archive traversal.** ZIP/cpio/tar are identified, not unpacked.
- **No equivalence to a console.** A clean scan says nothing about whether a
  PS5 accepts, decrypts, or runs the artifact.

## Commands

```bash
# one file or many
python3 tools/fwscan.py inspect path/to/kernel.bin
python3 tools/fwscan.py inspect --pup run/PS5_1410_PS5UPDATE1.PUP.dec

# directory manifest
python3 tools/fwscan.py inventory artifacts/pup14/extracted --out before.json

# after a second extraction
python3 tools/fwscan.py inventory artifacts/pup14/extracted2 --out after.json
python3 tools/fwscan.py compare before.json after.json

# tests
python3 -m unittest tools.test_fwscan -v
python3 tools/verify_offline.py
```

Exit codes: `inspect` returns 1 if any input is unavailable; `inventory`
returns 0 after writing the manifest or 2 for a non-directory; `compare`
returns 2 for an unreadable/invalid manifest.

## Next steps this enables

1. Run `inventory` on the private `artifacts/pup14/extracted` tree and commit
   only the manifest, giving the repo a hash-pinned component inventory
   without publishing firmware bytes.
2. Use `compare` between two extraction runs to detect silent truncation
   (size/sha changes) before treating a `.dec` file as complete.
3. Feed `fwscan inspect --pup` output into the kernel-candidate checks so a
   `kernel.bin` claim always carries its container digest and segment index.
