# JSC findings from the 627-vs-fork stress sweep (2026-12-03)

Method: `fuzz-wk/sweep_627_tests.sh` ran all 2160 `JSTests/stress` cases that exist in
upstream 627.1.10 but not in the Sony 616.1.27 fork, against the locally built fork JSC
(`~/fork-jsc-build/bin/jsc`, ASAN, LLInt-only). 35 flagged; most are memoryHog/OOM/stack
tests that are meant to die. Two are real, deterministic, pure-JS crashes.

## 1. Proxy handler-traps cache trusts a poly-proto StructureID

`JSTests/stress/proxy-handler-traps-cache-poly-proto-handler.js`

```js
function makePolyProtoObject() {
    function foo() { class C { constructor() { this._field = 42; } } return new C; }
    for (let i = 0; i < 15; ++i) foo();
    return foo();
}
let handler = makePolyProtoObject();
Object.setPrototypeOf(handler, Object.prototype);
handler.get = (t, k) => `got ${k}`;
let proxy = new Proxy({}, handler);
proxy.foo;                          // ok
Object.setPrototypeOf(handler, null);
proxy.foo;                          // SEGV
```

```
SEGV on unknown address 0x000000000002 (READ)
JSC::StructureID::decontaminate()  <- asObject(handler->getPrototypeDirect())
ProxyObject::isHandlerTrapsCacheValid(JSObject*)  ProxyObject.h:155
ProxyObject::getHandlerTrap() -> performProxyGet()
```

`isHandlerTrapsCacheValid` only compares the handler's StructureID and then
`asObject(handler->getPrototypeDirect())`, without checking that the cached value was
taken from a handler with a mono prototype. A poly-proto handler keeps its prototype in
the object, so `setPrototypeOf(null)` leaves the StructureID unchanged and the cache hit
dereferences a null JSValue. 627 adds the `hasMonoProto()` ASSERT and bypasses the cache
for poly-proto handlers.

Repro on fork: `fuzz-wk/repro_check.sh` (repro2). Console probe: **13-proxy-polyproto.html**.

Severity: null dereference → renderer crash. Pointer value is the encoded null JSValue
(0x2), not attacker data, so no read/write primitive from this path.

## 2. Static private method access on a string base in a computed class field

`JSTests/stress/use-static-private-member-in-computed-property-name.js`

```js
class T { static #m() {}; ["foo".#m]; }
```

```
SEGV on unknown address 0x000000000005 (READ)
JSCell::isString()  <- JSValue::strictEqualForCells()
JSValue::strictEqual()  <- llint_slow_path_jstricteq  LLIntSlowPaths.cpp:1725
```

The crash only happens when the base expression is a **string**:

| base | result |
|---|---|
| `"foo".#m` / `` `x`.#m `` / `f().#m` (string) | SEGV at 0x5 |
| `1 .#m`, `{a:1}.#m`, `null.#m` | `TypeError: Cannot access static private method or accessor` |

So the string-base path reaches `op_jstricteq` with a stack slot holding 0x5 instead of a
JSValue: an uninitialised/incorrectly typed register in the class-field-name codegen for
private member access, not a bad heap pointer. 627's class-field codegen does not have it.

Repro: `fuzz-wk/shape_probe.sh`. Console probe: **14-private-name-string-base.html**.

Severity: crash. 0x5 is a fixed constant, so no controlled dereference without an
independent heap-address primitive.

## What this tells us

- The fork really is missing 627 fixes that plain page JS can reach, and the local build
  reproduces them faithfully. The sweep is a valid discovery channel.
- Both hits are value-typing bugs that land on a small constant, i.e. DoS. Nothing here
  gives a read.
- Probes 13 and 14 are on the console to confirm the 14.40 build matches the fork. A
  confirmed crash is also a cheap parity oracle for future local findings.

## Probe 12 (module loader then-tamper) — invalid first run

The 14.40 loader rejects relative specifiers that carry a query string:

```
TypeError: Module name, 'modules/ml-target.js?n=1&t=...' does not resolve to a valid URL.
```

That made every variant fail before the module loaded, so "no internal objects seen" was
not evidence. Fixed: no query strings, one file per variant
(`modules/ml-target.js`, `ml-target2.js`, `ml-target3.js`, `ml-a.js` chain). Rerun.

## Oracle fuzzing on the fork JSC (2026-12-03)

`fuzz-wk/fork_jsc_fuzz.cpp` was rebuilt around a self-checking oracle instead of relying on
ASAN alone. ASAN only sees illegal access inside the engine; a disclosure is a legal access
returning the wrong bytes, so every program fills known values and compares what JS observes
against arithmetic computed independently.

Five surfaces, selected by the first fuzz byte:

| sel | surface | oracle |
|---|---|---|
| 0 | string / typed array | every filled byte must read back; lengths from the same expression |
| 1 | RegExp construction, match, split, sticky | match count = floor(M/N), every match length N, indices in range |
| 2 | JSON round-trip | value equality, stable stringify, nesting depth preserved |
| 3 | BigInt | hex/dec round-trip, mul identity, shift inverse, asUintN bound |
| 4 | YARR (regexp engine) | matched text must equal `s.substr(index, len)`, indices inside the string, split output of the right type |

Runs (ASAN + fuzzer, corpus 478 -> ~3900):

- 300 s, `max_len=64`, one surface: 0 oracle hits, 0 ASAN hits
- 420 s, five surfaces: 0 oracle hits, 0 ASAN hits (27k+ execs, coverage 56545 / 147405 features)

Two oracle bugs were fixed during bring-up (JSON depth walk on a one-element leaf array, and
`split` returning `undefined` for unmatched capture groups). Neither was an engine finding.

Reading: the fork's LLInt-only execution of these five surfaces does not hand JS bytes it
should not. This is a null result for these shapes, not for JSC as a whole.

## YARR widened - local clean, console probe built (2026-12-08)

Fuzzer case 4 now covers backreferences (`(a+)(b+)?\1?`, `(.)\1`), lookbehind
(`(?<=a{2})b+`, `(?<!a)b+`), lookahead, unicode property escapes (`\p{Letter}`), astral ranges
(`[\u{1F600}-\u{1F64F}]` with `u`), dotAll (`gs`), word boundaries and lazy alternation, over
7 subject alphabets including surrogate pairs.

Run: 420 s, `max_len=64`, corpus ~3800, coverage 59337 / 154617 features. 0 oracle hits, 0 ASAN.

Deterministic local sweep (`fuzz-wk/yarr_sweep.js`, fork jsc):
`cases=560 matches=12993 fails=0 skipped=0`. Nothing skipped, so lookbehind, `\p{...}` and the
astral ranges are all supported by the 616 engine - no pattern was silently dropped.

Probe 23 (`probes/23-yarr-sweep.html`) runs the same sweep on the console plus 320 seeded
grammar cases from a small regex grammar, with the oracle
`s.substr(m.index, m[0].length) === m[0]`, index-in-range, capture-length and match-count
checks. Auto-runs on load, beacons `start` / `phase` x2 / `summary` / `done`.
Harness-stubbed run through fork jsc: `cases=880 matches=13942 fails=0 skipped=0`.
A console `fails>0` with `why:text` is a YARR over-read and a candidate read primitive.

## Probe 23 - YARR on console: clean (2026-12-08)

Log: `results/beacons-20261208-193402.jsonl`

11 runs, 880 cases each:

- sweep: cases=560 matches=12993 fails=0 skipped=0 - in every single run, byte-identical
  to the local fork result (12993). Same engine behaviour, no divergence.
- fuzz: 320 grammar cases per run, matches 1066-1422, fails=0 skipped=0
- skipped=0 means lookbehind, `\p{Letter}` with `u`, and astral ranges all executed on the
  console; none were dropped as unsupported.

YARR has no index, length or text divergence on 14.40 for these shapes. Thread CLOSED clean.

Note: the grammar phase uses one PRNG state for the page lifetime, so successive runs from
the same page draw different cases (that is why the per-run match totals differ while the
deterministic sweep never does). Reset added so future runs repeat exactly.

## 627 built + behavioral differential (2026-12-08)

Upstream 627.1.10 `jsc` built at `~/webkit-build/bin/jsc` (ASAN, same options as fork).
`/mnt/d/webkit` symlink had been lost; recreated to `C:\Users\ztnq\Documents\webkit`.

`fuzz-wk/diff_battery.js` - 602 script-visible outputs across strings, regex, numbers, Math,
BigInt, JSON, typed arrays, Date, URL, Intl, Proxy/Reflect. Fork hash `ca1393e4`,
627 hash `d2de3ca4`. Exactly one divergence:

    replace(/a{0,3}?/g) on an astral subject
    616: inserts 3 '#' (steps over surrogate pairs)
    627: inserts 5 '#' (steps per code unit, spec wording)

Both produce valid strings, no length/index inconsistency, no crash. Empty-match stepping only.
Not a memory-safety difference. `split` agrees on both.

`fuzz-wk/diff_corpus.js` - 6975 generated cases: string methods x 1400, regex exec/split/replace
x 1400, arrays x 400, JSON x 312, numbers x 400, BigInt x 300, DataView/typed arrays x 400,
dates x 200, objects x 150. Ran on both engines. 30 diff lines = the same 15 surrogate
empty-match cases. Everything else byte-identical, including BigInt at 64 hex digits, DataView
endianness, float formatting and JSON edge text.

Conclusion: outside the JIT, 616.1.27 and 627.1.10 are behaviorally near-identical on these
surfaces. A fixed memory bug in 627 will not announce itself through output; it has to be
hunted structurally or on-console.

`fuzz-wk/bigint_stress.js` - 3648 identity checks on the fork at 1..1024 hex digits:
mul/div/mod, distributive/associative, shift round-trip, radix round-trip, asUintN/asIntN.
`cases=3648 fails=0`. No carry/overflow divergence at sizes the small fuzzer never reaches.

Probe 25 (`25-intl-url.html`) is registered and validated with a Node stub:
`cases=1080 fails=0`. One probe bug fixed: ICU emits U+202F between time and AM/PM in
formatToParts but U+0020 in format(), so comparison normalizes Unicode spaces first.

## Local oracle campaign 3 (2026-12-08)

`fuzz-wk/fuzz_oracle3.sh`: 6 workers, 900 s, max_len 256, per-input timeout 5 s, ASAN.
10 parametric oracle surfaces (string/TA, RegExp, JSON, BigInt, YARR, DataView bounds,
array holes, Proxy invariants, Intl formatToParts, string length/index) plus raw-JS mode
where half the inputs are actual script text.

```
workers     36660 / 35162 / 36462 / 35523 / 36775 / 35920 execs
coverage    78379 .. 79564 (peak 79564 / 154617 features)
corpus      ~4400-4600 seeds per worker
oracle      0
ASAN        0
artifacts   0
```

Raw-JS mode lifted coverage from ~59k to ~79k. No divergence in the interpreter-only
surfaces that PS5 actually runs (no JIT, no Wasm). Clean run, nothing to re-probe on console.

First run of the same script aborted on a generator bug: case 8 emitted a literal JS `b`
instead of the numeric bound, so the oracle reported `ReferenceError: Can't find variable: b`.
Fixed before this campaign; the smoke pass is `12000 runs, 0 oracle`.
