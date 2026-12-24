# Closed threads (14.40)

Everything below was run on the console and returned clean, unsupported, or a crash with no
JS-visible read. Probes moved to `probes/archive/`. Raw evidence stays in `results/`.

| # | thread | probes | result | detail |
|---|--------|--------|--------|--------|
| 1 | canvas getContext reentry, 43720 bidirectional write | 01, 02, 08 | closed | guard returns null for bitmaprenderer after 2d; no alias, no crash |
| 2 | FontProxy `measureText` reentry | 03, 15 | closed | reentry fires, state stack stays coherent; 40 saves/restores inside measureText |
| 3 | JSC string / typed-array surface | 04, 06, 11 | closed | length and content agree; `typedarray.from` gap is DoS only, not a read |
| 4 | CSS surface sweep | 07 | closed | no divergence |
| 5 | canvas text + filter | 17 | closed | clean after deep save stack, unrealizable font, isPointInStroke |
| 6 | ImageBitmap lifetime | 09 | closed | ImageBitmap path not usable on this build |
| 7 | Workers | 10 | closed | no Worker constructor on 14.40 |
| 8 | module then-tamper | 12 | closed | no stale module namespace |
| 9 | proxy poly-proto crash | 13 | crash only | constant-address deref in `ProxyObject::isHandlerTrapsCacheValid`; DoS |
| 10 | private-name string base crash | 14 | crash only | SEGV 0x5 in `JSCell::isString`; DoS |
| 11 | canvas pixel init | 16 | closed | every out-of-bounds `getImageData` reads zeroed |
| 12 | image decoders | 19, 20 | closed | 90-file corpus, 2 decodes each, identical hashes; no uninit pixels |
| 13 | XSLT import UAF (candidate A) | 18 | closed | `XSLTProcessor` undefined, no libxslt in the image |
| 14 | SVG filter from transparent source | 21 | closed | 17 variants, gate passed, 0 flagged |
| 15 | pointer/drag lifetime (candidate B) | 22 | closed | console cursor never emits a move with button held; drag unreachable |
| 16 | YARR index/length/text | 23 | closed | 880 cases x 11 runs, 0 fails, sweep identical to fork |
| 17 | text codecs, base64, URI, fromCharCode | 24 | closed | 586 cases, 0 fails, 3 runs |
| 18 | Intl formatToParts / Segmenter / URL / Collator | 25 | closed | 1080 cases, 0 fails, 1 run; Segmenter present |
| 19 | array holes / uninitialized slots | 26 | closed | 117 cases, 0 fails, 1 run |
| 20 | DataView / ArrayBuffer bounds | 27 | closed | 797 cases, 0 fails, 1 run |

Logs: 21 `beacons-20261203-231440`, 22 `beacons-20261203-232718`,
23 `beacons-20261208-193402`, 24 `beacons-20261208-194126`, 25 `beacons-20261208-194913`.

## Still open

Nothing from the old probe set. The live harness is only the two reference pages
(`00-fingerprint`, `05-api-census`). New work starts from a candidate that has not been
tested, not by re-running any row above.

Fresh local capability that did not exist before: `fuzz-wk/fork_jsc_fuzz` with a self-checking
oracle (string, RegExp, JSON, BigInt, YARR) and `fuzz-wk/yarr_sweep.js`. Both clean on the
fork; both are generators for the next candidate.
