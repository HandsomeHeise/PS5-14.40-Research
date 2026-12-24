<p align="center">
  <img src="assets/banner.png" alt="Galberik Userland" width="100%">
</p>

# PS5 Galberik Userland — 14.00 / 14.10 Debug-Menu Unlock

<p align="center">
  <img src="https://img.shields.io/badge/platform-PS5-003791?style=for-the-badge&logo=playstation&logoColor=white" alt="platform">
  <img src="https://img.shields.io/badge/firmware-13.60%20%7C%2014.00%20%7C%2014.10-2ea44f?style=for-the-badge&logo=playstation&logoColor=white" alt="firmware">
  <img src="https://img.shields.io/badge/privilege-userland%20(uid%201)-orange?style=for-the-badge" alt="privilege">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green?style=for-the-badge" alt="license"></a>
</p>

WebKit exploit for the PlayStation 5 User's Guide WebView, with a PS5 14.00 /
14.10 kernel read/write extension that unlocks **★Debug Settings**.

<p align="center">
  <img src="https://img.shields.io/badge/PS5%2014.00%20Debug%20Settings-UNLOCKED-8957e5?style=for-the-badge" alt="14.00 Debug Settings unlocked">
</p>

![Debug Settings menu open on PS5 14.00](assets/debug-settings-14.00.png)

## What it does

- Base **Galberik** userland chain: `CSSFontFace` lifetime UAF → arbitrary
  userland read → CFI-valid native callback → returning ROP syscall chain.
- **14.00** (`payload.probe722.js`, default): stale-GPU-PTE kernel read/write
  and a true physical write to the protected kernel `LOAD2` debug-flag page via
  a GPU-vmid 8 KB leaf patch + GPU DMA copy, with the earlier PTE-remap path as
  fallback.
- **14.10** (`payload.probe1410.js`, auto-selected): 14.10-calibrated heap and
  shared libkernel offsets, syscall-based root path and the same GPU-vmid
  physical Debug Settings write.

The unlock is **temporary per boot**; it survives leaving User's Guide while
the console stays on, but not a reboot.

## Quick start

```sh
git clone https://github.com/MotoSquid/PS5-14.00-Debug-Menu.git
cd PS5-14.00-Debug-Menu
sudo python3 host.py
```

`sudo` is needed on Linux/macOS to bind 443 and 53. On Windows run
`py host.py` without elevation and allow Python through the firewall.

The default probe is configured in `document/en/ps5/index.html`:

```js
window.POC_SCRIPT = 'payload.probe722.js';
```

On 14.10, `src/main.js` automatically selects `payload.probe1410.js` when the
default 14.00 probe is configured.

### Console setup

1. Put the PS5 and host on the same LAN.
2. **Settings → Network → Set Up Internet Connection → Advanced Settings →
   DNS Settings**: primary = host IP, secondary = `0.0.0.0`.
3. Open **User's Guide** and accept the self-signed certificate once.
4. Wait for the chain to finish in the host terminal:
   - 14.00: `P722G2 ... match=1`, `P722K ... verifyOk=1`, `P722$ ...
     gpuDirect=1`, `VERDICT <pid>`.
   - 14.10: `P1410$ ... gpuDirect=1`, `VERDICT <pid>`.
5. Short-press **PS → Control Center → Home**, then open **Settings → scroll to
   the bottom → ★Debug Settings**.

### If the probe misses (known tail limitation)

The retired fd-table tail page must land on a freed stale-GPU-PTE victim page;
that reclaim is probabilistic. `probe722` / `probe1410` free both donors in
round 9, use the c2/P2 tail fallback when c1 misses, and encode unique slot IDs
in flag bits 8–15.

On a miss (`ready=0`, `leak=none`, or Debug Settings not visible):

1. Fully close User's Guide and reopen it from Settings (fresh WebContent
   process; avoid `location.reload()`).
2. Wait for `VERDICT <pid>` again.
3. If repeated fresh-process tries miss, power-cycle the console and retry.

## Files

- `document/en/ps5/index.html` — User's Guide entry page (selects `payload.probe722.js`)
- `document/en/ps5/src/main.js` — bootstrap and 14.10 probe selection
- `document/en/ps5/src/poc/payload.probe722.js` — 14.00 Debug Settings probe
- `document/en/ps5/src/poc/payload.probe1410.js` — 14.10 Debug Settings probe
- `document/en/ps5/src/poc/probe757_payload.elf` — ELF loaded by `probe1410`
- `document/en/ps5/src/poc/payload.probe714.js` — earlier 14.00 PTE-remap probe
- `document/en/ps5/src/firmware/offsets/`, `calibration/` — per-firmware data
- `host.py` — fake DNS + threaded HTTPS host
- `DEBUG_SETTINGS_14.00.md` — full 14.00 Debug Settings walkthrough
- `14.10-DEBUG-MENU.md` — 14.10 calibration/probe notes
- `evidence/14.00-debug-settings-physical-host.log` — successful 14.00 run
- `evidence/14.10-debug-settings-host.log` — successful 14.10 run
- `assets/debug-settings-14.00.png` — Debug Settings menu screenshot

## Credits

**Special thanks to [Andrew-dll](https://github.com/Andrew-dll)
(`@Andriushkajs`) — original author of the
[galberik-userland](https://github.com/Andrew-dll/galberik-userland) exploit.**

**Huge respect and thanks to [mja00](https://gist.github.com/mja00/f9c4c2d551e1d85cdaff38d8aad3a76e)**
for the public PS5 14.00 stale-GPU-PTE / PF_ROUTE KASLR writeup and stability
suggestions (dual donor free, c2 tail fallback, unique slot flags).

- [Andrew-dll](https://github.com/Andrew-dll) — original galberik-userland exploit
- [mja00](https://gist.github.com/mja00/f9c4c2d551e1d85cdaff38d8aad3a76e) — stale-GPU-PTE / PF_ROUTE writeup + stability suggestions
- [timytookatimber](https://github.com/timytookatimber) — upstream 14.00 offset fixes and testing
- [5a796d](https://github.com/5a796d) — upstream 14.10 offsets and testing

## License

MIT. See [LICENSE](LICENSE) for the full text.
