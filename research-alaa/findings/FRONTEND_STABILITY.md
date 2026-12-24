# Front-End-Stabilität der 14.40-Kette (p1092_stab) — Analyse & Maßnahmen

Datum: 2026-12-21. Datenbasis: `exploit/host/logs/beacons_20261221_062628.log`
(Snapshot 20:10). Neue Probe: `exploit/host/document/en/ps5/probes/p1092_stab.html`
(abgeleitet von `p1091.html`; `index.html` unverändert). Hilfsskript:
`findings/frontend_stats.py` (Runs, Outcome-Klassen, HIT1-Typen, Pipeline).

## 1. Datenbasis und Fehlerstatistik

Alle Läufe nutzten **dieselben Parameter** (`maxiter=12000 delta=4188 keep=200
churn=10`); es gab im Log keine Parametervariation. Der Front-End ist in
p1052–p1091 identisch (nur Beacon-Prefix/Backend variieren).

| Outcome | Kohorte A: 18:55:01–20:03:12 (60 Läufe, p1075–p1091) | Kohorte B: seit 17:30, Snapshot 20:10 (165 Läufe) |
|---|---:|---:|
| **BAD-P** (HIT1-Tail stale) | 35 (58.3 %) | 98 (59.4 %) |
| **NOFOUND** (Stage 9) | 7 (11.7 %) | 23 (13.9 %) |
| **NOHIT stage=6** (armedHits ohne ARRAY-HIT) | 1 (1.7 %) | 1 (0.6 %) |
| **Post-FE-Crash** (nach Stage 13, native Tests) | 11 (18.3 %) | 24 (14.5 %) |
| **DONE complete** | 6 (10.0 %) | 19 (11.5 %) |
| **Front-End erreicht Stage 13 / ARW** | **17 (28.3 %)** | **43 (26.1 %)** |

Konditionale Pipeline (Kohorte B, n=165):

- HIT1 mit gültigem Pointer `P`: **67/165 = 40.6 %** (A: 25/60 = 41.7 %).
- BAD-P-Werte: **74× `0x4545454545454545`**, **23× `0x6a6a6a6a6a6a6a6a`**,
  1× `0x100412e014` (unaligned, In-Range-Pointer).
- HIT1-Iteration: PTR **63/67 bei iter ≤ 19** (A: 22/25), 4× bei iter 56;
  BAD-P **98/98 bei iter ≥ 23** (A: 35/35).
- Nach gültigem P: **ARRAY-HIT 66/67 (98.5 %)**, **FOUND 43/66 (65.2 %)**,
  NOFOUND 23/66 (34.8 %).
- FOUND-`k`: 1/3/5/7/9/11/13/15/19; `cidx` meist 45–51, in 5 Fällen erst
  80/81 (d. h. erst die zusätzlichen C-Arrays der MORE-Runde).
- NOFOUND (A): hitIdx 94 (3×), 98 (1×), 102 (2×), 126 (1×); HITB-iter
  419 (3×), 491 (1×), 713 (2×), 942 (1×) — klar deterministische Klassen.

Die 11 bzw. 24 „Post-FE-Crashes“ sind **keine** Front-End-Fehler: sie sterben
nach `LIBC`/`HELPER` in den nativen Experimenten von p1076–p1089
(ftruncate/strlen/thr_exit-Varianten). p1090 und p1091 liefen bei gültigem
Front-End 2/2 bis `DONE ...-complete` durch.

## 2. Ursachenanalyse

### BAD-P (Hauptursache, ~59 %)

Der Tail der 16 Bytes im flachen Rope-Buffer X (49-Page-Block) ist
uninitialisiert. X kommt aus dem 49-Page-Free-List-Bereich:

- Frisch gegroomte, mit `victim`-Pointern gefüllte Blöcke → gültiges `P`.
- Vom Loop selbst recycelte Blöcke → `'E'`-Fiber (`'E'.repeat(N-16)`, 0x45)
  oder Jitter-String (`'j'.repeat(jr)`, 0x6a).

Das erklärt die strenge Korrelation: Frühe HITs (iter ≤ 19) sehen noch den
Groom-Pool (PTR), späte HITs (iter ≥ 23) sehen den E/Jitter-Müll (BAD-P).
p1091 bricht bei BAD-P sofort ab (`break`), obwohl die Loop weiter HITs
produzieren kann (Stage-6-Lauf: 361 HITs in 12000 Iterationen).

### NOFOUND (34.8 % nach gültigem P)

Stage 9 braucht eine MK-gefüllte `ArrayWithContiguous` (C-Array) **oberhalb**
von `bfOOB` auf dem 0x31000-Lattice. p1091 allokiert C erst nach ARRAY-HIT und
hofft, dass die freigegebenen ungeraden KEEP-Höhlen wiederverwendet werden.
In den NOFOUND-Klassen (HITB-iter 419/713/491/942) landet C woanders
(GC-/Allokator-Reihenfolge); auch 200 C-Arrays in 3 Runden helfen nicht.
In FOUND-Läufen liegen die Treffer meist bei `cidx` 45–51, teils erst 80/81.

### NOHIT stage=6 (1/66, aber teuer)

Lauf 19:55:07: `bfK=0x1000b90070` (andere Slab-Lage), 361 armed Hits ohne
ARRAY-HIT, 2:48 min Laufzeit und 361 Overflow-Schreibvorgänge in fremde Blöcke.

### Sanity-Lücke bei TA3

Lauf 20:00:54: `TA3 mode=0x4188000042e20010` (High-Bits Müll, Low-Byte 0x10
korrekt). Die p1091-Prüfung `if(!ptrLike(w0TA) && w0TA===0n)` ist toter Code
(`w0TA` ist ein Header, nie ptrLike); Müll in `mode` ginge ungeprüft in die
fake `Float64Array`.

## 3. Änderungen in `p1092_stab.html`

Backend ab Stage 13 (ARW, P3, CPF, Kind-Threads) ist unverändert übernommen.

1. **7-Block-KEEP-Gruppen** (Default; `old=1` = p1091-Layout für A/B):
   Pro Gruppe 7 Slots `[H,T,H,T,H,T,C]`, 28 Gruppen + 4 Tail-Doubles = 200
   Arrays. `H` = ArrayWithDouble(1.1), bei HIT1 freigegeben (84 Höhlen);
   `T` = ArrayWithDouble(1.1), ARRAY-HIT-Ziel direkt nach H; `C` =
   MK-gefülltes ArrayWithContiguous direkt nach jedem dritten T. `KREF=KEEP[1]`
   liefert Stage-3/4/5-Template. Jedes Treffer-T hat sein C bei k=1/3/5
   darüber → Stage 9 findet garantiert (ohne Post-OOB-C-Platzierung); `keepK`
   liegt bei k=2/3 und wird zusätzlich über die KEEP-JS-Referenz als lebendes
   1.1-Array geprüft. Stage 8 setzt `C = CK` (`cpost` Default 0; old=1: 80).
   Stage 9: `maxK` aus `KEEP.length`, schneller Double-Vergleich
   `dv===dCellM0`, MORE-Runden mit 2 Churn-Waves vor neuen C-Arrays.
2. **BAD-P-In-Page-Retry + Regroom**: kein `break` mehr; `badpN++`,
   Beacons `HIT1 ... badp=N`, `BAD-P ... n=N iter=I`, `BADP-RECOVERED`.
   `regroom()`: Pre-Churn → `RG` victim-gefüllte 49-Page-Slices → Post-Churn
   (RGW), damit die frischen Victim-Blöcke zuletzt gefreed werden. Sofort nach
   BAD-P (RG=64, +32 pro weiterem BAD-P, max 160), danach periodisch
   `REGROOM-P` alle `RGE=20` Iterationen solange Stage 1 + `badpN>0`
   (max. 24×). `MAXBADP=4` In-Page-Retries, `BADITER=4000` als Iterationskappe.
3. **Stage-6-Abbruch**: nach `MAXHITS6=8` armed Hits ohne ARRAY-HIT →
   `STAGE6-ABORT` + Auto-Retry statt 12000 Iterationen.
4. **Auto-Reload-Retry**: `fail(reason)` sendet `FAIL`, `AUTORETRY`,
   `DONE 1092-fail-<reason> att=N` und navigiert per `location.replace` auf
   dieselbe URL mit `auto=N+1` (URL-API, Regex-Fallback; übrige Parameter
   bleiben). Max. `MAXA=6` Auto-Reloads (7 Versuche), `retry=0` deaktiviert,
   danach `AUTOEXHAUST`. Manueller Klick auf den Index-Link (ohne `auto`)
   startet wieder bei 0. Retrybar: badp, badp-slow, stage6, nofound, nokeep,
   badb/badk/badbfk/badr7/badr8/badm/badta0/badta, badf, hitc, nodec, nohit.
5. **Sanity-Checks**: Stage 13 prüft `w0TA!=0`, Typ-Byte `(w0TA>>40)&0xff==0x2f`,
   `mlTA===4n`, `(mdTA&0xff)===0x10n` (Low-Byte, toleriert die High-Bits aus
   Lauf 20:00:54); sonst `BAD-TA` + Retry. Vor dem kritischen Stretch:
   `F=C[cidxG][7]` muss Objekt mit `F.length===1048576` sein, sonst Restore
   `OOB[idxC+7]=dCellM`, `BAD-F` + Retry. C-Treffer in Stage 6 → `BAD-HIT-C`.
6. **Beacons**: Prefix bleibt `P1075-` (Log-Tooling kompatibel). `START 1092-v2
   att=N old=0 ... rg=64 rge=20 maxbadp=4 maxa=6`; Erfolg `DONE 1092-complete
   att=N`; Fehlversuch `DONE 1092-fail-<reason> att=N`.

### Parameter (URL-Override)

| Param | Default | Bedeutung |
|---|---|---|
| `auto` / `maxa` | 0 / 6 | Auto-Reload-Zähler / max. Auto-Reloads |
| `retry` | 1 | `0` deaktiviert Auto-Reload |
| `rg` / `rgw` / `rge` | 64 / 12 / 20 | Slices je Regroom / Churn-Waves / Periode |
| `maxbadp` / `baditer` | 4 / 4000 | In-Page-BAD-P-Retries / Iterationskappe |
| `maxhits6` | 8 | armed Hits ohne ARRAY-HIT bis Abbruch |
| `crounds` / `cpost` | 3 / 0 (-1=auto) | Scan-Runden / zusätzliche C-Arrays |
| `old` | 0 | `1` = p1091-KEEP-Layout (A/B) |

## 4. Erwartete Verbesserung

Baseline: 26–28 % Front-End-Erfolg (40.6 % PTR × 98.5 % ARRAY-HIT × 65.2 %
FOUND). Nach den Fixes:

- **NOFOUND** ist strukturell beseitigt: das MK-C-Array liegt bei k=1/3/5 über
  jedem Treffer-T (dieselbe Kontiguitätsannahme, die ARRAY-HIT bereits
  voraussetzt); Fallback MORE+C + Auto-Reload bleibt.
- **BAD-P**: statt Abbruch bis zu 4 In-Page-Retries mit Regroom + 6 Auto-
  Reloads = bis zu ~35 HIT-Gelegenheiten. Selbst konservativ 20 % PTR pro HIT
  → 1−0.8^35 ≈ 99.96 %; mit Regroom eher 50 %+ pro HIT.
- **Stage 6**: Abbruch nach 8 statt 361 Hits (2:48 min → Sekunden), dann Retry.
- Erwartung: Front-End-Erfolg pro Seitenversuch ~80 %+, über die Auto-Kette
  praktisch sicher; `DONE 1092-complete` hängt nur noch am unveränderten
  p1091-Backend (bei funktionierendem Front-End 2/2 complete). Empirische
  Bestätigung steht aus (erste p1092-Beacons).

## 5. Test

Im Guide öffnen:
`/document/en/ps5/probes/p1092_stab.html?delta=4188&keep=200&maxiter=12000&jitter=393216&scrub=64&churn=10`

- Beacons: `KEEP ... layout=3 ck=28`, `HIT1`, ggf. `BAD-P` → `REGROOM` /
  `REGROOM-P` → `HIT1 ... badp=1` → `BADP-RECOVERED`; danach `FREED n=84`,
  `FOUND k=1|3|5`, `MADE C=28`, `TA3`, `ARW...`, `DONE 1092-complete att=N`.
- Bei Fehlversuch: `FAIL reason=...`, `AUTORETRY next=1/6`, `DONE
  1092-fail-...`; Seite lädt automatisch mit `auto=1` neu – nicht manuell
  eingreifen.
- Auswertung künftig über `DONE`/`FAIL`/`AUTORETRY`, **nicht** über das
  Vorkommen von `BAD-P` (BAD-P kann jetzt in erfolgreichen Retry-Läufen
  vorkommen).
- A/B-Diagnose: `&old=1` (altes KEEP-Layout), `&retry=0&maxa=0` (nur In-Page),
  `&rge=0` (nur Sofort-Regroom), `&rg=...&rgw=...`.

## 6. Offene Fragen

- Wie effektiv ist der Regroom wirklich (Free-List-Reihenfolge)? Messgröße:
  Anteil `HIT1 badp=N>0` mit gültigem P nach `REGROOM`; ggf. `rg/rgw/rge`
  nachziehen.
- Verschiebt das 7-Block-Layout die erste HIT-Iteration/PTR-Quote? Vergleich
  `old=1` vs. Default über Beacons.
- Restrisiko Stage 6 bei Slab-Bruch (Kontiguität H→T→C); Auto-Reload fängt es.
- Heap-Zustand persistiert über Auto-Reloads (gleicher WebContent-Prozess);
  alter KEEP/CK-Müll wird erst per GC freigegeben.
- High-Bits-Müll in TA3 (`m_mode`) bleibt ungeklärt; Low-Byte-Prüfung ist
  bewusst permissiv.
- Post-FE-Crashes der nativen Experimente (p1076–p1089) sind nicht
  Front-End-bedingt und bleiben außerhalb dieser Änderung.
