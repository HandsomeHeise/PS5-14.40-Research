# Debug Settings on PS5 14.00 — true physical write

**Verified on retail PS5 firmware 14.00 — 2026-12-18.**

`payload.probe722.js` unlocks **Debug Settings** on PS5 14.00 by combining the
Galberik WebKit userland chain with a stale-GPU-PTE kernel read/write path and a
**true physical write to the protected kernel `LOAD2` debug-flag page** via GPU
DMA. It patches the process GPU `vmid` page-table leaf for a copy page to point
at `S`'s physical frame, writes the modified 4 KiB page with a GPU DMA copy, and
restores the leaf.

No CPU PTE remap is needed: `S` keeps its original CPU mapping, so the change
does not depend on a WebContent copy page or on TLB/core visibility. It survives
closing/leaving the User's Guide while the console stays powered on (until
reboot). `probe714`'s PTE-remap path remains in `probe722` as an automatic
fallback and is kept in the repository as the earlier milestone.

![Debug Settings menu open on PS5 14.00](assets/debug-settings-14.00.png)

> **Status / scope.** This is a major milestone toward a full jailbreak, but it
> is **not a reboot-persistent jailbreak or Linux yet**. The true physical write
> fixes the Guide-copy-page dependency: the change survives closing the User's
> Guide while the console stays on, but a reboot reloads the kernel image and
> resets the flags until the probe is run again. No firmware files or
> console-specific secrets are required: the only hardcoded inputs are the 14.00
> offsets, and the KASLR slide is leaked at runtime.

## What was observed

- Successful run: `slide=0x413f0000`, `pid=96`, `VERDICT 96`, cleanup `8234`,
  console alive.
- The exploit used the **c2 / P2 tail fallback** (`p167`, tail pointer
  `0xffffff801d790000`), with slot-flag encoding fixed to bits 8–15 so low-byte
  `FREAD`/`FWRITE` flags stay intact.
- Kernel flag reads after the GPU write match the intended values exactly:

| Field (offset from page base) | Before | After |
|---|---:|---:|
| flags @ `S` (`0x64`) | `0x0100000000000003` | `0x0100000000000017` |
| target @ `0x6c` | `0x0000000422009002` | `0x0000000422008202` |
| QA flags @ `0x88` | `0x0000000000000000` | `0x0000000000010300` |
| token @ `0xec` | `0x0000000000000000` | `0x0000000100000000` |

- Settings shows **`★Debug Settings`** at the bottom of the Settings list, and
  the menu opens (screenshot above).
- Full host output for the successful run:
  [`evidence/14.00-debug-settings-physical-host.log`](evidence/14.00-debug-settings-physical-host.log)
  (earlier PTE-remap run: [`evidence/14.00-debug-settings-host.log`](evidence/14.00-debug-settings-host.log)).
  Key beacons from the physical-write run:

```text
P722E ... c2tails=p167:0xffffff801d790000:z2046 ...
P722H ... rootOk=1
P722L ... pid=96|preSf=0x0100000000000003 ... preT=0x0000000422009002
P722RA ... copyPhys=0x0000000032aac000|copyOk=1|phase=vmid_walk
P722V1 vmid=6|rec=0xffffffffc51dab70
P722V2 rec=0xffffffffc51dab70|paField=0x0000000064df8000|root=0xffffff8064ff8000
P722V5 ...|idx8k=138|dyn=0xffffb3ae87a94c50|kind=8k
P722V6 leafAddr=0xffffb3ae87a94c50|leaf=0x0004000032aac177|sPhys=0x0000000883084000
       |newLeaf=0x0004000883084177
P722VP ...|ret=0|phase=gpu_copy
P722G2 ret=0,0,4096,4096,28,28,0,0|postSf=0x0100000000000017
       |postT=0x0000000422008202|postQa=0x0000000000010300
       |postUt=0x0000000100000000|match=1
P722K ...|readMatch=1|rootFinal=1|verifyOk=1
P722$ ...|verifyOk=1|rootFinal=1|gpuDirect=1|phase=cleanup|err=0
POC_DONE round=89|rounds=90
VERDICT 96
```

## How to run it

### 1. Host side

```sh
git clone https://github.com/MotoSquid/PS5-14.00-Debug-Menu.git
cd PS5-14.00-Debug-Menu
sudo python3 host.py --ip <HOST_LAN_IP>
```

`sudo` is needed on Linux/macOS to bind ports 53 and 443. `host.py` serves the
User's Guide page over HTTPS and prints beacons to its console. The page is
already configured for this run:

```js
window.POC_SCRIPT = 'payload.probe722.js';
```

This is set in `document/en/ps5/index.html`. To go back to the basic notification
demo, set it to `payload.js`.

### 2. Console side (PS5 14.00)

1. Put the PS5 and host on the same LAN.
2. Set the console DNS to the host:
   **Settings → Network → Set Up Internet Connection → Advanced Settings →
   DNS Settings** — primary = host IP, secondary = `0.0.0.0`.
3. Open the User's Guide:
   **Settings → Guide & Tips, Health & Safety, and Other Information →
   User's Guide** (the category may be named `Guide and Tips` on some builds).
   Accept the self-signed certificate once if prompted.
4. Wait for the chain to finish in the host terminal. A successful run ends with
   `P722G2 ... match=1`, `P722K ... verifyOk=1`, `P722$ ... gpuDirect=1`, and
   `VERDICT <pid>`. (The PID and KASLR slide vary per boot; the 14.00 static
   offsets and flag changes stay the same.)
5. Short-press the **PS button** to open the **Control Center**, select **Home**,
   then open **Settings → scroll to the bottom → ★Debug Settings** (see note
   below).

### Checking Settings while keeping the Guide alive

We did **not** close the User's Guide app during the first check. After
`VERDICT`, we short-pressed the **PS button** to open the **Control Center**,
selected **Home**, then opened **Settings** from the Home screen. Going to Home
leaves the User's Guide suspended in the background instead of closing it.

With `probe722` the write is to the real physical `LOAD2` page (the CPU `S` PTE
is never remapped), so closing the User's Guide no longer undoes the change —
it persists across Guide exit while the console stays on. The Guide still stays
suspended during the Home → Settings check.

Avoid rebooting or launching a memory-heavy game while you want the menu to
remain available.

### Expect a few attempts (fd-table tail miss)

The exploit needs the retired fd-table tail page to land on one of the freed
stale-GPU-PTE victim pages. That reclaim is probabilistic, so a run can end
cleanly without the exploit primed (`P722F ready=0`, `P722$ leak=none` /
`ready=0`, or `P722L fail=cond`) and Debug Settings will not appear.

`probe722` improves the odds: both donors are freed in round 9, the c2 / P2 tail
page is used as a fallback when c1 misses, and slot IDs are encoded in flag bits
8–15 so `FREAD`/`FWRITE` remain intact. Still, expect a few tries:

1. Close the User's Guide app completely, then reopen it from Settings. A fresh
   WebContent process is required; an in-page `location.reload()` is known to
   reuse the stale heap and keep missing.
2. Wait for the probe to finish again (`VERDICT <pid>` / `P722$ ...`).
3. If several fresh-process tries still miss, power-cycle the console between
   serious runs, then run the probe again from a fresh boot.

## How it works

### 1. Entry and userland chain

The User's Guide loads the local HTTPS page via a fake
`manuals.playstation.net` DNS record. The page exploits the `CSSFontFace`
lifetime use-after-free (WebKit bug 312202) to get an arbitrary userland read,
builds a CFI-valid native callback, and runs a returning ROP chain that performs
arbitrary syscalls from the sandboxed WebContent process (uid 1).

### 2. Stale-GPU-PTE kernel read/write

The probe allocates shm pages and maps them with `PROT_GPU_R`. It forces a
copy-on-write split with `mprotect(R|W|GPU_R)`, then adds `PROT_GPU_W` so the
still-existing GPU PTEs become writable, and frees/truncates the backing shm.
The freed physical pages are reclaimed by WebContent kernel allocations while
the GPU PTEs still point at them.

The probe grows the fd table to 8220 descriptors with `dup()`, reclaims the
retired fd-table pages, leaks a kernel direct-map pointer and the kernel KASLR
slide, and uses GPU DMA to place forged `struct file` objects in a reclaimed
page. Swapping fd table entries gives controlled kernel `read`/`write` via
`ioctl` and `fchown`/`fchmod` on shm file operations. From there it:

- locates the active `ucred` and patches uid/euid/gid/egid to 0 plus capability
  bit 62 (`P722H rootOk=1`);
- walks the current process `proc → vmspace → pmap → pml4` using the forged-fd
  kernel reads to locate `S = 0xffffffff81c94064 + slide`.

### 3. True physical write via GPU vmid 8KB leaf (`probe722`)

On the successful boot (`slide = 0x413f0000`):

- `S` physical page: `0x883084000` (`S` PTE
  `0x8000000883084121`); the page belongs to the kernel `LOAD2` image and is
  write-protected at the hypervisor / NPT level. Direct CPU writes through the
  direct-map alias crash the console (probe713).
- `probe714` first solved this by remapping `S`'s CPU PTE to a WebContent-owned
  copy page. That worked, but required keeping the Guide/WebContent process
  alive so the copy page stayed allocated.
- `probe715` showed a manual CPU PTE edit did not affect GPU translation: the
  GPU uses a separate **per-vmid page table**. `probe716`/`717`/`718` walked
  the table via Ghidra-confirmed layout: per-vmid record at
  `0xffffffff83dea570 + slide + vmid*0x100`, root VA at record `+0x38`, three
  pointer levels (bits 39–47, 30–38, 21–29), then a leaf table with 64 KiB
  entries at `+0x000` and 8 KiB leaf entries at `+0x800`.

`probe722` then performs the real physical write:

1. Put the user copy page in its own 8 KiB GPU chunk at
   `P722_COPY = P722_SRC + 0x14000` (`0x601714000`) so the source page stays
   intact.
2. Walk `vmid=6` → root `0xffffff8064ff8000` → tables to the actual 8 KiB leaf
   at `0xffffb3ae87a94c50` (`idx8k = (VA >> 13) & 0xff = 138`). Old leaf:
   `0x0004000032aac177`.
3. Patch the leaf PA bits with mask `0xfffffff000` to `S`'s physical frame
   `0x883084000`, preserving flags:
   `newLeaf = 0x0004000883084177`. The forged-fd `fchown` writes it (`ret=0`).
4. GPU-DMA copy `0x1000` from `P722_SRC` (modified `S` page) to `P722_COPY`
   (`P722G2` shows all syscalls returned success: `0,0,4096,4096,28,28,0,0`),
   writing the actual `LOAD2` physical page.
5. Restore the old GPU leaf, verify static `S` reads show the four new values
   (`match=1`, `P722K readMatch=1|verifyOk=1|rootFinal=1`), then clean up
   (`cleanup=8234`) and confirm `VERDICT 96`.

Because `S`'s CPU PTE is never remapped, no Guide copy page or TLB thrash is
needed. If the GPU path fails, `probe722` falls back to the probe714 PTE-remap
path automatically.

### Stability changes carried into probe722

- both donors (P and P2) are freed in round 9 before the fd-table growth;
- if the c1 tail is absent, the c2/P2 tail page is used as the fake-file page
  (`c2:` in `P722E`/`P722F`);
- unique per-slot fake-file flags are encoded in bits 8–15, leaving the low
  byte `0x7b` (`FREAD`/`FWRITE`) intact; slot recovery maps any candidate fd
  back to the exact slot-0 `hitFd`.

## Files changed for this milestone

| Path | Purpose |
|---|---|
| `document/en/ps5/src/poc/payload.probe722.js` | true physical GPU-DMA write + GPU vmid leaf patch + probe714 fallback |
| `document/en/ps5/index.html` | selects `payload.probe722.js` |
| `document/en/ps5/src/poc/payload.probe714.js` | earlier PTE-remap unlock (kept as fallback/history) |
| `document/en/ps5/src/webkit/arw.js` | 14.00 calibration/stability updates for long runs |
| `document/en/ps5/src/native/boot.js`, `call.js`, `rop.js` | stage/ROP support for large probe plans |
| `document/en/ps5/src/firmware/offsets/14.00.js` | extra 14.00 gadgets/stubs |
| `document/en/ps5/src/firmware/calibration/14.00.js` | validated 14.00 heap indices |
| `host.py` | temporary DNS config / writable runtime path |
| `evidence/14.00-debug-settings-physical-host.log` | successful probe722 host output |
| `evidence/14.00-debug-settings-host.log` | earlier probe714 host output |
| `assets/debug-settings-14.00.png` | console screenshot |

## Next steps

- Make the change persist across **reboot** (the physical write still lives in
  the boot's `LOAD2` page; a reboot resets it).
- Explore Debug Settings features (Game, System, Multi User, PlayStation
  services, accelerated test, console feature flags, controller settings).
- Continue toward a full jailbreak / Linux boot (mja00's donor-page cred edit +
  syscall 533 JIT path is a promising next step).

## Credits

**Huge thanks to [Andrew-dll](https://github.com/Andrew-dll) (`@Andriushkajs`)**,
who originally posted the
[galberik-userland](https://github.com/Andrew-dll/galberik-userland) userland
exploit that makes this chain possible.

**Huge respect and thanks to [mja00](https://gist.github.com/mja00/f9c4c2d551e1d85cdaff38d8aad3a76e)**
for the public PS5 14.00 stale-GPU-PTE / PF_ROUTE KASLR writeup
([gist](https://gist.github.com/mja00/f9c4c2d551e1d85cdaff38d8aad3a76e)), which
gave us the kernel read path, and for the stability suggestions (dual donor
free, c2 tail fallback, unique slot flags, and the one-shot JIT direction).

Thanks also to [timytookatimber](https://github.com/timytookatimber) (14.00
offsets/testing) and [5a796d](https://github.com/5a796d) (14.10 offsets/testing)
for their upstream Galberik commits.

This repository's 14.00 kernel read/write path, PTE-remap unlock, GPU vmid
physical-write unlock, probe harness, and write-up are by
[MotoSquid](https://github.com/MotoSquid).
