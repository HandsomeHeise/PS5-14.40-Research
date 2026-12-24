# BUG-HUNT: missing fixes and robustness defects in the WebKit 616.1.27 snapshot

Scope: JavaScriptCore and WebCore code reachable from a web page, in an interpreter-only (JIT off) release build.
Source (read-only): `D:\PS5-14.40\webkit-1400\src\WebKit-1400\WebKit-1400`, version `616.1.27.211.1` (`Configurations/Version.xcconfig`).
Upstream comparison: `https://raw.githubusercontent.com/WebKit/WebKit/main/...` (fetched during the review; this is current `main`, not the 2023 snapshot).

Verification status: **static review only.** Nothing was built or run. Every candidate below was confirmed by reading the code and, where noted, by comparing against upstream `main`. The JS snippets are triage repros for the defect; they were not executed. Bug-tracker IDs for the upstream changes were not identified.

---

## 1. Prioritized candidates

### 1.1 [HIGH] Copy-on-write array growth exposes uninitialised vector slots as JS values

**Where**
- `runtime/JSObject.cpp:1673-1686` - `JSObject::convertFromCopyOnWrite`. Line 1682 allocates `newVectorLength` slots with `Butterfly::createUninitialized`. Line 1684 copies only the old `vectorLength()` slots. The tail `[oldVectorLength, newVectorLength)` is never written.
- `runtime/JSArray.cpp:563-586` - `JSArray::setLength`. The CoW cases fall through (line 565) into the grow path. Line 568 converts, then line 586 calls `ensureLength`.
- `runtime/JSObject.h:1119-1131` - `ensureLength` only bumps `publicLength` (line 1129) when `vectorLength` already covers the new length. It assumes that slots past `publicLength` are holes.
- `runtime/JSObject.cpp:3657-3661` - `ensureLengthSlow` converts a CoW array and returns early at line 3659 when there is room. No hole fill happens on this path.
- `runtime/ButterflyInlines.h:77-87` - `tryCreateUninitialized` calls `jsValueGigacageAuxiliarySpace().allocate` with no zeroing.

**Why it is a bug**
The sibling growth path does the right thing. `ensureLengthSlow` (`JSObject.cpp:3698-3702`) fills `[oldVectorLength, newVectorLength)` with holes (`PNaN` for doubles, `clear()` otherwise). `convertFromCopyOnWrite` has no equivalent loop. Upstream `main` has the same gap: its `convertFromCopyOnWrite` (lines 1872-1876 upstream) still memcpys only the old vector, and I found no clear loop anywhere in that function body. Upstream `ensureLength` (`JSObjectInlines.h:1331-1344`) is unchanged.

So after `a.length = N` on a CoW literal, with `3 < N <= newVectorLength`, `publicLength` covers slots that were never written. Those slots are read as ordinary elements (`canGetIndexQuickly` only checks `i < publicLength`). Their contents are whatever the auxiliary allocator returned: stale JSValues or pointers from freed objects. The GC also visits them as part of `publicLength`.

**Impact**
Uninitialised heap words become JS values. That can leak internal pointers as numbers or objects, and can cause type confusion or GC crashes. Reachable from any page, interpreter only, no JIT or WASM needed. Probabilistic: fresh pages may read as zero, reused allocations will not.

**Repro (triage only; expected output in a fixed build is `undefined undefined undefined`)**
```js
// Copy-on-write literal; vector is 3 elements and grows on first length change.
const a = [1, 2, 3];
a.length = 6;                    // convertFromCopyOnWrite + ensureLength(6), no hole fill
print(a[3], a[4], a[5]);         // should be undefined x3; reads uninitialised slots here

// Variants that reach the same code:
const b = [1, 2, 3]; b[0] = 9; b.length = 6;   // write-triggered conversion first
const d = [1.5, 2.5, 3.5]; d.length = 6;        // ArrayWithDouble: expected holes are PNaN
print(d[3], d[4], d[5]);
```

**Suggested fix**
After the memcpy at `JSObject.cpp:1684`, fill `[oldVectorLength, newVectorLength)` with holes, using the same loop as `JSObject.cpp:3697-3703`. For doubles use `PNaN`; otherwise use `clear()`.

---

### 1.2 [HIGH for robustness, crash class] Proxy handler-trap cache dereferences a null prototype via an ASSERT-only cast

**Where**
- `runtime/ProxyObject.h:153-156` - `isHandlerTrapsCacheValid`. Line 155: `return handler->structureID() == m_handlerStructureID.value() && asObject(handler->getPrototypeDirect())->structureID() == m_handlerPrototypeStructureID.value();`
- `runtime/JSObject.h:1390-1395` - `asObject(JSCell*)` checks only `ASSERT(cell->isObject())`. In release it is an unchecked `jsCast`.
- `runtime/ProxyObject.cpp:107` - cache-hit path in `getHandlerTrap`. Callers reach `isHandlerTrapsCacheValid` from `getHandlerTrap`, `forwardsGetOwnPropertyNamesToTarget` (`ProxyObject.cpp:1008`) and friends.
- `runtime/ProxyObject.cpp:123-129` - cache fill. Line 123 tests `handler->type() == FinalObjectType && !handler->structure()->isDictionary() && handlerPrototype.inherits<ObjectPrototype>()`. **There is no `hasMonoProto()` test.**

**Why it is a bug**
The cache is keyed only on the handler's StructureID, and it assumes that a matching StructureID implies the same prototype. That holds for mono-proto objects, because `JSObject::setPrototypeDirect` (`JSObject.cpp:1975-1978`) allocates a new Structure. It does **not** hold for poly-proto objects (for example `new F()`, which `CommonSlowPaths.cpp:190` creates). For those, `setPrototypeDirect` takes the `putDirectOffset(knownPolyProtoOffset, ...)` branch (`JSObject.cpp:1982-1983`) and keeps the Structure. A later `Object.setPrototypeOf(handler, null)` then leaves the StructureID unchanged while the prototype becomes `null`. `asObject(null)` then reads from the non-pointer value `0x2`.

Upstream `main` has this fix. `ProxyObject.cpp` on main, cache-fill around line 129, reads:
`handler->structure()->hasMonoProto() && !handler->structure()->isDictionary()` with the comment *"isHandlerTrapsCacheValid treats a matching handler StructureID as proof that the prototype is unchanged, which only holds for mono-proto: setPrototypeOf on a poly-proto object keeps its structure."* The fork is missing the `hasMonoProto()` test.

**Impact**
Null-page dereference, so a crash from a page. Denial of service at minimum. The `asObject` check being ASSERT-only means the bad value is used silently in release.

**Repro (triage only, static reasoning, not run)**
```js
function F() {}
F.prototype = Object.prototype;   // poly-proto objects from new F() inherit Object.prototype
const h = new F();                // FinalObjectType, poly-proto Structure
const p = new Proxy({}, h);
p.foo;                            // fills m_handlerStructureID / m_handlerPrototypeStructureID
Object.setPrototypeOf(h, null);   // poly-proto: StructureID unchanged, prototype slot becomes null
p.foo;                            // isHandlerTrapsCacheValid -> asObject(null) -> bad read
```

**Suggested fix**
1. Add `handler->structure()->hasMonoProto()` to the cache-fill condition at `ProxyObject.cpp:123`, as upstream does.
2. Make `isHandlerTrapsCacheValid` robust regardless: check `handler->getPrototypeDirect().isObject()` (or `hasMonoProto()`) before `asObject`. This turns an ASSERT-only assumption into a real check.

---

### 1.3 [LOW, integrity only] `Error.stackTraceLimit` is updated only by `put` and `deleteProperty`

**Where**
- `runtime/ErrorConstructor.cpp:73-89` - `ErrorConstructor::put` updates `globalObject()->setStackTraceLimit(...)`.
- `runtime/ErrorConstructor.cpp:91-100` - `deleteProperty` resets it.
- There is no `defineOwnProperty` override, so `Object.defineProperty(Error, "stackTraceLimit", ...)` changes the stored property but not the limit the VM uses (`Error.cpp:166-171` reads `globalObject->stackTraceLimit()`).

**Repro (triage only, not run)**
```js
Object.defineProperty(Error, "stackTraceLimit", { value: 0 });
Error.stackTraceLimit;            // 0
new Error("x").stack;             // still contains frames: the limit was not applied
```
Not a memory-safety issue. Listed because it is a state inconsistency that a fix for 1.2 may want to cover too.

---

### 1.4 [LOW, hardening only] `ErrorInstance::computeErrorInfo` lacks the `DeferGCForAWhile` guard that upstream has

**Where**
- `runtime/ErrorInstance.cpp:231-256` - `finalizeUnconditionally` calls `computeErrorInfo` during GC. `computeErrorInfo` (line 247) has only `ASSERT(!m_errorInfoMaterialized)` (line 249), and no `DeferGC`.
- Upstream `main` (`ErrorInstance.cpp` around lines 330-342) adds `DeferGCForAWhile` and documents that `Heap::runEndPhase` can call this function.

**Assessment: ruled out as exploitable in this snapshot.** I followed the whole path and found no allocation or GC entry in it:
- `Interpreter::stackTraceAsString` (`interpreter/Interpreter.cpp:469`) builds `WTF::String` objects only.
- `StackFrame::toString`, `functionName` and `sourceURLStripped` (`runtime/StackFrame.cpp:61-140`) do not allocate. `functionName` is guarded by `m_callee->isObject()` (line 109).
- `getCalculatedDisplayName` (`runtime/JSFunction.cpp:507-533`) uses `getConcurrently` and `nameWithoutGC`.
- `getLineColumnAndSource` (`runtime/Error.cpp:182-201`) allocates no GC cells.

So the re-entrant second `computeErrorInfo` described in the research notes cannot happen here. The `m_stackTrace` lifetime is also sound. `finalizeUnconditionally` runs before sweep, and `materializeErrorInfoIfNeeded` skips a second compute because `m_stackTrace` is already null. Adding `DeferGCForAWhile` is still good defensive practice if anything allocating is added later.

---

### 1.5 [Ruled out] JSFunction `prototype` handling

**Where**: `runtime/JSFunction.cpp:343-477` and `runtime/JSFunction.cpp:649-660`.

**Assessment**: sound for this snapshot.
- `mayHaveNonReifiedPrototype()` (`runtime/JSFunctionInlines.h:213-216`) checks `!isHostOrBuiltinFunction()` before `jsExecutable()`, so the unchecked executable access is safe.
- The `ASSERT(!isClassConstructorFunction())` calls at lines 355, 406 and 635 are debug-only. Class constructors have their prototype defined from bytecode through `defineOwnProperty`, and that reifies it before any `put` can see it lazy.
- Upstream `main` has the same structure with minor reshuffling. I found no behavioural difference that matters.

---

## 2. Special attention

### 2.1 ASSERT-only type checks on raw-cell-to-object conversion

The release-visible checks are `RELEASE_ASSERT` and `jsSecureCast` (`runtime/JSCast.h:261-267`, which uses `RELEASE_ASSERT_WITH_SECURITY_IMPLICATION`). `asObject` and `jsCast` are not release-checked.

Web-reachable sites I checked:

| Site | Check | Status |
|---|---|---|
| `runtime/ProxyObject.h:155` (`asObject(handler->getPrototypeDirect())`) | ASSERT-only through `JSObject.h:1390-1395` | **Defect, 1.2** |
| `runtime/ProxyObject.cpp:1008` (`asObject(handler)`, in `forwardsGetOwnPropertyNamesToTarget`) | guarded by `handler.isNull()` at line 1005 | OK |
| `runtime/ErrorInstance.cpp:202` (`jsCast<JSObject*>(currentObj)`) in `sanitizedNameString` | guarded by `isCell()`; prototype chain is object or null | OK (invariant holds) |
| `runtime/StackFrame.cpp:110` (`jsCast<JSObject*>(m_callee)`) | guarded by `m_callee->isObject()` | OK |
| `runtime/JSCell.cpp:156, 167, 178` (`jsSecureCast`) | release check | OK |
| `dfg/DFGOperations.cpp:108, 145, 165` | `RELEASE_ASSERT` | OK (JIT only) |
| `runtime/JSObject.cpp:1969-1973` (`setPrototypeDirect`) | ASSERT, then "conservative hardening" return for non-object/non-null | OK |
| `API/JSCallbackObjectFunctions.h`, `API/JSValueRef.cpp:77`, `API/JSAPIValueWrapper.h:57` | ASSERT-only | Not reachable from web content |
| `runtime/JSWeakValue.h:57, 69` | ASSERT-only accessors | Internal; not reached by web-controlled input I could find |

Only 1.2 is a concrete release-mode issue. The general pattern (`asObject` on a value whose type was established by an invariant, not a check) is worth a follow-up audit.

### 2.2 Uninitialised memory or internal values reaching JS

Allocation sites that skip zeroing, and what I found:

| Site | Result |
|---|---|
| `runtime/JSObject.cpp:1673-1686` `convertFromCopyOnWrite` tail | **Defect, 1.1** |
| `runtime/JSObject.cpp:1358-1387` and callers `1453`, `1511`, `1545` (`constructConvertedArrayStorageWithoutCopyingElements`) | All callers fill every slot up to `vectorLength`. OK |
| `runtime/JSObject.cpp:3689-3703` `ensureLengthSlow` | Fills the tail with holes. OK |
| `runtime/JSObject.cpp:3932` `reallocateAndShrinkButterfly` | Copies the old butterfly including payload; no exposure |
| `runtime/JSArray.cpp:41-70` `tryCreateUninitializedRestricted` | Initialises the tail (PNaN / empty) and the callers fill the head under `ObjectInitializationScope`. Sampled: `ArrayPrototype.cpp:1620`, `JSArray.cpp:763, 789, 1354`, `ObjectConstructor.cpp:482, 527, 581`. OK as sampled |
| `runtime/ArrayBuffer.cpp:119-145` `ArrayBufferContents::tryAllocate` | Zeroes only when `ZeroInitialize`. `createUninitialized` (`ArrayBuffer.cpp:270`) is `DontInitialize`. Used only by typed-array paths that fill (see next rows) |
| `runtime/JSGenericTypedArrayViewPrototypeFunctions.h:701` (`toReversed`), `725` (`clone`), `778` and `810` (`fromFast`) | Every element returned is written. OK |
| same file, `860` (`slice`, species path) | Returned `result` is fully copied. If the source shrinks during species construction, the `updatedLength` / OOB check throws first. Not reachable; the `ASSERT(result->length() >= length)` at the same site is ASSERT-only hardening |
| same file, `1057` (`with`) | Loop writes all `thisLength` elements. OK |
| `runtime/JSGenericTypedArrayViewConstructorInlines.h:93, 163, 221` | Not fully read. Worth a follow-up |
| `html/canvas/CanvasRenderingContext2DBase.cpp:2295-2320, 2430-2456` (`createImageData`, `getImageData`) | `createImageData` zeroes explicitly (`initializeEmptyImageData`). `getImageData` returns the copied `ByteArrayPixelBuffer` only when it is valid, otherwise an exception. OK |
| `runtime/JSString.cpp:241, 255`, `runtime/JSStringInlines.h:92`, `runtime/JSStringJoiner.cpp:100` (`StringImpl::tryCreateUninitialized`) | Not read in detail. Worth a follow-up |

Internal addresses as JS numbers or strings: the only path I found is 1.1 (raw slot contents become JS values). I did not find any routine that formats cell addresses into JS-visible numbers or strings in these areas.

---

## 3. Checked and ruled out (summary)

- ErrorInstance / stack materialisation re-entrancy (1.4): no GC path in this snapshot.
- JSFunction prototype handling (1.5): guards present.
- `Error.stackTraceLimit` setter re-entrancy: `ErrorConstructor::put` does no user code between the limit update and `Base::put`. Only the integrity mismatch in 1.3.
- Structure change on prototype change: `changePrototypeTransition` (`runtime/Structure.cpp:658-673`) allocates a new Structure for every mono-proto prototype change, so the StructureID changes. I did not check StructureID reuse after GC in depth; the Proxy handler cache's `WriteBarrierStructureID` fields are visited (`ProxyObject.cpp:1296-1297`), which keeps the cached Structures alive.
- ProxyObject cache-hit path `ProxyObject.cpp:107-112`: relies on the same StructureID invariant as 1.2, so it is covered by 1.2.
- Butterfly / ArrayStorage conversion helpers: all fill their slots (see 2.2).

## 4. Not verified / limitations

- Nothing was built or executed. All repros are static and need a debug or release JSC build with an interpreter-only configuration to confirm. For 1.1, the outcome depends on allocator state, so a reliable check needs a debug build with a poisoning allocator, or ASan-style instrumentation.
- The upstream comparison used `main` (2026). The fork is 2023-era, so I did not establish which upstream commit (if any) introduced each change, and I did not identify bug-tracker numbers.
- I did not confirm that `a.length = N` reaches `JSArray::setLength` on every interpreter path. The code path looks correct, but it should be checked when running the repro.
- Remaining unread sites (typed-array constructor inlines, `StringImpl::tryCreateUninitialized` callers) are listed in 2.2 and were not reviewed in full.

## 5. Reporting

If this fork ships to users, route 1.1 and 1.2 through WebKit's security process rather than a public issue. Both are memory-safety-adjacent and reachable from ordinary page content.
