#!/usr/bin/env python3
"""Mutate HTML/JS seed pages for the local ASAN WebCore shell.

Mutations are token-level on purpose: the seeds are small pages that exercise canvas,
font, image-data, DOM and filter paths, and the interesting failures come from pushing
one of those paths off its normal bounds rather than from random byte noise that kills
the parser before anything runs.

usage: mutate.py <seed-dir> <out-dir> <count> [seed]
"""
import os, sys, random, re, glob

NUM_TOKENS = ["0", "-1", "1", "255", "256", "65535", "65536", "2147483647", "-2147483648",
              "4294967295", "1e9", "-1e9", "1e21", "NaN", "Infinity", "-Infinity",
              "0.5", "1e-9", "9007199254740993", "32767", "-32768", "0x7fffffff"]

STR_TOKENS = ["", "a", "\\u0000", "\\uffff", "\\ud800", "'", '"', "\\\\", "%", "%s",
              "blur(0px)", "blur(1e9px)", "url(data:image/png;base64,)", "none",
              "10px \"\"", "1e9px sans-serif", "inherit", "initial", "unset",
              "rgba(0,0,0,0)", "transparent", "hsl(0 0% 0% / 0)", "#00000000"]

API_TOKENS = ["getImageData", "putImageData", "createImageData", "drawImage", "fillText",
              "strokeText", "measureText", "isPointInPath", "isPointInStroke",
              "createPattern", "setTransform", "transform", "resetTransform", "clip",
              "roundRect", "ellipse", "arcTo", "bezierCurveTo", "createLinearGradient",
              "createRadialGradient", "createConicGradient", "getTransform", "save",
              "restore", "filter", "font", "imageSmoothingQuality", "globalCompositeOperation",
              "letterSpacing", "wordSpacing", "fontKerning", "fontStretch"]

SNIPPETS = [
    "ctx.save();ctx.filter='blur(1e9px)';ctx.restore();",
    "ctx.putImageData(ctx.createImageData(1,1),1e9,-1e9);",
    "ctx.getImageData(-1,-1,1e9,1e9);",
    "ctx.drawImage(c,-1e9,-1e9,1e9,1e9);",
    "ctx.setTransform(1e9,0,0,1e9,-1e9,-1e9);",
    "ctx.globalCompositeOperation='arithmetic';",
    "ctx.font='1e9px sans-serif';ctx.fillText('\\ud800',0,0);",
    "for(var i=0;i<200;i++)ctx.save();for(var i=0;i<200;i++)ctx.restore();",
    "ctx.filter='blur(4px)';ctx.fillText('x',0,0);ctx.filter='none';",
    "var d=document.createElement('canvas');d.width=1e9;d.height=1e9;",
    "c.width=0;c.height=0;ctx.getImageData(0,0,1,1);",
    "ctx.createPattern(document.createElement('canvas'),'repeat');",
    "var p=new Path2D();p.arc(0,0,1e9,0,7);ctx.isPointInStroke(p,0,0);",
    "ctx.measureText(new Array(1e4).join('W'));",
    "document.fonts.add(new FontFace('x','url(x)'));ctx.measureText('y');",
    "ctx.putImageData(new ImageData(1,1), 0, 0);",
    "ctx.getImageData(0,0,0,0);",
    "ctx.transform(0,0,0,0,0,0);",
    "c.toDataURL('image/png',1);",
    # GC between ImageData creation and the .data getter: the shape that produced the
    # JSArrayBufferView::finishCreation use-after-free in the local ASAN shell
    "var g0=ctx.getImageData(0,0,32,32);var j=[];for(var i=0;i<2e6;i++){j.push({i:i,c:'s'+i});if(j.length>512)j.length=0;}var dd=g0.data;dd[0];",
    "var im=new ImageData(8,8);var j=[];for(var i=0;i<1e6;i++){j.push([i]);if(j.length>256)j.length=0;}im.data[0];",
    "var g1=ctx.getImageData(0,0,16,16);c.width=c.width;g1.data[0];",
    "var g2=ctx.getImageData(0,0,16,16);c.width=1;c.height=1;g2.data[0];",
    "var g3=ctx.createImageData(16,16);c.width=0;var v=g3.data;v[1];",
]

CANVAS_ATTR = ["width", "height"]

def pick(rng, pool):
    return rng.choice(pool)

def mutate_text(src, rng):
    edits = rng.randint(1, 4)
    for _ in range(edits):
        kind = rng.randrange(8)
        if kind == 0:
            nums = list(re.finditer(r"\b\d+(\.\d+)?\b", src))
            if nums:
                m = pick(rng, nums)
                src = src[:m.start()] + pick(rng, NUM_TOKENS) + src[m.end():]
        elif kind == 1:
            lits = list(re.finditer(r"'(?:[^'\\]|\\.)*'", src))
            if lits:
                m = pick(rng, lits)
                src = src[:m.start()] + "'" + pick(rng, STR_TOKENS) + "'" + src[m.end():]
        elif kind == 2:
            for tok in API_TOKENS:
                if tok in src and rng.random() < 0.4:
                    src = src.replace(tok, pick(rng, API_TOKENS), 1)
                    break
        elif kind == 3:
            m = re.search(r"<canvas[^>]*>", src)
            if m:
                attr = pick(rng, CANVAS_ATTR)
                val = pick(rng, ["0", "1", "2", "1e9", "65536", "4294967295", "-1"])
                new = re.sub(r"%s=\"?\d+\"?" % attr, '%s="%s"' % (attr, val), m.group(0))
                src = src[:m.start()] + new + src[m.end():]
        elif kind == 4:
            i = src.find("<script>")
            j = src.rfind("</script>")
            if i >= 0 and j > i:
                pos = rng.randint(i + 8, j)
                src = src[:pos] + pick(rng, SNIPPETS) + src[pos:]
        elif kind == 5:
            stmts = [s for s in src.split(";") if len(s) > 12]
            if len(stmts) > 4:
                k = rng.randrange(2, len(stmts) - 1)
                if rng.random() < 0.5:
                    del stmts[k]
                else:
                    stmts.insert(k, stmts[k])
                src = ";".join(stmts)
        elif kind == 6:
            src = src.replace("getContext('2d')", "getContext('2d',{willReadFrequently:true})", 1) \
                     if rng.random() < 0.5 else \
                     src.replace("getContext('2d')", "getContext('bitmaprenderer')", 1)
        else:
            for lit in ("100", "128", "200", "64", "4", "8"):
                if lit in src and rng.random() < 0.5:
                    src = src.replace(lit, pick(rng, NUM_TOKENS), 1)
                    break
    return src

RISKY_RE = re.compile(
    r"("
    r"=\s*(1e9|1e21|Infinity|4294967295|2147483647|9007199254740993|65536|65535|32767)\b"
    r"|for\s*\([^)]{0,120}?(1e9|1e21|Infinity|4294967295|2147483647|9007199254740993|65536|65535|32767)"
    r"|pushStates\s*\([^)]{0,40}?(1e9|1e21|Infinity|4294967295|2147483647|65536|65535|32767)"
    r"|new Array\s*\(\s*(1e9|1e21|Infinity|4294967295|2147483647|65536|65535)"
    r"|while\s*\([^)]{0,40}(true|1\s*\))"
    r")")

def risky(src):
    """A mutant that just spins a JS loop tells us nothing and burns a timeout."""
    return bool(RISKY_RE.search(src))

def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--check":
        with open(sys.argv[2], encoding="utf-8", errors="replace") as fh:
            sys.exit(1 if risky(fh.read()) else 0)
    seed_dir, out_dir, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
    seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1440
    rng = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)

    seeds = sorted(glob.glob(os.path.join(seed_dir, "*.html")))
    if not seeds:
        sys.exit("no seeds in %s" % seed_dir)
    bodies = []
    for p in seeds:
        with open(p, encoding="utf-8", errors="replace") as fh:
            s = fh.read()
        # beacons are pointless here and cost a socket round-trip per page
        s = re.sub(r"i\.src='http://127\.0\.0\.1:8099[^']*'", "i.src='data:,'", s)
        bodies.append(s)

    written = 0
    for i in range(count):
        src = None
        for _ in range(8):
            cand = mutate_text(rng.choice(bodies), rng)
            if not risky(cand):
                src = cand
                break
        if src is None:
            continue
        with open(os.path.join(out_dir, "m%06d_%05d.html" % (seed, i)), "w", encoding="utf-8") as fh:
            fh.write(src)
        written += 1
    print("wrote %d mutants from %d seeds" % (written, len(seeds)))

if __name__ == "__main__":
    main()
