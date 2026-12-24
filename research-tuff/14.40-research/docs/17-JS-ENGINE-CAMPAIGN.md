# 17 — JS engine campaign on 627 (150,000 pages, no signal)

Campaign 6 pointed the existing page mutator at JavaScript-heavy pages instead of layout
pages: 400 seeds wrapped from the fork tree's `JSTests` (`es6`, `wasm`, `stress`, `typedarray`,
`regexp`), each page injecting the usual shell stubs (`shouldBe`, `shouldThrow`, `$vm`, `load`)
and the test body, then mutated byte-wise like any other page.

```
start iter=0..599 batch=250 pagems=3000 seeds=/tmp/wk-jsseeds
done pages=150000 timeouts=988 hits=0
```

No ASAN report in 150,000 pages. The timeout count is an order of magnitude above the layout
campaign (19 / 150,000 on the fork) because a fair number of these tests are long-running
loops and regexp stress cases that exceed the 3s page budget; each one costs a batch restart.
They were confirmed as timeouts, not hung crashes, by the `TIMEOUT` line in the batch log.

Seed construction note: the wrapper is a bash heredoc, so the harness line
`function $vm(){return {}}` must be written `function \$vm(){...}`, otherwise `set -u` expands
`$vm` at seed-build time and every page is emitted with an empty harness. The first build did
that; the fixed build has the harness in all 400 seeds.

Verdict: no JS-engine signal on the revision the console ships. Surface closed at this
sample size; the remaining high-value 627 surfaces are the sfnt/font sanitizer and the
worker/IndexedDB paths (`18-FONT-CAMPAIGN.md` covers the first).
