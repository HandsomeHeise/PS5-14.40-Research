#!/usr/bin/env python3
"""Candidate-directed DOM pages for the local ASAN WebCore shell.

Families target the 616-vs-627 hardening gaps that are still live on 14.40
(see 14.40-research/docs/08-WEBCORE-HUNT.md):

  mtext - FontFace then-getter reentry during measureText, with a state stack
          pushed past inline capacity (probe 15 v2 / probe 03 shape)   [cand D]
  filt  - ctx.filter + fillText/drawImage over deep save stacks and odd
          filter geometries, then getImageData                        [cand C/D]
  state - save/restore stack coherence under reentrant callbacks, plus
          getImageData dimension and putImageData staleness           [cand D]
  fonts - measureText/FontMetrics field use after setter-driven font
          invalidation and unrealizable font strings

Every page beacons RAN and DONE with a fail list, so a hang or a process death
is distinguishable from a silent pass. ASAN reports land in $OUT/asan.*.
"""
import os, sys, random

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/wk-cand"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 48
os.makedirs(OUT, exist_ok=True)

HEAD = """<!doctype html><meta charset="utf-8"><title>t</title>
<script>
function beacon(m){var i=new Image();i.src='http://127.0.0.1:8099/r?'+encodeURIComponent(m);}
var __f=[];
function eq(a,b,w){if(String(a)!==String(b))__f.push(w+': '+a+' != '+b);}
function ok(c,w){if(!c)__f.push('fail:'+w);}
window.onerror=function(m,s,l){beacon('ERR '+m+' @'+l);};
window.onload=function(){beacon('DONE '+location.pathname.split('/').pop()+' fails='+__f.length+(__f.length?(' '+__f.slice(0,5).join(' | ')):''));};
function stackTag(i){return i+'|'+(i%2?'round':'bevel')+'|'+(i%3?'square':'butt')+'|'+(i%5)+'|'+(i%7)+','+(i%11);}
function pushStates(ctx,n){for(var i=1;i<=n;i++){ctx.save();ctx.lineJoin=(i%2?'round':'bevel');ctx.lineCap=(i%3?'square':'butt');ctx.miterLimit=i%5;ctx.lineWidth=(i%7)+0.5;ctx.setLineDash([i%7,(i%11)+1]);}}
</script>
"""

def mtext_page(rng):
    depth = rng.choice([3, 8, 20, 40, 60])
    fam = rng.choice(["fam%d" % rng.randrange(100000), "serif", "monospace"])
    body = """var c=document.getElementById('c'), ctx=c.getContext('2d');
var depth=__D__, fam='__FAM__', reentries=0, saved=[];
var proto=FontFace.prototype;
var orig=Object.getOwnPropertyDescriptor(proto,'then');
try {
  var face=new FontFace(fam,'url(nonexistent.woff2)');
  face.load();
  document.fonts.add(face);
  ctx.font='20px '+fam;
  Object.defineProperty(proto,'then',{ configurable:true, get:function(){
    try {
      reentries++;
      var before=ctx.font;
      if (reentries<3) {
        pushStates(ctx, depth);
        var prev=ctx.lineJoin+'|'+ctx.lineCap+'|'+ctx.miterLimit+'|'+ctx.lineWidth;
        saved.push(prev);
        ctx.restore(); ctx.restore();
        saved.push(ctx.font===before?'font-stable':'font-changed');
      }
    } catch(e) { saved.push('cb-err:'+e.name); }
    return undefined;
  }});
  var m1=ctx.measureText('AVWa');
  var m2=ctx.measureText('AVWa');
  ok(m1.width===m2.width,'measure stable '+m1.width+'/'+m2.width);
  ok(m1.width>0,'measure nonzero');
  ok(typeof m1.actualBoundingBoxAscent!=='undefined','metrics present');
  beacon('RAN mtext depth='+depth+' reentries='+reentries+' w='+m1.width+' saved='+saved.length);
} catch(e) {
  beacon('EXC mtext '+e.name+' '+(e.message||''));
} finally {
  if (orig) Object.defineProperty(proto,'then',orig);
  else delete proto.then;
}
"""
    return HEAD + "<canvas id=c width=200 height=80></canvas><script>\n" + \
        body.replace("__D__", str(depth)).replace("__FAM__", fam) + "</script>\n"

def filt_page(rng):
    blur = rng.choice([0, 1, 2, 8, 40])
    text = rng.choice(["W", "AV", "ij", "M" * rng.randrange(1, 12)])
    body = """var c=document.getElementById('c'), ctx=c.getContext('2d');
var blur=__BLUR__, txt='__TXT__', hasFilter=('filter' in ctx);
pushStates(ctx, __NUMSAVES__);
ctx.filter='blur('+blur+'px)';
ctx.font='28px sans-serif';
ctx.fillStyle='#3f7fbf';
ctx.fillText(txt, 4, 64);
ctx.strokeStyle='#f00'; ctx.lineWidth=1.5;
ctx.strokeText(txt, 4, 64);
var strokeHit=-1;
try {
  var p=new Path2D(); p.rect(2,2,120,120);
  strokeHit=ctx.isPointInStroke(p, 2, 60)?1:0;
} catch(e) { strokeHit='err:'+e.name; }
for(var i=0;i<__NUMSAVES__ && ctx.filter!=='none';i++) ctx.restore();
ctx.filter='blur('+blur+'px)';
ctx.fillStyle='rgba(255,0,0,0.5)';
ctx.beginPath(); ctx.rect(8,8,90,90); ctx.fill();
var img=ctx.getImageData(0,0,128,128);
var nz=0, a0=0, marginNz=0;
for(var i=0;i<img.data.length;i+=4){
  if(img.data[i]|img.data[i+1]|img.data[i+2]) nz++;
  if(img.data[i+3]===0 && (img.data[i]|img.data[i+1]|img.data[i+2])) a0++;
}
for(var y=0;y<4;y++) for(var x=0;x<128;x++){ var o=(y*128+x)*4; if(img.data[o]|img.data[o+1]|img.data[o+2]) marginNz++; }
ok(a0===0,'alpha0 with colour '+a0);
if (blur===0) ok(marginNz===0,'margin painted '+marginNz);
beacon('RAN filt filter='+hasFilter+' blur='+blur+' nz='+nz+' a0='+a0+' m='+marginNz+' stroke='+strokeHit);
"""
    return HEAD + "<canvas id=c width=128 height=128></canvas><script>\n" + \
        body.replace("__BLUR__", str(blur)).replace("__TXT__", text) \
            .replace("__NUMSAVES__", str(rng.choice([0, 5, 15, 33]))) + "</script>\n"

def state_page(rng):
    n = rng.choice([4, 16, 64, 200])
    body = """var c=document.getElementById('c'), ctx=c.getContext('2d'), n=__N__;
pushStates(ctx, n);
var prevTop=ctx.lineWidth;
ctx.save(); ctx.lineWidth=99; ctx.restore();
eq(ctx.lineWidth, prevTop, 'stack top preserved');
for(var i=0;i<n;i++) ctx.restore();
eq(ctx.lineWidth, 1, 'default restored');
var big=(n%2)?1e6:12345678;
var id=null;
try{ id=ctx.createImageData(big, 1); }catch(e){ ok(e.name==='RangeError'||e.name==='IndexSizeError','createImageData '+e.name); }
try{ id=ctx.createImageData(-1, 65536); }catch(e){ ok(e.name==='RangeError'||e.name==='IndexSizeError','neg dim '+e.name); }
ctx.putImageData(ctx.createImageData(4,4), 4, 4);
var g=ctx.getImageData(90, 90, 6, 6);
var sum=0; for(var i=0;i<g.data.length;i++) sum|=g.data[i];
eq(sum, 0, 'oob getImageData zeroed');
ctx.putImageData(new ImageData(2,2), 200, 200);
var z=ctx.getImageData(0,0,1,1).data;
beacon('RAN state n='+n+' ok');
"""
    return HEAD + "<canvas id=c width=96 height=96></canvas><script>\n" + body.replace("__N__", str(n)) + "</script>\n"

def fonts_page(rng):
    name = rng.choice(["%dpx sans-serif" % rng.randrange(1, 200), "10px \"\"", "1e9px sans-serif", "bold italic 12px serif"])
    return HEAD + "<canvas id=c width=160 height=60></canvas><script>\n" + """
var c=document.getElementById('c'), ctx=c.getContext('2d');
var seq=['%s','13px monospace','bold 40px serif','10px ""'];
var widths=[];
for(var i=0;i<seq.length;i++){
  ctx.font=seq[i];
  var m=ctx.measureText('Hamburgefonstiv');
  widths.push(m.width);
  ok(m.width>=0,'width nonneg '+i);
  if(m.actualBoundingBoxAscent!==undefined) ok(isFinite(m.actualBoundingBoxAscent),'asc finite '+i);
  ctx.save(); ctx.font='7px sans-serif'; ctx.fillText('x',0,10); ctx.restore();
  var m2=ctx.measureText('Hamburgefonstiv');
  eq(m2.width, m.width, 'font stable after fill '+i);
}
beacon('RAN fonts widths='+widths.join(','));
""" % name + "</script>\n"

fams = [("mtext", mtext_page), ("filt", filt_page), ("state", state_page), ("fonts", fonts_page)]
rng = random.Random(0x6271)
for i in range(N):
    name, fn = fams[i % len(fams)]
    with open(os.path.join(OUT, "%s_%04d.html" % (name, i)), "w") as fh:
        fh.write(fn(rng))
print("wrote %d candidate pages to %s" % (N, OUT))
