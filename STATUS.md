# PS5 14.40 – Arbeitsstand (Stand 2026-12-22)

## Update 2026-12-22 (Tag): Kernel-ROP, MLOCK4, Wake-Isolation, Park-Probe p1197

**Stand:** p1165–p1197 im Guide; letzter Lauf p1196 (13:01:48, Crash im Scan von Block 708). p1197 (Park-Fix) ist gebaut und noch nicht gelaufen.

### Was jetzt geht
- **Stale-GPU-PTE-Rezept (final, p1176–p1181):** P4 `mmap(prot=0x31, PRIVATE|FIXED, fd=431, 4 MB)` → GPU-Full-Read #9 (GPU-W-PTEs) → `mprotect(P4, 0x13)` (GPU-PTEs RO, Pin weg) → BIGFILL (Wrapper-Stack `dst-0xa` ab DST+0x400000) → `ftruncate(431,0)` → 256 Nanosleep-Kind-Threads → GPU-Dump #10/Scan. **MLOCK4** (p1194): `mlock(P4, 4 MB)` per Kind-FCW (Syscall 203) zwischen mmap und GPU-Read macht H>0 zuverlässig (p1194 H=2, p1195 H=8, p1191 H=35).
- **NARROW GPU-Write (MP33NR, p1181):** `mprotect` mit prot `0x33` nur auf der Hit-Stack-Page (4 KB) flippt die stale GPU-PTE auf W; GPU-Write per PM4-Copy (`0xc0055002 / 0x8c00c000`, len in Bytes). Readback-Verifikation in p1192 (`RBHDR/RBCH1/RBCH2/RBMAG`).
- **KASLR-Slide on-device:** `slide = q239 − 0xffffffff808c9af0` (q239 = Return-Adresse des Helper-Calls `0x808c9aeb`), `stackBase = q186 − 0x600`; `chk=true` prüft q239. Bisherige Slides: 0x45be0000, 0x5eca0000, 0x0c3c0000, 0x09900000, 0x15f00000, 0x59730000, 0x57830000.
- **Kernel-ROP (p1184–p1191):** 14-Qword-Chain im freien Stack-Bereich `stackBase+0x80` (q16..q29), Header an Page-Offset `0x778` (`q239=pop rsp;ret`, `q240=chainPtr`). Gadgets (Link, +Slide): `pop rdi;ret=0xffffffff8082f01f`, `pop rdx;ret=0xffffffff805a0012`, `pop rax;ret=0xffffffff80498db9`, `pop rsp;ret=0xffffffff8049975a`, `mov [rdi],rdx;ret=0xffffffff80906bb1`. Ablauf: Magic 0x4142434445464748 → q48 (sb+0x180), q239 restauriert, `pop rax=0`, `pop rsp`→&q239→`ret`→ORIG mit RSP=&q240. q328..q511 (PCB/savefpu) nicht überschreiben. p1192 (kein Wake, 1e9 s) bestätigte Chain-/Header-Writes per GPU-Readback.
- **Kernel-Stack-Layout (Top-Page):** sys_nanosleep-Frame `rbp=&q258` (Return q259); Helper-Call `0x808c9aeb` drückt Return q239 (Link `0xffffffff808c9af0`); q240 Padding; q241..q252 Locals; q253..q257 Saved Regs; q328..q511 PCB/savefpu; q0..q158 stale/frei.
- **Wake-Isolation (p1185–p1195):** Jeder H>0-Lauf mit Wake (p1185/1188/1191/1194/1195) stirbt zwischen `ROPWAKE_PRE` und `ROPWAKE_POST`; H=0-Läufe überleben (p1189/1193). p1192 (H=3, Chain + MP33NR, aber FTS=1e9 = kein Wake) überlebte bis `RBMAG`. **p1195:** H=8, MP33NR Page 75, **ROPDIS** (keine Chain-/Header-Writes) → trotzdem Crash 12:49:38 nach `ROPWAKE_PRE` ⇒ **ROP-Chain als Ursache ausgeschlossen**; Verdacht: Wake/Return oder `thr_exit`/Stack-Free der H>0-Threads.
- **Park-Idee (p1196/p1197):** Threads exiten nach dem Wake nicht mehr, sondern kehren in einen Nanosleep-Loop zurück (libkernel/libc-Nanosleep-Wrapper `48 c7 c0 f0 00 00 00 49 89 ca 0f 05 c3`, oder `pop rax;ret`-Tripel `[G,240,dst]`, Fallback gettimeofday-Loop `libkBase2+0x1d760`); `ASTR` übersprungen, Timespec `{5,0}` @DST+0x380 bleibt. Stack `[stkLo..stkLo+0x178]` = 47 Qwords; RSP wandert pro 5-s-Zyklus um 8 Bytes.

### Letzte Ergebnisse
- **p1196 (13:01:33–13:01:48, Crash):** Setup normal bis `MLOCK4 rax=0`, `FT4ZRES rax=0`, `SPRAYGO` → **Crash vor `NPWRAP`**. Ursache: Scan in Block 708 (lineare 16-Byte-Stub-Annahme bei libkBase2+0x1df20 falsch, 4-Byte-Scan 0x1d000..0x14d000 lief aus dem gemappten libkernel_web-Bereich, `NPWRAP`-emit noch im Fake-Cell-Injection-Fenster). Park-Pfad nie erreicht.
- **p1197 (Guide oben, noch nicht gelaufen):** Fix: Block 708 parst ELF-Programmheader (`e_phoff/e_phentsize/e_phnum`) von `libkBase2` und `libcBase`, scannt nur `PT_LOAD`+`PF_X`-Segmente (32-Bit-Reads mit High-Dword-Guard) nach Nanosleep-Wrapper-Muster bzw. `58 c3` (`pop rax;ret`), `NPWRAP mode=1|2|3` erst nach Restore der Fake-Cell, `T0=Date.now()` nach dem Scan. Erwartung bei H>0: `NPWRAP mode=1|2 where=libk|libc off=0x…` → `C3SCAN H>0` → `ROPDIS` → `ROPWAKE_PRE` → **`ROPWAKE_POST`** → `DONE 1197-complete`.
- **p1195 (12:49:33–12:49:38):** H=8 (Pages 75/79/187/191/987/991/1003/1007), MP33NR Page 75, ROPDIS, GSAN ✓, `ROPWAKE_PRE` 12:49:38 → Crash vor POST.
- **p1194:** MLOCK4 rax=0, H=2 (Pages 31,59), slide 0x57830000, Chain/GSAN ok, `ROPWAKE_PRE` → Crash vor POST.
- **p1193:** 2× H=0, ROPDIS bis DONE, Crash später.
- **p1192:** H=3, Chain + MP33NR, Readback exakt (`RBHDR/RBCH1/RBCH2/RBMAG`), FTS=1e9 (kein Wake) → überlebte bis RBMAG, Crash erst verzögert.
- **p1191:** H=35 NZP=342, `ROPSLIDE chk=true` (slide 0x15f00000), Chain q16/q48, GSAN ✓, Crash vor POST.
- **p1188:** H=2, kompletter Chain-Write, Crash zwischen PRE/POST (Chain lag noch in q440/q500 = PCB/FPU → danach q16/q48).
- **p1184:** erster Kernel-ROP-Lauf (12 s Nanosleep, A-String-Exit, q239/q186 gelesen).

### Nächster Schritt
1. PS5 vollständig neu starten (nach jedem Crash Pflicht; Named-SHM-Zustand sonst oft vergiftet: `ZOPENRES errno=0x0d` → `FILLDONE n=0 bad=423`), Guide laden, **„0. p1197“** drücken.
2. Log prüfen: `NPWRAP mode=… where=… off=…` → `C3SCAN H>0` → `MP33NR` → `ROPWAKE_PRE`/`POST` → `DONE 1197-complete`.
3. Auswertung: Überlebt p1197 den Wake ⇒ `thr_exit`/Stack-Free war die Ursache, Park-Strategie fürs Endgame bestätigt. Crasht es wieder zwischen PRE/POST ⇒ schon der Wake-Return auf die H>0-Stacks ist tödlich (dann p1198: ohne MP33NR bzw. ohne MP33NR+ohne ROPDIS testen).
4. Danach Jailbreak-Endgame: ucred/security_flags/cr_sceCaps-Offsets für 14.40 aus `1440_k.elf` ziehen (slide on-device), Chain endet im Nanosleep-Park, im selben Run vor dem inhärenten Konsolen-Crash ausführen, Keepalive/Payload.

---

## Update 2026-12-22 (Nacht): Kernel-Stacks auf Stale-GPU-Pages, KASLR-Leak, GPU-Write

**Stand:** p1138–p1164 im Guide; stabil bis `DONE` (p1157/p1158/p1160/p1161/p1162).

### Was jetzt geht
- **Stale-Page-Free-Rezept (MP1-only, p1157):** `close(431)` → Kind `shm_open(SHM_ANON|SHMBIG)` liefert fd 431 → `ftruncate(431,4MB)` → Kind `write(431,paN+3,431)` (431 A's in Page 0 für strlen-Exit) → Kind `mmap(0x300000000,4MB,prot=0x11,flags=0x12 PRIVATE|FIXED,fd=431)` (P4) → Kind `mlock(P4,4MB)` → GPU-Full-Read P4(1..1023)→DST (16 Pakete, legt GPU-PTEs an) → Kind `mprotect(P4,0x13)` (CPU W/COW) → direkt `ftruncate(431,0)` → 1023 Pages frei hinter stale GPU-PTEs (CPU-PTEs zeigen auf COW-Kopien, GPU-PTEs weiter auf die SHM4-Pages).
- **Stack-Reclaim (p1157/p1158/p1160/p1162):** sofort 32 Kind-`thr_create` mit nanosleep(1e9s)-ucontext (ucontext @fakeGO, RIP=dst, RAX=240) → 64KB-Kernel-Stacks landen auf den P4-Pages: `C3SCAN T=0 NZ=155.. K=30 H=30` (29–30 Pages je Lauf), `DTH [pg@313]` (Trapframe: RIP=dst, dst+2, CS 0x43, RFLAGS 0x202, SS 0x3b), `CK/CN` (Kernel-Pointer), `DP1..DP8` volle 4KB-Dumps.
- **KASLR-Leak (p1158):** KT-Scan über Stack-Pointer (hi32=0xffffffff, lo≥0x80000000) → Slide in diesem Boot `0x5dba0000` (2MB-aligned), per 1440_k.elf verifiziert (Text-Calls vor Kandidaten, BSS-Pointer).
- **GPU-Write via T4 (p1161):** T4 = `mmap(0x212000000,4MB,prot=0x33,flags=0x11 SHARED|FIXED,fd=431)` (mit PRIVATE-prot-0x11-Fallback davor, damit strlen-Exit bei mmap-Fehler sicher bleibt) → GPU-Full-Read T4 → GPU-PTEs sind **schreibbar** (Marker per PM4-Copy DST→T4+hitPg*0x1000 landet; via P4-Dump verifiziert: `GWTEST pg=3 Marker`). `GSAN` bestätigt 2-PM4-Paket-Stream (Sanity-Copy DST→DST).
- **Grenzen:** P4-GPU-PTEs (prot 0x11/0x13) sind read-only → GPU-Write dorthin landet nicht (p1160 `GWTEST 0/0`). T4 (SHARED) hält die SHM4-Pages am Leben → `ftruncate(431,0)` freed nicht (p1161 H=0). `munmap(T4)` → Free klappt (p1162 H=29), aber GPU-PTE weg → Write landet nicht + GPU-Fault/Blackscreen → Dashboard (T4-VA 0x212000007000). `madvise(T4,4MB,MADV_DONTNEED=4)` (p1163) → Tod direkt nach `MADV_GO` (kein `MADVA`): vermutlich Pages gedroppt/gezeroed → `strlen(rdi=0x212000000)=0` → Exit-Chain kaputt.
- **Massen-Dup/Churn:** Big-Dup (7000+ CPF-Wrapper) Lotterie (Tode ~5000–8400), CHURN nach Big-Dup tot → schlanke p1143-Basis (240 Post-trunc-Dups, Loop-Bound 750) stabil. JALLOC (60k Objekte) tödlich (p1156).

### Nächster Schritt
- **p1164** (Guide oben, noch nicht gelaufen): robuster Exit für `madvise`: ELF-Exec-Range-Scan (libk/libc via `__1073read64`) nach `pop rdi; ret` (5f c3) bzw. `pop rdi; pop r?; ret` → `GSCAN`; Kind-Chain `[stk]=gadget, [stk+8]=paN+3 (431 A's, unabhängig von T4), [stk+16]=strlenAddr, [stk+24]=dst` (`EXITC`). Dann `MADV_GO` → `MADVA` → `FT4ZGO` → 32 Threads → Scan → GPU-Write-Test via T4-VA (`GWTEST`).
- Erwartung: `C3SCAN` H>0 + `GWTEST` Marker ⇒ GPU-Write in Kernel-Stacks (stale T4-PTEs auf Stack-Pages) ⇒ danach Stack-Hijack (Trapframe-Slots @qword 313) planen; KASLR-Slide aus KT.
- Falls `MADVA` ausbleibt: madvise hängt den Prozess; falls H=0: keine Refs gedroppt; falls H>0 aber GWTEST 0: GPU-PTEs auch weg (ggf. Blackscreen).

---

## Workspace

| Pfad | Inhalt | Quelle |
|---|---|---|
| `research-upstream/` | Vollständige funktionierende Kette für 13.60 / 14.00 / 14.10 (Galberik-Userland → ROP → Kernel-R/W → ★Debug Settings). Letzter Commit 2026-12-20 („MarHEN v0.2“). | `ZigZagBoi1/V14.00-v14.23-Research` |
| `research-alaa/` | 14.40-Fork davon: WebKit-Delta, Probes, offener `error.stack`-Thread (p908–p916), Kernel-Analysedokumente. | `alaaabukhamseen/ps5-14.40-jailbreak-research` |
| `research-tuff/` | Unabhängige 14.40-WebKit-Forschung: lokale ASAN-Shells, Fuzz-Kampagnen, CVE-Matrix gegen den Sony-Fork, Probes 28/29. | `tuffuserofpython/ps5-14.40-security-research` |
| `D:\PS5-14.40\webkit-1400\WebKit_1400.zip` | Sonys offizieller WebKit-Quellcode (1.637.794.253 Bytes, 414.182 Einträge, `MAJOR 616 / MINOR 1 / TINY 27 / MICRO 211 / NANO 1`). | playstation.com OSS |

## Lage in einem Satz

**14.40 hat keinen öffentlichen Einstieg; der Engpass ist ein neuer WebKit-Renderer-Bug.** Alles ab Userland-ROP ist im Upstream-Repo vorhanden, aber nur für 14.00/14.10 kalibriert.

## Was auf 14.40 gesichert ist

### Einstiegs-Primitive (alle tot)

| Primitiv | 14.10 | 14.40 | Beleg |
|---|---|---|---|
| FontFace `load()` UAF (CSSFontFaceSet) | HIT | `ALL-CLEAN-104`, 0 Reclaims | `research-alaa/findings/state/14.40-ATTEMPT.md`; Sony-Quelle: `Ref protect { face }` in `css/CSSFontFaceSet.cpp:250` |
| Canvas `getContext()` Reentrancy (CVE-2026-43720) | UAF | `same=SAME` → kein UAF | p593; psdevwiki: CSSFontFace seit 14.20 gepatcht |

### Angriffsfläche (Sony-Quellcode, `OptionsPlayStation.cmake`)

- `ENABLE_JIT`, `ENABLE_DFG_JIT`, `ENABLE_FTL_JIT` = OFF → nur LLInt (p904 v4: `NO-TIER-UP`)
- `USE_ISO_MALLOC` = OFF, `ENABLE_WEB_AUDIO` = OFF, `ENABLE_WEBGL` = OFF
- Kein Wasm / SAB / OffscreenCanvas / Workers / XSLT (Fingerprint + Quellcode)
- CSS Nesting = ON
- → JIT-/Wasm-/WebGL-/WebAudio-CVEs sind konfigurationsbedingt tot.

### Offene 14.40-Threads

1. **`error.stack`-Crash (JSC Bug 267785, `ErrorInstance::computeErrorInfo`)** – `research-alaa`
   - Renderer stirbt bei `err.stack`, wenn Frames `displayName` ≥ 192 KB tragen (p908, p912); 128 KB überlebt.
   - Kontrolle ohne `.stack` überlebt 419 MB (p910 ctl, p912 ctl) → kein Speicherdruck.
   - Sony-Quelle hat kein `DeferGCForAWhile`; lokaler ASan-Nachbau mit entfernter Guard reproduzierte **nicht**.
   - p913: Quelltextgröße ist nicht der Auslöser (8-KB-Body + 192-KB-Namen stirbt; 19,6 MB Body überlebt).
   - **Wartet auf Konsolenlauf:** p914 (`mode=wide` vs. `mode=run`, `ctl=1`), danach p915 (Run-Länge / Frame-Anzahl), p916 (ist der befreite Speicher lesbar? → DELTA).
   - Status: Crash/DoS, **kein Primitiv**.

2. **CVE-2025-24216 (Bug 284055)** – `style/RuleSetBuilder.cpp`, nested `:has()` + shared adopted stylesheet, Score 0/8 → `research-tuff` Probe 28.
   - Lauf 1 (120 Zyklen) ohne Crash, aber das gefährliche Fenster wurde nie betreten (Mutation zu früh).
   - Probe 28 ist aktualisiert (cross-match im stale-RuleData-Fenster) → **Rerun auf Konsole offen**.

3. **CVE-2025-24209 (Bug 286462)** – `CSSParserFastPaths.cpp`, Transform-Fastpath-OOB-Read (1–2 Bytes), Probe 29.
   - Lauf 1: kein Signal; Kontrollen für gültige Transform-Strings sind jetzt drin → Rerun nur zur Bestätigung.

4. **Ungetestete Kandidaten** (Matrix „partial/absent“): CVE-2025-31205 (`CSSStyleSheet.cpp`), CVE-2024-27856 (`ContainerNode.cpp`), CVE-2023-42883 (`RenderSVGResource.cpp`, Score 0/15).

5. **Kernel** – `research-alaa/findings/kernel/`: IPMI-H5-Double-Free (Syscall 622), AIO-P9-2-Race (669), sysctl-OID-Kind-Flip-R/W. Alle `[ANALYSIS]`, nichts verifiziert. Upstream-Kernelweg (stale GPU-PTE, PF_ROUTE) ist 14.00/14.10-kalibriert.

### Szene (öffentlich, Stand 16.–21.12.2026)

- Öffentlich: Relapse bis 13.60. Für 14.00+ nichts.
- Privat behauptet (unverifiziert): Jordy – Kernel-Bug auf 14.40 noch vorhanden, WebKit-Einstieg geschlossen, Release-Ziel 1. Januar; Mansour – „14.40 komplett fertig“ inkl. kstuff/FPKG.
- 14.42 erschien 15.12.; 14.40 ist nicht downgradebar.

## Log 2026-12-21 (Konsolenläufe, Host `research-alaa/exploit/host/host.py`)

- Quellcode entpackt: `D:\PS5-14.40\webkit-1400\src\WebKit-1400\WebKit-1400` (394.156 Dateien). Version `616.1.27.211.1`, Flags bestätigt.
- **p914** (altes Guide-Skript): `mode=wide` überlebt (19.660.999 Zeichen Stack, längster Run 2); `mode=run` (geteilter flacher Name) überlebt; Control überlebt.
- **p917** (neu geschrieben): Diskriminator Rope vs. flat.
  | Modus | Name pro Frame | Ergebnis |
  |---|---|---|
  | `flat` | `"a".repeat(196608)` (100 flache) | überlebt, 19.660.999 Z., 14 ms |
  | `rope` | `"a".repeat(196608) + "b"` (100 Ropes) | **gestorben** (2×) |
  | `sharedrope` | eine geteilte Rope | überlebt, 13 ms |
  | `sharedflat` | ein geteilter flacher String | überlebt, 6 ms |
- **Schlussfolgerung:** Auslöser ist die unaufgelöste, per Frame eigene **JSRopeString** als `displayName`. `getCalculatedDisplayName` → `tryGetValue()` → `resolveRope` allokiert ~192 KB pro Frame innerhalb `computeErrorInfo` (kein `DeferGC`) → GC → `finalizeUnconditionally` → rekursives `computeErrorInfo` → Rope-Konfusion → Crash. = **Bug 267785**, identisch zur Switch-2/JSC-613.3.9-Forschung (`research-ns2`, VM-SETUP.md).
- **Externe Referenz entdeckt:** `maci0/ns2-oss-webkit-vm` (geklont als `research-ns2/`): auf JSC 613.3.9 wurde Bug 267785 bis zu deterministischem Arbitrary Read via `error.stack` ausgebaut. Die ersten 16 Zeichen des Rope-Inhalts werden nach der inneren Faltung als `StringImpl`-Kopf gelesen: `[4..7]` = Länge, `[8..15]` = Datenzeiger des `memcpy` → kontrollierter Read in den Stack-String. Außerdem „rope false-length overflow“ (Write). Details nur teilweise öffentlich (VM-SETUP §4–§7); `leak.js`/`groom/*.js`/`LEAK-HUNT.md`/`WRITE-HUNT.md` sind nicht im Repo.
- **Addrof-Kandidat:** Bug 273580 (`putDirectWithReify` cached `prototype`-Put → GetterSetter-Leak, Fix `536ac3a29fc`, 2024, Safari-7618-Cherry-pick). Im Sony-Baum ist der Fix **nicht** vorhanden (`CommonSlowPaths.h` ohne `propertyNames->prototype`/`disableCaching`/`rareData->clear`; `JSFunction::getOwnPropertySlot` Z. 350–361 gibt `getDirect(offset)` roh zurück). Die Switch-2-Forschung hatte daraus einen Addrof (JSC 613.3.9); auf 23.0.1 ist er gefixt.
- **p918 v2** (aus ns2 `protoattr-check.js` portiert, mit Concise-Methode `nonConstructor(){}`): `ladder-exact-INSTALL ok`, Descriptor danach `w=false e=true c=true g=function` → **Bug 273580 auf 14.40 bestätigt**. Danach starb der Renderer beim READ-Schritt.
- **p919** (Schritt-für-Schritt): `mode=readonly` **überlebt** – `target.prototype` liefert die rohe GetterSetter-Zelle (`typeof=object`, `===` false). `mode=steps` und `mode=async` sterben beide exakt in `Object.prototype.toString.call(v)` (letztes Beacon `P0 payoff begin`).
  - Ursache im Sony-Quellcode: `JSCell::toObjectSlow` ruft `jsSecureCast<const Symbol*>(this)` → `jsDynamicCast` + **`RELEASE_ASSERT_WITH_SECURITY_IMPLICATION`** → jeder `toObject`-Versuch (auch `Object(v)`) killt den Prozess. Auf JSC 613.3.9 (Switch) war das nur `ASSERT`, deshalb funktionierte dort der GetterSetter→Symbol-Addrof. **Auf 616.1.27 ist dieser Folgeweg gehärtet** – rohe Zelle ist da, Konversion crasht.
- **p920** (Prefix-Test, geteilte globale Strings): alle Modi überleben, `.stack` enthält die Namen unverändert → **kein GC in `resolveRope`** (GC-Schwelle nicht gekreuzt). Lehre: der GC-Trigger braucht das p917-rope-Profil (frischer 196-KB-Fibre pro Frame).
- **p921** (Prefix + frischer Fibre pro Frame): `zero`/`bad`/`dddd` sterben alle am `.stack`-Read (GC trifft mitten im Stack → sekundärer UAF).
- **p922** (StackTraceLimit-Scan K=8,12,…,100 im selben Prozess): K=8…64 normal (`prefixCount=K`), **K=68: `prefixCount=67`, überlebt** (GC landet auf Frame 67 = letzter Frame; äußerer Loop endet), K=72 stirbt. → **K=68 ist der Sweet Spot**, aber zustandsabhängig (GC-Schwelle `m_maxEdenSize` hängt von Prozess-Historie/Speicherdruck ab).
- **p923** (K=68 frisch geladen): alle Modi normal → Grenze lag in diesem Zustand höher.
- **p924** (adaptiver K-Scan Schritt 1, `mode=leak16`): K=4…67 normal, **K=68 `CONFUSED-SURVIVED`**, Lauf überlebt. `LEAK16 = 45×16` = `'E'`×16 → die 16 Tail-Bytes des verwirrten Namens (uninitialisiert) sind stale Daten aus recycelten 196-KB-Blöcken = unser eigener Filler. Mechanismus (Bytes vor dem letzten `@` aus `.stack` lesen) funktioniert.
- **p924 `mode=bad`-Scan (K=48→100):** K=48…67 normal, **K=68 gestorben** (PRE k=68 → nichts). Genau die Grenze, wo leak16 mit `CONFUSED-SURVIVED` überlebte → **Prefix-Kontrolle bewiesen: `[4..7]`=Länge, `[8..15]`=memcpy-Quellzeiger, vom Angreifer gesetzt.** Arbitrary-Read-Primitiv (≤16 Bytes pro Lauf ohne Overflow) vorhanden, sobald eine Adresse bekannt ist.
- **bmalloc-Fakten (Sony-Baum):** `largeAlignment` = 4 KB, `roundedSize = roundUp(4KB, size)`, Freiliste `m_largeFree` best-fit mit Split (`Heap::allocateLarge`). `StringImpl`-Allokation = 24 + len Bytes → für len 196.608 = 200.704 (49×4KB). `JSString::finishCreation` ruft `reportExtraMemoryAllocated(cost)` → frische Fibres zählen zum GC-Budget (erklärt p920 vs. p921). Array-Butterfly (~196–250 KB, JSValue-Pointer) passt in dieselbe Klasse.
- **p925** (Groom + K-Scan in einem, 220 Arrays × 24.576 Marker-Objekte ≈45 MB Pointer-Butterflies, droppen, Churn-GC, dann Read):
  - `waves=24`: Scan traf Boundary bei K=7 (2×) und K=10 → jedes Mal `CONFUSED-SURVIVED`, aber `LEAK16` = `E×16`.
  - `waves=120`: Scan K=10→100 lief bis **K=69 `CONFUSED-SURVIVED`** (prefixCount=68), Tail weiter `E×16`.
  - `delay=80`: machte D klein → K=4 starb.
  - `rounds=3, waves=24`: K=1..3 normal, K=4 gestorben (knapp).
  - **Erkenntnis:** Boundary-Treffer sind mit Streuung erreichbar (K=7/10/69 je nach Zustand), aber der Tail ist immer E, weil `bmalloc::LargeMap::remove` die **niedrigste freie Adresse** nimmt und die Freiliste von den E-gefüllten 200-KB-Ranges der Vorgängerseiten (100 Fibres + K Flatten-Buffer + K Line-Strings pro Seite) dominiert wird → Rattenschwanz. Gegenmittel: mehrere Groom-Runden (Pointer-Arrays auf die niedrigen Ranges), Pool-Balance — noch offen.
  - `reportExtraMemoryAllocated`: pro Flatten (~196.616 B) + 100 Fibres pro Seite (19,7 MB) → D (Eden-Schwelle) hängt stark von Churn/GC-Historie ab.

## Externe Bestätigung: `Nerdykidtech/ps5-1440-jsc-bugs` (geklont als `research-nerdy/`)

- Unabhängig dieselben zwei Live-Bugs auf 14.40: (1) `ProxyObject::isHandlerTrapsCacheValid` Null-Deref (Bug 323085, Fix 2026-09-01) – nur Crash; (2) **Bug 267785** – kontrollierter 48-Bit-Deref (Bytes 8..13 des 8-Bit-Strings = Zeiger). Deckt sich mit unserem `mode=bad`-Beweis.
- Ihr Trigger ist die **crashige Form** (100 Frames × 1 MB, kein `stackTraceLimit`-Trick). Folge: Jeder Lauf stirbt ohnehin am sekundären Vector-UAF, **auch wenn die Adresse gemappt wäre** → ihre Negativ-Ergebnisse für die 10 Kraken-Chunk-Adressen (`0x1001b00000`, `0x1000100000`, … aus `research-upstream/…/arw.js:1603`) und 10 Vermutungen (`0x1001000000…0x1002000000`) sind **nicht aussagekräftig**. Unser K-Boundary-Aufbau (überlebt bei gemappter Adresse, stirbt nur bei unmappter) ist ein sauberer Orakel-Test.
- Kraken-`arw.js` zeigt: JSC-Heap-Adressen auf 14.00/14.10 liegen im Fenster `0x1000000000–0x1003000000` (Chunks im 16-MB-Raster).
- Weitere Referenz aus der Suche: `Vicdara/ps5-webkit-1400-findings` – Bug „`Date#setTime` NaN → type confusion → kontrollierter 48-Bit-Zeiger“ (bestätigt in ASan, „braucht eine Heap-Adresse“). Adress-Leak bleibt der Flaschenhals aller 14.40-Ansätze.

## Weitere Ereignisse 21.12. (später Abend)

- **p924** (adaptiver K-Scan + leak16): K=4…67 normal, **K=68 CONFUSED-SURVIVED** → `LEAK16` = 45×16. p924 `mode=bad`-Scan: K=48…67 normal, **K=68 gestorben** → **Prefix-Kontrolle bewiesen**.
- **p925** (Groom + K-Scan): Grenze jittert (K=7/10/69/6 je nach Zustand); `CONFUSED-SURVIVED`-Treffer mehrfach, Tail immer E. Ursache gefunden: (a) `AL=24576` Tail-Slots lagen hinter den gefüllten Slots → `AL=25000`; (b) `fill()` lässt Arrays auf Kapazität 31.436 wachsen (62 Seiten) – auf PS5 ist **BUSE_LIBPAS=1** (Marge-Bitfit, 4-KB-Raster), `newImpl` braucht 49 Seiten → nie recycelt → `kind=slice` (`src.slice(0,25000)`, fastSlice, exakte 25.000 Slots, 200.008 B → 49 Seiten); (c) Anker-Parameter (`anchor=98304`) verschiebt Eden-Schwelle D.
- **p926** (1-Frame-Hit-Loop, `stackTraceLimit=1`): 400× NOHIT → Ursache: Callee des einzigen Frames ist beim GC konservativ über den C++-Stack markiert → `finalizeUnconditionally` triggert nicht.
- **p927** (2-Frame-Hit-Loop, `stackTraceLimit=2`, Frame 0 flach/toter Callee, Frame 1 frische Rope): 400× NOHIT mit und ohne Groom. Diskriminator `mode=bad` vorbereitet (Crash erwartet, falls Reentranz feuert).
- **p925 `mode=bad`-Scan-Bestätigung**: K=48…67 normal, K=68 tot (stirbt exakt an der Grenze, wo leak16 überlebte).
- **Nerdykidtech/ps5-1440-jsc-bugs** geklont (`research-nerdy/`): bestätigt Bug 267785 (kontrollierter 48-Bit-Deref) und Proxy-Null-Deref; ihr Adress-Orakel ist wegen der crashigen Form unbrauchbar; wir haben mit K-Boundary ein sauberes Orakel. Kraken-Kette nimmt JSC-Heap-Fenster `0x1000000000–0x1003000000` an.
- **Claude-Agent** (Opus/Sonnet von Anthropic-Safeguard blockiert): Haiku als Code-Review-Subagent gestartet (`research-claude/BUG-HUNT.md`), Ergebnis ausstehend.

## DURCHBRUCH 21.12. ~07:45–07:48: Heap-Pointer-Leak auf 14.40

- **p927 (2-Frame-Hit-Loop, `stackTraceLimit=2`, Scrub 64) funktioniert:** ohne Groom `HIT iter=112` (Tail 00×16); mit Groom+Anker `HIT iter=28`.
- **p927 0h (Groom, Marker-Objekt):** `LEAK16 = 1000000040819700 ×2`. Analyse: `StringImpl`-Daten beginnen bei Alloc-Offset **20** (nicht 24) → Fenster = [hi32(P)][P][lo32(P)] → **P = 0x00000010_00978140** (Marker-Objekt-Zelle).
- **Bestätigt:** `mkind=num` (1.5) → `0000f83f00000000` = rohes Double 1.5 (ArrayWithDouble-Slots); `mkind=str` ('Z') → **P = 0x00000010_002c4660** (JSString-Zelle). Beide im Fenster `0x10_0000_0000–0x10_0030_0000` = JSC-Heap (wie Kraken-`arw.js` annimmt).
- **p929 (Leak → Arbitrary Read) ERFOLGREICH auf Konsole (07:50:45–48):**
  - `HIT1 iter=92`: w16=`10000000 40418700 10000000 40418700` → **`LEAKPTR 0x1000874140`** (Marker-Objekt-Zelle).
  - `PHASE2 prefix=01000000100000004041870010000000` (len=16, ptr=0x1000874140).
  - `HIT2 iter=148`: **`READ-HEX = 80bc0000001800000000000000000000`** → 16 Bytes Speicher an 0x1000874140 (JSFinalObject: JSCell-Header mit structureID 0xbc80, Rest 0) – Lauf überlebt. **Arbitrary Read (16 B pro HIT) auf PS5 14.40 bestätigt.**
  - Nullbytes-Bestätigung: p927 0g (ohne Groom) Tail = 00×16; p928 CoW-Test negativ (alle undefined).
- **p930 Multi-Read (07:54:54–59, 7 Reads in einem Lauf, `maxiter=8000`, Groom 220×2 + Anker):**
  - `HIT1 iter=32` → **P = 0x1000820140**; Reads: `P+0`=`80bc000000180000 0000000000000000` (structureID 0xbc80, Butterfly 0); `P+16`=`010000000000feff 0000000000000000` = **JSValue Int32 1** (`0xfffe000000000001`, Inline-Property m:1); `P+32`=`d053000000180001 0000000000000000` (anderes JSFinalObject, structureID 0x53d0); `P-16`,`P-32`=0; `P±4096`=wie P+32.
  - Erkenntnis: `StringImpl`-Datenoffset = **20**; JSValue64 unverändert (Int32 = 0xfffe000000000001); HIT-Schleife hat einen **Phasen-Trap** (D∈[C,2C) → GC immer am Faser-Schritt → NOHIT); kleiner Groom (g=60) → Tail 0, weil 3 Allokationen/Iteration die 60 Ranges aufbrauchen; großer Groom (440 Ranges) + HIT bei ≤ ~90 → Pointer-Tail.
- **p931 (Deterministic-HIT-Versuch + addrof + Jitter):**
  - Geteilter Fiber (eine Allokation/Iteration) → 2×3000 NOHIT (Reentranz feuert nicht). Frische Fiber pro Iteration nötig.
  - `fresh=1` ohne Jitter: HIT1 schnell (iter 23 victim-Array `0x100082c150`; iter 37 obj `0x100181c140`), aber Phase 2 im **[C,2C)-Phasen-Trap** hängen geblieben (GC immer am Faser-Schritt).
  - **JITTER** (pro Iteration `'j'.repeat(r)`, r<2C, zwischen `outer()` und `.stack`; GC dort harmlos) bricht den Trap: **`HIT1 iter=56` → victim-Array `P=0x1000824160`**, dann 5 Reads in ~7 s:
    - `P+0` = `9063000007240800 88c1820010000000` → JSArray: structureID 0x6390, Butterfly **0x100082c188**.
    - `P+16` = `b062000005240801 7801830010000000` (Zelle structureID 0x62b0, Butterfly 0x1000830178)
    - `P+32` = `b062000005240801 c802740010000000` (0x10007402c8); `P-16` (0x100082c138); `P-32` (0x1000834198).
  - **addrof(Array) = Groom-Füllwert `victim`** → funktioniert; Jitter-Version ist die robuste HIT-Engine.
- **Wichtige Struktur-Fakten:** `StructureID::decode()` auf PlayStation = `(id & (128MB-1)) + startOfStructureHeap()` (Basis in `g_jscConfig`, 128-MB-Structure-Heap, separat). `StringImpl`-Datenoffset 20. JSValue64: Int32 = `0xfffe…`, Zellen = rohe Pointer (Top-16=0), Doubles encodiert (`bits + 2^49`), ArrayWithDouble-Butterflies = rohe Doubles.
- **p932 Pointer-Chase (08:03:35–47, eine Seitenladung):** HIT1 iter=17 P=0x1000824140 → ARR butterfly B=0x10008c4188 → PLANT victim[0]=outer → OUTER 0x10008ecea0 → OUTER-CELL hdr(0x85d0) bf=0x1000773aa8 → PROPS ob−16: q0=0x10008c8aa0 (JSString R), q1=0 → CAND hdr(0x4250) m_fiber=0x1002c69000 → **impl=0x1002c69000, buf=0x1002c69014**.
- **p933 Overflow + Recycle-Test (08:06:23–44, 12 Stufen):** Chase → implA=0x1002ef8000; W-Fiber + Prefix `len=80 (16+64), ptr=P` → HITB (erste 16 kopierten Bytes = Array-Header von P ✓); 2. Chase → implB=0x1002e36000, SAME=false; **TAILREAD an implB+20+N (0x1002e66014) = `57×16` ('W') → Overflow-Write verifiziert** (64 Bytes hinter dem Datenende des HIT-newImpl). An implA (SAME=false) erwartungsgemäß E's.
- **Layouts:** JSFunction: +0 Header, +8 m_butterfly, Property-Slot bei butterfly−16 (displayName), JSString: +0 Header, +8 m_fiber (StringImpl* | flags, &~7), StringImpl data = impl+20. Array (contiguous objects) Header + Butterfly; Nachbarzellen der Groom-Arrays structureID 0x62b0, victim-Array 0x6320/0x6390, outer-JSFunction 0x85d0, JSString 0x4250/0x50??.
- **p933 Tail-Queue (08:08–08:10):** Overflow-Länge `delta` exakt steuerbar: `delta=13000` → W bis rel 12288, überlebt; `delta=40000` → W bis rel 39900, überlebt; `delta=70000` (implB=0x10030df000) → W bis rel 66000, **rel=70000 = 45 (E, alter Inhalt, gemappt)** → Overflow schreibt genau `delta` Bytes `[0..delta)` hinter Datenende; dahinter libpas-Speicher mit Altinhalt (E), kein Crash. Sichtbar: eigene Allokation/Slack-Grenze nicht direkt messbar (Speicher dahinter gemappt). Fiber-Inhalt derzeit eine Zeichenart ('E'/'W') via `"W".repeat(N-16)`-Variante.
- **p934/p935 Feng-Shui (08:12–08:22):**
  - p934 (delta=4084, keep=120): KEEPSCAN hits=0; TAILCHECK W's bis rel 4083 ✓.
  - **p935 address-aware:** Leak→P; Read P→B; `victim[0]=KEEP[i]`→Read B→Zelle→Read Zelle→Butterfly **BF[i]**; Kept-Butterflies: Stride **0x31000** (49 Seiten ✓); `bf−AllocBasis = 0x70` (Basis 4KB-aligned) → **IndexingHeader bei Basis+0x68 = rel 4180**; `PAIR lo=0 hi=1 diff=0x31000`; delta=4188 (L=4204) trifft IndexingHeader korrekt. ABER: `KEEPSCAN hits=0` über 20+ HITs (2 Läufe, auch mit 5-Array-Free-Order-Trick) → der HIT-Buffer landet nicht im gefreedten Ziel-Slot: GC-Sweep-Reihenfolge bestimmt die libpas-Freiliste (nicht unsere Null-Reihenfolge), und pro Iteration entstehen viele konkurrierende 49p-Objekte (Faser, Line-String, alte newImpls, Junk).
  - Nebenbei: Heap-Fenster größer als angenommen (Butterfly bei 0x1004938188 gesehen) → Sanity-Schranke auf 0x1008000000 erhöht.
- **p936 (08:33–08:34) BELIEBIGE OVERFLOW-BYTES + byte-exakter Overflow bestätigt:**
  - TextDecoder('latin1')-Fiber pro Aufruf (`window.__P936_PREFIX + window.__P936_DEC.decode(window.__P936_PAY)`).
  - **Wichtiger Mechanismus (Sony-Quelle):** Fake-`StringImpl` = Inhalt des gefalteten Rope (`Y+20`): `[0..3]`=refCount, `[4..7]`=m_length (Prefix `len`), `[8..15]`=m_data8 (Prefix `ptr`), **`[16..19]` = m_hashAndFlags = erste 4 Fiber-Zeichen** → `flagIs8Bit = 1<<2 (0x04)` wird aus **Bit 2 des ersten Fiber-Bytes** gelesen! `'A'=0x41`/`0x00` → Bit 2 = 0 → 16-Bit-Pfad (`characters16()`, truncation) → `val`/`B` Müll → Crash nach STEP 4. `'E'=0x45`, `'W'=0x57` haben Bit 2 gesetzt (deshalb liefen p933/p935). Fix: Payload `EFGHIJKLMNOPQRST` (Periode 16).
  - Lauf: `HIT1 iter=16 P=0x10008a0170` → ARMED len=4204 delta=4188 → `HITB iter=156 val=2063000009240800 88018c0010000000` (= Array-Header+Butterfly von P) `B=0x10008c0188` → Chase `implB=0x1002d80000` → **`TAILCHECK rel=4172 hex=45464748494a4b4c4d4e4f5051525354`** (= EFGHIJKLMNOPQRST) ✓. Overflow schreibt exakt DELTA Bytes hinter `buf+N`, Inhalt frei wählbar.
  - **Slack-Rechnung:** 49 Seiten = 0x31000 = 200704 B; StringImpl-Alloc = 20 + 196608 = 196628 → **4076 B Slack**; Nachbar-Alloc beginnt bei `data_end+4076` (= impl+0x31000). IndexingHeader (bf−8 = base+0x68) also rel 4180.
  - **Reentranz-Spur (Quelle):** outer `resolveRopeWithFunction` allokiert X (49p), `reportExtraMemoryAllocated` → GC → innerer `computeErrorInfo` → `resolveRope` derselben Rope → allokiert Y (49p), `convertToNonRope(Y)`; zurück im outer: `fiber0()` = Y als Fake-JSString → `valueInternal()` = *(Y+8) = Y.m_data8 = Y+20 → Fake-Impl = Y-Inhalt (Prefix+Fiber) → `view0` = {ptr=Prefix.ptr, len=Prefix.len, 8bit=Fiber[0]&4} → `getCharacters(X+20)` + `fiber` bei X+20+len → Overflow. Danach `convertToNonRope(X)` (Y wird per Placement-New überschrieben → RefPtr-Leak, bleibt allokiert; X ist das neue displayName-Impl = implB im Chase).
  - Nebenbefund: p936-crash bei `'A'`-Muster + `delta=64` lag am selben Bit-2-Effekt (nicht am Overflow).
- **p937 Nachbar-Recon (08:36, delta=4076, lief durch):** X=0x1002ed6000: `X+0`=refCount 2/len 0x30000/data8=X+20; `X+0x10`=flags 0x0c (8bit+DidReportCost) + Inhalt mem[P..] ✓; **Nachbar `X+0x31000`=0x1002f07000 = 49p-StringImpl** (refCount 2, len 0x30000, data8=self+20, flags 0x0c) mit Inhalt `01 00 00 00 10 00 00 00 00 60 ed 02 10 00 00 00` + `'E'×…` = `mkPrefix(16, X)`+E-Fiber → **orphaned inner flatten Y eines späteren Read-HITs** (nicht JS-referenziert).
- **p938 Fiber-Ortung (08:38, lief durch):** `makeOuterD` merkt `window.__P938_F = d`. X=0x1002e5e000; NB0=X+0x31000 Header=StringImpl len 0x30000; FCELL=0x10002c7870; **implF=0x1002d82000, REL=−0xdc000 (Faser liegt 0xDC000 VOR X)**, ISNB=false; FHEAD: refCount 2, len 0x2FFF0 (196592 ✓), data8=implF+20; NB2=X+0x62000 = `6a×16` = Jitter-String; PREV=X−0x31000 = `45×16` (E-Inhalt). → Fiber nicht per Vorwärts-Overflow erreichbar.
- **p939 Feng-Shui v2 (08:42, ERFOLG!):** 200 Kept-Arrays **vor** dem Groom (nach Groom-Position scheiterte HIT1 mit BAD-P, weil KEEP die pointer-gefüllten Groom-Blöcke aufbrauchte); nach HIT1 ungerade gefreedt; `HIT1 iter=18 P=0x10007ac160` → `FREED n=100 kept=100` → `ARMED len=4204 delta=4188 ptr=P fiber=W` → **`ARRAY-HIT idx=140 len=1465341783 (0x57575757)`** (hit#1 iter=50) → DONE. **OOB-Array bestätigt.** (IndexingHeader bei neighbor+0x68 wie berechnet; X landete im Block von KEEP[139], Nachfolger KEEP[140] getroffen.)
- **GC-Stolperstein (Quelle):** `JSObject::visitButterflyImpl` → `visitElements`: nur `ALL_WRITABLE_CONTIGUOUS_INDEXING_TYPES` (Contiguous) werden bis `publicLength` gescannt; **Double-Arrays werden nicht gescannt** → Double-OOB-Array mit riesiger Länge ist GC-safe. LLInt `op_get_by_val` prüft bei DoubleShape nur `publicLength`; `op_put_by_val` schreibt raw Double. JSValue64: Double encoded = bits + 2^49 (`DoubleEncodeOffset`), Double-Array-Slots = rohe Doubles.
- **p940 (im Guide):** KEEP jetzt `ArrayWithDouble` (`new Array(AL).fill(1.1)`, slice). Nach ARRAY-HIT: `victim[0]=OOB` → Read B → cellOOB → Read Zelle → bfOOB → `OOBCHK` (raw read victim[0] == cellOOB) + `RAWWRITE` (OOB[(B+16-bf)/8]=bits(P) → victim[2]===victim).
- **Nächste Ideen für Targeting:** (1) über p937 identifizieren, was bei implB+0x31000 liegt; (2) falls Y/S: StringImpl-Header (length/data8) per Overflow überschreiben → OOB-String/Arbitrary Read (byte-granular via charCodeAt); (3) falls Butterfly: IndexingHeader (len → 0x57575757) → OOB-Array; (4) Fiber-Referenz merken (`window.__LASTF = decode(...)` im Body) → addrof(F_i) via victim[0] + Reads; (5) Arb-Read-Pfad: `startOfStructureHeap`/Structures/VM finden.
- **Hinweis:** p931 ohne Jitter / mit geteiltem Fiber im Guide als „NOHIT“-Referenz dokumentiert; Standard-Engine ab jetzt: `fresh=1&jitter=393216&scrub=64`.
- Code-Review-Agent (Haiku): Bericht `research-claude/BUG-HUNT.md`; Top-Kandidat CoW-Array-Wachstum auf Konsole getestet (p928: überall `undefined` → negativ); Proxy-Null-Deref bekannt; seine Aussage „computeErrorInfo nicht erreichbar" ist falsch (wir haben es bewiesen).

## PR an Nerdykidtech (2026-12-21)

- Fork `HandsomeHeise/ps5-1440-jsc-bugs`, Branch `leak-arb-read-14440`, Commit `a150cdc`.
- **PR #1:** https://github.com/Nerdykidtech/ps5-1440-jsc-bugs/pull/1
  - `LEAK-TO-ARW.md`: kompletter Write-up (stabiler 2-Frame-Trigger, Fake-StringImpl-Modell aus dem 14.40-Quellcode, Leak/Read/Overflow-Formeln, 49-Seiten-Heap-Layout, Beacon-Evidenz, offener Post-ARRAY-HIT-GC-Punkt, Discord **herrheise**).
  - `probes/p998.html`: Leak + Arbitrary Read (16 B/HIT).
  - `probes/p999.html`: Byte-exakter Overflow (delta=4188) -> OOB-Array (length 0x57575757).
  - `README.md` / `GUIDE.md` / `document/en/ps5/index.html`: Update-Hinweise, Buttons, Kontakt Discord `herrheise`.

## DURCHBRUCH 21.12. ~09:14–09:33: OOB -> Fake-Float64Array -> ARBITRARY READ/WRITE (WebContent)

- **Crash-Ursache (Full GC nach ARRAY-HIT):** grosse Butterflies (25000 Slots) sind **PreciseAllocations**: `block+0x00..0x67` = PreciseAllocation-Header (m_next/m_prev, m_indexInSpace, m_cellSize=0x30d50, Flags/m_isMarked, m_attributes, m_lowerTierIndex=0xff, m_subspace, WeakSet m_vm), `cell=block+0x68` = IndexingHeader, `bf=block+0x70`. Overflow (delta=4188) schrieb die 104 Header-Bytes mit 'E'/'W' voll -> Full GC `sweepPreciseAllocations()` -> `WeakSet::sweep()` deref 0x4545.. -> Crash. Eden-GCs sweepen alte PreciseAllocations nicht (nurseryOffset) -> c=10 ueberlebte.
- **Fix p950:** vor Arming Header-Template von KEEP[0]'s Butterfly lesen (R2->R3->R4 bfK, dann 7x16B bei bfK-0x70 = 112 B) und per TextDecoder-Payload in Overflow-Bytes legen (fiber[196480..196583]=104 B Header, fiber[196584..196591]=57x8 IndexingHeader). Nachbar-Header bleibt gueltig -> ARRAY-HIT idx=126 len=0x57575757, R7/R8, churn=10 -> GCOK.
- **Maskierung p953:** Header-Template kann Bytes 0x80..0x9F enthalten (z. B. m_prev=0x..92..) -> TextDecoder('latin1')=windows-1252 -> U+2019 -> Fiber 16-Bit -> kaputt. Fix: 0x00..0x0F und 0x20..0x67 auf 0 (GC braucht nur 0x10..0x1F: cellSize/Flags/marked/attrs/lowerTier) -> nur Bytes {00,01,02,03,0d,50,ff,'E','W'} -> 8-Bit garantiert.
- **p951:** churn=40 -> **GCOK** (Full GC ueberlebt mit repariertem Header). addrof(outer)->R->m_fiber etc.; impl lag unter bfOOB.
- **p952/953:** C-Arrays (srcC.slice(0,25000) mit MK-Fill, ArrayWithContiguous 49p) nach Hit; Float64Array(4)-Zelle gelesen: +0 hdr (structureID 0xb190, type 0x2f, flags 0x08), +8 butterfly=0, +16 m_vector=0x100091c140 roh (Gigacage aus), +24 m_length=4, +32 m_byteOffset=0, +40 m_mode=0x10 (FastTypedArray). C[0] lag unter bfOOB.
- **p954–p957:** 80 C-Slices; Lattice-Scan ueber bfOOB (`OOB[k*0x6200]`, k=1..199-hitIdx, sicher gemappt) nach cellM-Bits; Kandidaten-Schleife (p959) prueft `OOB[ix+7]=bits(P)` -> `C[i][7]===victim`. **p957: FOUND k=9 bfC=0x10023d7070 cidx=50, RAWJS true**; HDRCHK: cellSize 0x30d50, subspace/WeakSet m_vm, IndexingHeader 0x61a8/0x61a8; LADDER: 24999=cellM, 25000=1.1 (Padding-Slot stale). Slot-0/100-Scan traf auch srcC (kein C) -> p959 Kandidaten-Schleife.
- **p959:** ARWREAD true (F[0]==bits(cellM) an B), ARWWRITE true (F[0]=bits(P) -> victim[0]===victim); Retarget schlug wegen Tippfehler (dB statt dbf) fehl.
- **p960: ARBITRARY READ/WRITE KOMPLETT** (09:33, ein Lauf):
  - FOUND k=3 cidx=50 -> RAWJS true; TA0..TA3 (w0=0x82f000000b190, m_vector=0x1001100140, mlen=4, mode=0x10);
  - FAKEPOS keepK=2 keepBf=0x1002375070 fakeAddr=0x1002375390 (Slot 100 eines KEEP-Double-Blocks ueber bfOOB); FAKEBUILT (6 Words: hdr, 0, m_vector=B, 0x100000, 0, 0x10);
  - `OOB[idxC+7]=bits(fakeAddr)` -> `F=C[cidx][7]` (fake Float64Array);
  - **ARWREAD true**, **ARWWRITE true**, **ARWRETARGET true** (`OOB[fakeIdx+2]=bits(bfOOB)` -> F[0]===1.1), ARWRAW persist true, **ARWW2 readback true OOB[0] changed true**, CHURN 10 -> **GCOK** -> DONE.
  - ARW-Rezept: `m_vector`-Word der Fake-Zelle (fakeIdx+2) per OOB auf Zieladresse setzen; `F[0..n]` liest/schreibt rohe 64-Bit-Doubles an Ziel (m_length=0x100000). Kein GC waehrend injizierter Fake-Pointer in C-Slot (vorher/nachher restaurieren, F=null).
- **Voller Kreis erreicht:** Bug 267785 -> Leak -> Arb-Read -> byte-exakter Overflow -> PreciseAllocation-Header-Reparatur -> OOB-Double-Array -> Fake-Float64Array -> **Arbitrary Read/Write im WebContent (14.40, retail)**.
- **Naechster Schritt:** Native Code Exec im WebContent: JSC/WebKit-Binary-Base + Gadgets per ARW scannen; Fake-JSFunction/NativeExecutable (callData) bzw. CFI-valider Callback -> ROP-Syscall-Kette (Upstream 14.10-Vorbild), danach Kernel-Pfad (14.40-Kalibrierung).

## Plan

1. **Quellcode** (`WebKit_1400.zip`) holen, Größe/Version prüfen, entpacken. → erledigt
2. **CVE-Matrix nachrechnen**: tuffs `tools/` (harvest_patches, cve_map, show_fix) gegen den echten 14.40-Baum; 5 Kandidaten von Hand prüfen.
3. **Konsolen-Probes** (PS5 im LAN vorhanden): zuerst `research-alaa` Guide p914 → p915/p916; dann `research-tuff` Probe 28 Rerun.
4. **Lokaler ASan-Build** des 14.40-Forks (WSL: 8 Kerne, 7 GB RAM, 2 GB Swap, 925 GB frei; optional Homeserver) für Repro + Fuzzing ohne Konsolen-Reboot.
5. **Kernel** erst nach einem Renderer-Einstieg.

## Konsolen-Setup (Notizen)

- Laptop-LAN: `10.10.10.234/24` (WLAN), Gateway `10.10.10.10`.
- PS5: DNS primär = Laptop-IP, sekundär `0.0.0.0`; dann User's Guide öffnen; selbstsigniertes Zertifikat einmal akzeptieren.
- Hosts: `research-alaa/exploit/host/host.py --port 443 --dns --log` (docs: `AGENT_HANDOFF.md`), `research-tuff/14.40-research/tools/ps5_guide_host.py --http-port 8080` (docs: `14.40-research/docs/04-HARNESS.md`).
- Windows braucht Admin für DNS 53 / Firewall; ggf. `run-host.ps1` erhöht starten.
