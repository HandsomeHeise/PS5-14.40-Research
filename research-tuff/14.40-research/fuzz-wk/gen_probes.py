#!/usr/bin/env python3
"""Targeted probes around the page-171 crash.

The batch hit was: canvas width=0, getImageData(90,90,6,6) -> .data, plus a big
createImageData, under GC pressure. The freed object was a JSC MarkedBlock, so the
suspicion is the wrap of a zero-length ImageData array during GC.
"""
import os, sys

HEAD = """<!doctype html><meta charset=utf-8><title>probe</title>
<canvas id=c width=%(w)d height=%(h)d></canvas>
<script>
var c=document.getElementById('c'), ctx=c.getContext('2d');
var acc=0, N=%(n)d;
function churn(k){var a=[];for(var j=0;j<k;j++)a.push({j:j,s:'x'+j});return a.length;}
for(var it=0; it<N; it++){
%(body)s
  if((it%%32)===0) acc+=churn(4000);
}
document.title='acc='+acc;
</script>
"""

BODIES = {
 "zero_get":      "  var g=ctx.getImageData(0,0,0,0); acc+=g.data.length;",
 "zero_get_rw":   "  var g=ctx.getImageData(0,0,0,0); var d=g.data; d[0]=it; acc+=d.length;",
 "oob_get":       "  var g=ctx.getImageData(90,90,6,6); var d=g.data; for(var i=0;i<d.length;i++)acc|=d[i];",
 "oob_get_guard": "  var g; try{g=ctx.getImageData(90,90,6,6);}catch(e){g=ctx.createImageData(1,1);} var d=g.data; acc+=d.length;",
 "big_then_zero": "  var b=ctx.createImageData(1234567,1); b.data[0]=it; var g=ctx.getImageData(0,0,0,0); acc+=g.data.length;",
 "create0_then_get": "  var a=ctx.createImageData(0,0); acc+=a.data.length; var g=ctx.getImageData(0,0,0,0); acc+=g.data.length;",
 "put_then_zero": "  ctx.putImageData(new ImageData(2,2),200,200); var g=ctx.getImageData(0,0,0,0); acc+=g.data.length;",
 "resize_zero":   "  c.width=0; c.height=96; var g=ctx.getImageData(0,0,1,1); acc+=g.data.length;",
}

def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    n = 3000
    for name, body in BODIES.items():
        src = HEAD % {"w": 0, "h": 96, "n": n, "body": body}
        with open(os.path.join(out, "probe_%s.html" % name), "w") as fh:
            fh.write(src)
    print("wrote %d probes" % len(BODIES))

main()
