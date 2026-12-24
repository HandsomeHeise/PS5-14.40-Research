# 14.40 — harness

One Python process does three jobs:

- **DNS** answers `manuals.playstation.net` with this machine's LAN IP and NXDOMAINs
  everything else, so the console stays off PSN and updates while the guide is open.
- **HTTPS** serves `probes/` for that hostname (self-signed, SAN = target).
- **Beacons** accepts JSON from probes and appends it to `results/beacons-*.jsonl`,
  printing a one-line verdict for known events.

## Run

```powershell
cd 14.40-research
pip install cryptography
.\RUN-ALL.bat        # or: powershell -ExecutionPolicy Bypass -File .\run-host.ps1
```

Elevated shell is needed for DNS on UDP 53 and HTTPS on 443. Without elevation:

```powershell
python tools\ps5_guide_host.py --http-port 8080 --dns-port 5353 --https-port 8443
```

Opening `http://127.0.0.1:8080/` in a desktop browser is a safe smoke test: every page
checks `navigator.userAgent` and only the PlayStation UA arms the crash watchdog.

## Console setup

1. Settings > Network > Set Up Internet Connection > Advanced Settings
2. DNS Settings: **Manual**, Primary = the PC's IP, Secondary = `0.0.0.0`
3. Settings > User's Guide
4. Open `index.html`, run the battery

The console UA is logged on the first beacon: `[FW] console reports PlayStation 5/14.40`.

Restore DNS to automatic when finished.

## Beacon format

```json
{"probe":"same-type","event":"stale-read","data":{"lineWidth":2.5,"alias":true}}
```

`GET /beacon/<tag>?t=<ms>` also works for the simplest pages. `POST /api/beacon` is the
normal path. `POST /api/reset` clears the server-side crash blacklist.

Crash handling does not rely on the page surviving: the server arms a watchdog when a
PlayStation UA requests a probe page and records `crash-suspected` if no `done` arrives
within `--crash-grace` seconds (default 20).

## Report

```powershell
python tools\report.py            # newest log
python tools\report.py --all      # every log
```

Writes `results/report-<stamp>.md` next to the log.

## Adding a probe

1. Drop `NN-name.html` into `probes/`.
2. Add it to `PROBE_PAGES` in `tools/ps5_guide_host.py` so the watchdog knows it.
3. Add a card to `probes/index.html`.
4. Use `R.init("probe-name")`, `R.event(...)`, and `R.flushNow()` before any step that
   could take the view down.

## Notes

- The guide app caches aggressively. Fully close and reopen the guide to see a new card.
- Font assets must be cacheable; the harness sends `max-age=86400` for font types so a
  warmed family resolves synchronously inside `measureText`.
- `pkill -f` on WSL matches its own command line; use `pkill -x`.
