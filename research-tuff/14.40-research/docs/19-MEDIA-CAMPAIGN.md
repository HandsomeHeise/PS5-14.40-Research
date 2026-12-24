# 19 — XSLT and media campaigns on 627

## Campaign 9: XML + XSLT (no signal)

`XSLTProcessor` puts attacker-controlled markup through WebCore's XML parser and into libxslt's
stylesheet compiler and expression evaluator, both of which read counts and indices out of the
document. Seeds were eight hand-written XML/XSL pairs covering identity/push-pull templates,
`xsl:sort` and `xsl:number`, named templates with params and recursion, `xsl:key` + `xsl:choose`
+ attribute sets, decimal formats and namespace aliases, `exsl:node-set`, unresolvable
`document()`/`include`/`import`, and positional predicates with unions. The mutator
(`gen_xsltmut.py`) mutates the markup text with XSLT-aware tokens, so candidates reach the
parser and the compiler rather than a DOM built from valid XML.

```
start iter=0..599 batch=200 pagems=3000 seeds=/tmp/wk-xsltseeds
done pages=120000 timeouts=0 hits=0
```

Clean: no ASAN report, no timeout. libxslt rejects the mutated stylesheets early.

## Campaign 10: MP4/WebM demuxer + decoders

Seeds are small WPT media samples (`2x2-green`, `400x300-red-resize-200x150-green`, `A4`,
`counting`) plus a VTT track, stored in `fuzz-wk/seed-media/` and copied to `/tmp/wk-media-seeds`.
`gen_mediamut.py` walks MP4 top-level boxes to target size/type fields and sample-table fields,
and walks WebM EBML headers for size VINTs and element IDs; both formats also get body byte
runs, zero runs, splices, truncation and junk extension. Each page loads the candidate into
`<video>` and `<audio>`, seeks, draws a frame to a canvas, and passes the same bytes to
`decodeAudioData`.

### The 627 runtime cannot play media out of the box

The image only has `gstreamer1.0-plugins-base`. `autoaudiosink` (`gst-plugins-good`), the
`isomp4`/`matroska` demuxers and the `vpx`/`libav` decoders are absent, and the first `play()`
prints

```
GStreamer element autoaudiosink not found. Please install it
GLib-GObject-CRITICAL: g_signal_connect_data: assertion 'G_TYPE_CHECK_INSTANCE (instance)' failed
```

then the web process dies without reporting, which `wkbatch` sees as a page timeout. That is
why every media page timed out at 3 s, 5 s and 8 s until the plugins were present.

No root is available, so the three plugin packages are downloaded and unpacked into a local
prefix (`gst_fetch2.sh`):

```
apt-get download gstreamer1.0-plugins-good=1.28.2-2
apt-get download gstreamer1.0-plugins-bad=1.28.2-1ubuntu1
apt-get download gstreamer1.0-libav=1.28.2-1
dpkg-deb -x *.deb /tmp/gst-ext/root
```

and the campaigns export

```
GST_PLUGIN_PATH=/tmp/gst-ext/root/usr/lib/x86_64-linux-gnu/gstreamer-1.0
GST_REGISTRY=/tmp/gst-reg.bin
```

224 plugins load; the ones whose own dependencies are missing (`openh264`, `tflite`, `ass`,
`flite`, `taglib`) are skipped with a warning and do not matter. With that prefix, the same
eight mutants that timed out now load 8/8 and the valid 2x2 samples decode.

Note for fidelity: plugins are 1.28.2 base (`-2`, `-1ubuntu1`) because the `-updates` builds
listed by apt are 404 on the mirror, and the installed base libraries are 1.28.2, so the ABI
matches. The console's own GStreamer set is unknown; this is a reconstruction of the minimum
demuxer/decoder surface, not a copy of it.
