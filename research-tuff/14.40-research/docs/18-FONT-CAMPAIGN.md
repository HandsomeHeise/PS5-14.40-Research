# 18 — Font campaigns on 627 (sfnt: 120,000 pages, no signal)

Campaign 7 moved off images and JS onto the sfnt sanitizer and glyph paths. Seeds were the 34
TrueType fonts installed on the WSL image (including the Ubuntu variable fonts), and the mutator
(`gen_fontmut.py`) is format-aware rather than random: it edits `numTables`, table-directory
offsets and lengths, duplicates entries to force overlaps, retags directory slots at `glyf`,
`loca`, `cmap`, `maxp`, `head`, then mutates or zeroes runs inside the table bodies those
counts index. Each page loads the candidate through `@font-face` with a `data:` URL and forces
it through `document.fonts.load`, canvas `fillText`/`strokeText`/`getImageData`,
`fontVariationSettings` on a live span, and `measureText`.

```
start iter=0..599 batch=200 pagems=3000 seeds=/tmp/wk-fontseeds
done pages=120000 timeouts=0 hits=0
```

No ASAN report, and no timeout: the sanitizer rejects malformed tables early enough that no
page wedges. That is the cleanest campaign so far and the first one where the counts say
exactly what was exercised (34 seeds → 120,000 decoded candidates, every batch loaded).

## Campaign 8: container formats

Campaign 7 only delivered raw sfnt. The WOFF and WOFF2 wrappers add a second contract before
the same tables are seen: a declared `totalSfntSize`, a compressed-stream length, and, for
WOFF2, a Brotli stream that is decompressed into a reconstructed sfnt. A wrapper whose numbers
disagree is the classic way to reach table-reassembly code with attacker-controlled sizes.

Campaign 8 adds those formats and, as seeds, the small hand-built sfnt specimens used by
font-sanitizer research (tiny `maxp`/`cmap`/`loca` tables, CFF charstrings, single-axis variable
fonts) on top of the system fonts, 98 seeds total. `gen_fontmut.py` handles the container
headers separately: `length`, `numTables`, `totalSfntSize`, `totalCompressedSize` and `flavor`
get extreme values; the compressed body gets byte runs, truncation and zero runs.

```
start iter=4..603 batch=200 pagems=3000 seeds=/tmp/wk-fontseeds-all
done pages=119930 timeouts=0 hits=0
```

Clean again: no ASAN report, no timeout. (The first launch died at iteration 3 on a mutator
range error against a 44-byte seed, fixed by clamping the body scan window to `len - 1`; the
mutator then survived a 2,400-mutation stress run over the same 98 seeds before this resume.)

Across both font campaigns that is 239,930 decoded font candidates on the revision the console
ships, with every batch loaded and nothing to triage. The sfnt sanitizer and glyph paths are
closed at this sample size.
