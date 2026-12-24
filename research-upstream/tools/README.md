# Tools

Optional utilities. Nothing here is used by `host.py`.

- `appcache_manifest_generator.py` - generates an appcache manifest for the
  User Guide offline cache.
- `parse_probe_log.py` - summarizes `POC_RESULT` / `POC_OUT` / `POC_ERRNO`
  beacons from a `host.py` log.
- `test_winner_scan.js` - offline test for the `WINNER_SCAN` carrier census in
  `arw.js` (count, identity/geometry formatting, truncation, no-allocation
  split).
- `test_calibration_model.js` - offline regression test for the linear
  `0xA0` pair-index model (17 confirmed points, branch coupling, page-fit).
- `analyze_reach.py` - offline syscall-reachability scan from
  `dump/ghidra_out/functions_full.csv`; BFSes every sysent handler and reports
  functions that call copyin/copyout/malloc. Writes
  `dump/ghidra_out/syscall_reach_offline.csv`.
- `test_probe_plan.js` - offline sanity test for `payload.probe.js`; checks the
  pipe and fallback call plans without touching the console.
