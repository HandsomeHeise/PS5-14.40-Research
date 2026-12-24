# 14.40 — attack surface

Status values: **unknown** (not tested here), **present** (reproduced on 14.40),
**closed** (tested, no repro), **n/a** (not reachable).

## Browser userland

| Surface | Entry | Probe | Status |
|---|---|---|---|
| Canvas getContext reentry | `getContext(kind, dict)` with a getter | 01 | getter fires; outer context refused |
| Canvas same-type reclaim | bitmaprenderer frees 2d slot, spray 2d | 02 | **closed** — no outer, no free |
| FontProxy measureText UAF | `FontFace.prototype.then` + measureText | 03 | reentry fires, no crash (closed) |
| String length / contents | repeat, join, slice, split | 04 | **clean** — no length mismatch |
| Typed array / RAB lifetime | resize/grow/transfer/detach | 06 | **clean** — no mismatch |
| Constructable stylesheets | replaceSync, adoptedStyleSheets | 07 | **clean** — replaceSync no reentry |
| Canvas context guard shape | reset inside getter, reverse kind | 08 | **closed** — no direction reenters |
| ImageBitmap lifetime | transferTo/FromImageBitmap, resize | 09 | unknown — run |
| Worker / structured clone | transfer lists, bitmap, channels | 10 | unknown — run |
| FontFace heap leak (312202) | 192B FontFace row | — | inherited dead (14.20+) |
| APNG truncated zlib | malformed IDAT/fdat | — | inherited dead (14.23) |
| JSC RegExp backreference | named group escaping | 04 | inherited dead |
| JSC sort OOB | comparator reentry | 04/06 | inherited dead |

## Process / system

| Surface | Status |
|---|---|
| Kernel memory primitive | none public, none found |
| Kernel offsets for 14.40 | do not exist publicly |
| Game-binary dump route | unrelated to userland R/W |
| Luac0re / game-side | out of scope for this branch |

## Where the read lives

The 14.23 write was never the blocker. The blocker was converting a pointer into a JS
value without passing through the FPU. Candidate channels for 14.40:

1. **String length/contents mismatch** — a string that reports length > allocation exposes
   raw heap bytes to `charCodeAt`. This is the Relapse class. Hunted by 04.
2. **Typed array lifetime** — a view that survives its backing store resize/transfer would
   expose or write memory outside the buffer. Hunted by 06.
3. **Structured clone** — a clone that copies more than the source length. Hunted by 04.

If none fire, the next step is a fuzz campaign on the fork's JavaScriptCore (see
`05-NEXT-STEPS.md`), not more canvas probes.
