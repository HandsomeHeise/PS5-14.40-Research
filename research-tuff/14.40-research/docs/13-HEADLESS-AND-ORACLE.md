# 13 — headless harness and the JS oracle (2026-12-09)

Two changes to the local shell, both forced by a real incident and then kept because
they make the fuzzer faster.

## No windows

Every `wkbatch` run created a GTK toplevel, and WSLg mirrors every toplevel into the
Windows desktop. A campaign loads a few hundred pages per batch, so the desktop filled
with windows and could not be used.

`wkbatch` now skips `gtk_window_present()` when `WK_NOWIN` is set:

```c
if (getenv("WK_NOWIN")) {
    gtk_widget_set_visible(GTK_WIDGET(view), TRUE);   // unrealized toplevel
} else {
    gtk_widget_set_visible(GTK_WIDGET(view), TRUE);
    gtk_window_present(g_win);
}
```

Nothing is mapped, and the engine still does the work. Verified with the deterministic
`v_pad1` reproducer: the ASAN report still fires with `WK_NOWIN=1`, so JS, canvas and
GC all run. Layout runs too — `getComputedTextLength()` returns real numbers.

Side effect: page throughput went from ~20/s to ~75/s, because nothing renders.

All harness scripts export `WK_NOWIN=1` now (`fuzz_webcore.sh`, `rate_variants.sh`,
`rate_gcopts.sh`, `verify_repro.sh`, `run_shrink.sh`, `smoke_seeds.sh`, `replay9.sh`,
`run_probes.sh`, `run_corpus_1400.sh`).

## JS oracle

`WK_EVAL` evaluates one expression after each load and prints the result:

```
WK_EVAL='window.__r()' wkbatch 8000 page.html
PAGE 1 page.html
OK 1 page.html
EVAL svgfont=299.9997253417969 mono=180.615234375 differ=true
```

That turns the loader into a measurement tool: layout geometry, computed style, font
metrics, parsed URL — anything a probe page can compute, without an inspector or a
screenshot. Used immediately to prove a real capability:

**SVG fonts are converted and applied in this engine.** An in-document `<font>` with
`<glyph>` elements, referenced from CSS `font-family`, changes measured text width
(300 vs 180.6), which means `SVGToOTFFontConversion.cpp` ran and produced a working
OpenType file. That code is a hand-written font-table writer inside WebCore — 16-bit
counts and offsets, computed checksums — and it is reachable from a plain SVG document
with no font file at all.

## Verified: no console vector from the SVG-font writer

`appendFormat4CMAPTable` writes 8 bytes per BMP codepoint into a format-4 subtable whose
length field is 16-bit, and clamps the field with `clampTo<uint16_t>()` instead of
refusing to build the font. Stress pages at 256 / 1 000 / 8 180 / 8 192 / 16 384 /
32 768 / 65 000 glyphs, plus ligature-set, kern-subtable and Arabic-substitution
variants at 64 / 512 / 4 096 / 20 000 entries: **0 ASAN reports**, and the 65 000 glyph
page simply runs out of the time budget.

The truncated length lands in a font file that is then parsed by the platform font
stack, which rejects inconsistent tables rather than reading past them. Broken font,
not a memory error.

## Files

```
wkbatch.c                 WK_NOWIN, WK_EVAL
build_wkbatch.sh          GTK4 build (upstream 627 tree)
build_wkbatch3.sh         GTK3 build (14.40 fork tree)
eval_page.sh              run a page and print one expression
test_nowin.sh             prove the page still executes with no window
gen_svgfont_stress.py     cmap-limit stress pages
gen_svgfont_gsub.py       ligature / kern / Arabic table stress pages
```
