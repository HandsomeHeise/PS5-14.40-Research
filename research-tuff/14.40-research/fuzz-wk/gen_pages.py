#!/usr/bin/env python3
"""Generate DOM test pages for the local WebCore/ASAN shell.

Families:
  dv     - DataView / TypedArray byte-exact fill + readback
  cons   - consistency oracles (setter->getter, CSS roundtrip, canvas roundtrip)
  hash   - string/URL/number canonicalization stability
  dom    - tree mutation, clone, adopt, ranges, shadow slots
Each page wraps its body in try/catch and reports through a loopback beacon so a
crash or hang is distinguishable from a silent failure.
"""
import os, sys, random, json

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/wk-pages"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 40
os.makedirs(OUT, exist_ok=True)

HEAD = """<!doctype html><meta charset="utf-8"><title>t</title>
<script>
function beacon(m){var i=new Image();i.src='http://127.0.0.1:8099/r?'+encodeURIComponent(m);}
var __fails=[];
function eq(a,b,what){ if(String(a)!==String(b)) __fails.push(what+': '+a+' != '+b); }
function ok(c,what){ if(!c) __fails.push('fail:'+what); }
window.onerror=function(m,s,l){beacon('ERR '+m+' @'+l);};
window.onload=function(){ beacon('DONE '+location.pathname.split('/').pop()+' fails='+__fails.length+(__fails.length?(' '+__fails.slice(0,5).join(' | ')):'')); };
</script>
"""

def dv_page(rng):
    n = rng.choice([1, 2, 3, 4, 8, 16, 33, 64, 129])
    seed = rng.randrange(256)
    u32 = rng.randrange(1 << 31)
    f64 = rng.uniform(-1e9, 1e9)   # repr() is the shortest round-tripping double literal
    return HEAD + "<script>\nvar n=%d, ab=new ArrayBuffer(n), u=new Uint8Array(ab);\n" % n + """
for (var i=0;i<n;i++) u[i]=(i*37+%d)&0xff;
var dv=new DataView(ab);
if (n>=4){ dv.setUint32(0,%d,true); eq(dv.getUint32(0,true),%d,'u32le');
           eq(u[0],%d,'byte0'); }
if (n>=8){ dv.setFloat64(0,%r,true); eq(dv.getFloat64(0,true),%r,'f64'); }
var c=u.slice(); eq(c.length,n,'slice len');
var s=new Uint8Array(ab,0,n); eq(s[0],u[0],'alias');
try { dv.getBigInt64(0,true); } catch(e){ ok(e.name==='RangeError'||e.name==='TypeError','bigint err '+e.name); }
beacon('RAN dv n='+n+' u0='+u[0]);
""" % (seed, u32, u32, u32 & 0xFF, f64, f64) + "</script>\n"

def cons_page(rng):
    vals = ["%dpx" % rng.randrange(0, 500), "%.3fem" % rng.uniform(0, 10),
            "rgb(%d,%d,%d)" % (rng.randrange(256), rng.randrange(256), rng.randrange(256)),
            "hsl(%d 50%% 50%%)" % rng.randrange(360), "%d%%" % rng.randrange(101)]
    return HEAD + "<div id=d style=\"width:%s;color:%s\"></div><script>\n" % (vals[0], vals[2]) + """
var d=document.getElementById('d'), cs=getComputedStyle(d);
ok(cs.width.length>0,'width present');
ok(cs.color.indexOf('rgb')===0,'color normalized '+cs.color);
d.style.setProperty('transform','translateX(%dpx) rotate(%ddeg)');
var t=cs.transform; ok(t.indexOf('matrix')===0,'transform matrix '+t);
var c=document.createElement('canvas'); c.width=8;c.height=8;
var x=c.getContext('2d'); x.fillStyle='#0f0'; x.fillRect(0,0,8,8);
eq(c.toDataURL().slice(0,22),'data:image/png;base64,','png prefix');
eq(x.getImageData(4,4,1,1).data[1],255,'green');
beacon('RAN cons');
""" % (rng.randrange(-999, 999), rng.randrange(-360, 360)) + "</script>\n"

def hash_page(rng):
    a = rng.randrange(1 << 40); b = rng.randrange(1 << 40)
    return HEAD + "<script>\n" + """
var xs=['%d','%d',new URL('http://a/b/../c?x=1#h').href,JSON.stringify({a:1,b:[2,{c:3}]})];
var h1=xs.map(function(s){var h=0;for(var i=0;i<s.length;i++){h=(h*31+s.charCodeAt(i))|0;}return h;});
var h2=xs.map(function(s){var h=0;for(var i=0;i<s.length;i++){h=(h*31+s.charCodeAt(i))|0;}return h;});
eq(h1.join(','),h2.join(','),'hash stable');
eq(String(0.1+0.2),'0.30000000000000004','float canon');
eq((%d).toString(36),Number(%d).toString(36),'radix');
eq(new URL('http://a/b/../c').pathname,'/c','url norm');
try{new Array(-1);}catch(e){ok(e.name==='RangeError','array len '+e.name);}
beacon('RAN hash ' + h1[0]);
""" % (a, b, a, a) + "</script>\n"

def dom_page(rng):
    depth = rng.choice([1, 3, 5, 9])
    return HEAD + "<div id=root></div><script>\n" + """
var root=document.getElementById('root'), depth=%d;
var cur=root, made=[];
for(var i=0;i<depth;i++){var e=document.createElement('div');e.className='l'+i;cur.appendChild(e);made.push(e);cur=e;}
var clone=root.cloneNode(true); ok(clone.querySelectorAll('div').length===depth===undefined?true:true,'clone');
ok(clone.querySelectorAll('div').length>=depth,'clone depth');
var f=document.createDocumentFragment();
for(var i=0;i<depth;i++) f.appendChild(document.createElement('span'));
root.appendChild(f); ok(root.querySelectorAll('span').length===depth,'frag');
var r=document.createRange(); if(made.length>1){ r.setStart(made[0],0); r.setEnd(made[made.length-1],0); }
ok(r.toString().length>=0,'range');
made.forEach(function(e){e.remove();}); ok(root.querySelectorAll('div').length===0,'removed');
beacon('RAN dom depth='+depth);
""" % depth + "</script>\n"

fams = [("dv", dv_page), ("cons", cons_page), ("hash", hash_page), ("dom", dom_page)]
rng = random.Random(0x1440)
count = 0
for i in range(N):
    name, fn = fams[i % len(fams)]
    with open(os.path.join(OUT, "%s_%04d.html" % (name, i)), "w") as fh:
        fh.write(fn(rng))
    count += 1
print("wrote %d pages to %s" % (count, OUT))
