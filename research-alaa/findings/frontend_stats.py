#!/usr/bin/env python3
"""Quantitative front-end analysis of the p1075/p109x beacon log (14.40 chain).

Usage: python frontend_stats.py [logfile] [--since HH:MM:SS] [--until HH:MM:SS]
Groups beacons into runs per probe prefix (<PREFIX>-START .. next START) and
classifies the front-end outcome (stage 1 BAD-P, NOFOUND, stage-6 NOHIT,
reached ARW, complete, post-front-end crash).
"""
import re, sys, urllib.parse, collections, statistics

def load(path):
    pat = re.compile(r'^\[(\d\d):(\d\d):(\d\d)\]\s+(\S+)\s*(.*)$')
    ev = []
    for ln in open(path, encoding='utf-8', errors='replace'):
        m = pat.match(ln.rstrip('\n'))
        if not m:
            continue
        t = f"{m.group(1)}:{m.group(2)}:{m.group(3)}"
        dec = urllib.parse.unquote((m.group(4) + ' ' + m.group(5)).strip())
        parts = dec.split(' ', 1)
        ev.append((t, parts[0], parts[1] if len(parts) > 1 else ''))
    return ev

def split_runs(ev, since='00:00:00', until='99:59:59'):
    prefs = []
    for t, tag, msg in ev:
        if tag.endswith('-START'):
            p = tag[:-6]
            if re.match(r'P10\d\d$', p) and p not in prefs:
                prefs.append(p)
    rows = []
    for pref in prefs:
        runs = []
        cur = None
        for t, tag, msg in ev:
            if tag == pref + '-START':
                if cur:
                    runs.append(cur)
                cur = {'start': t, 'ev': []}
            if cur is not None and tag.startswith(pref + '-'):
                cur['ev'].append((t, tag[len(pref) + 1:], msg))
        if cur:
            runs.append(cur)
        for r in runs:
            if not (since <= r['start'] <= until):
                continue
            d = {'t': r['start'], 'pref': pref}
            d['hits'] = 0
            for tt, tag, msg in r['ev']:
                if tag == 'HIT1':
                    m = re.search(r'iter=(\d+).*?p=(0x[0-9a-f]+)', msg)
                    if m:
                        it = int(m.group(1)); p = int(m.group(2), 16)
                        d['hits'] += 1
                        if 'hit_iter' not in d:      # first HIT1 of the run
                            d['hit_iter'] = it
                            d['p'] = p
                            d['ptype'] = 'PTR' if (0x1000000000 <= p < 0x1008000000 and p % 8 == 0) else hex(p)
                        else:
                            d.setdefault('hit_iters', []).append(it)
                elif tag == 'BAD-P':
                    d['badp'] = msg
                    d['badp_hits'] = d.get('badp_hits', 0) + 1
                elif tag in ('REGROOM', 'REGROOM-P'): d['regrooms'] = d.get('regrooms', 0) + 1
                elif tag == 'AUTORETRY': d['autoretry'] = msg
                elif tag == 'FAIL': d['fail'] = msg
                elif tag == 'AUTOEXHAUST': d['autoexhaust'] = msg
                elif tag == 'BADP-RECOVERED': d['badp_recovered'] = msg
                elif tag == 'ARRAY-HIT':
                    m = re.search(r'idx=(\d+)', msg)
                    if m: d['ah_idx'] = int(m.group(1))
                    d['ah'] = True
                elif tag == 'R4':
                    m = re.search(r'bfK=(0x[0-9a-f]+)', msg); d['bfK'] = int(m.group(1), 16) if m else None
                elif tag == 'R8':
                    m = re.search(r'bf=(0x[0-9a-f]+)', msg); d['bfOOB'] = int(m.group(1), 16) if m else None
                elif tag == 'FOUND':
                    m = re.search(r'k=(\d+)', msg); d['found_k'] = int(m.group(1)) if m else None
                    m = re.search(r'cidx=(\d+)', msg); d['found_cidx'] = int(m.group(1)) if m else None
                elif tag == 'NOFOUND': d['nofound'] = True
                elif tag == 'NOKEEP': d['nokeep'] = True
                elif tag == 'NOHIT':
                    d['nohit'] = msg
                    m = re.search(r'stage=(\d+)', msg); d['nohit_stage'] = int(m.group(1)) if m else None
                    m = re.search(r'armedHits=(\d+)', msg); d['armedHits'] = int(m.group(1)) if m else None
                elif tag == 'DONE':
                    d['done'] = msg
                elif tag == 'ARWREAD': d['arw'] = True
                elif tag == 'TA3': d['ta3'] = True
                elif tag in ('BAD-B', 'BAD-K', 'BAD-BFK', 'BAD-R7', 'BAD-R8', 'BAD-M', 'BAD-TA0', 'BAD-TA', 'BAD-P'):
                    d['bad_' + tag] = msg
            # classify (p1092: final FAIL/DONE decides; BAD-P may be recovered in-page)
            if 'done' in d and d['done'].endswith('complete'):
                cls = 'COMPLETE'
            elif 'fail' in d:
                m = re.search(r'reason=([^ ]+)', d['fail']); cls = 'FAIL:' + (m.group(1) if m else '?')
            elif 'done' in d and d['done'].endswith('-nofound'):
                cls = 'NOFOUND'
            elif 'done' in d and d['done'].endswith('-nokeep'):
                cls = 'NOKEEP'
            elif 'done' in d and d['done'].endswith('-nohit') and d.get('badp_hits', 0) >= 1 and d.get('badp_hits', 0) >= d.get('hits', 0):
                cls = 'BAD-P'
            elif 'done' in d and d['done'].endswith('-nohit') and (d.get('nohit_stage') or 0) > 1:
                cls = f"NOHIT-stage{d['nohit_stage']}"
            elif d.get('ta3') or d.get('arw') or d.get('found_k') is not None:
                cls = 'POSTFE-CRASH'
            elif 'done' in d:
                cls = 'DONE-other:' + d['done']
            elif 'badp' in d:
                cls = 'BAD-P(open)'
            elif 'nohit' in d:
                cls = 'NOHIT-iter'
            else:
                cls = 'EARLY-NODONE'
            d['cls'] = cls
            rows.append(d)
    return rows

def main():
    args = sys.argv[1:]
    path = args[0] if args and not args[0].startswith('--') else \
        r"C:\Users\BBC\Desktop\PS5 14.40\research-alaa\exploit\host\logs\beacons_20261221_062628.log"
    since = '00:00:00'; until = '99:59:59'
    for i, a in enumerate(args):
        if a == '--since': since = args[i + 1]
        if a == '--until': until = args[i + 1]
    ev = load(path)
    rows = split_runs(ev, since, until)
    rows.sort(key=lambda r: r['t'])
    print(f"=== {path}  since={since} until={until}  runs={len(rows)}")
    print("\n-- outcomes (all) --")
    c = collections.Counter(r['cls'] for r in rows)
    for k, v in c.most_common():
        print(f"  {v:4d}  {100*v/len(rows):5.1f}%  {k}")
    fe_ok = sum(1 for r in rows if r['cls'] in ('COMPLETE', 'POSTFE-CRASH'))
    print(f"  front-end success (reached stage 13/ARW): {fe_ok}/{len(rows)} = {100*fe_ok/len(rows):.1f}%")
    print("\n-- outcomes by probe prefix --")
    byp = collections.defaultdict(collections.Counter)
    for r in rows: byp[r['pref']][r['cls'].split(':')[0]] += 1
    for p in sorted(byp):
        tot = sum(byp[p].values())
        print(f"  {p} n={tot:3d}  " + " ".join(f"{k}={v}" for k, v in byp[p].most_common()))
    print("\n-- HIT1 pointer type vs iteration (valid pointer only) --")
    ptrs = [r for r in rows if r.get('ptype') == 'PTR']
    bads = [r for r in rows if r.get('ptype') not in (None, 'PTR')]
    print(f"  PTR {len(ptrs)}, BAD {len(bads)}")
    print("  PTR hititer histogram:", sorted(collections.Counter(r['hit_iter'] for r in ptrs).items()))
    bc = collections.Counter(r['ptype'] for r in bads)
    print("  BAD-P values:", dict(bc))
    print("  BAD hititer histogram:", sorted(collections.Counter(r['hit_iter'] for r in bads).items()))
    ptr_early = sum(1 for r in ptrs if r['hit_iter'] <= 19)
    bad_late = sum(1 for r in bads if r['hit_iter'] >= 23)
    print(f"  PTR with hit_iter<=19: {ptr_early}/{len(ptrs)}; BAD with hit_iter>=23: {bad_late}/{len(bads)}")
    # conditional pipeline
    for stage, key in [('stage1 PTR', lambda r: r.get('ptype') == 'PTR')]:
        sel = [r for r in ptrs]
        print("\n-- conditional pipeline after valid HIT1 P (n=%d) --" % len(sel))
        print("  ARRAY-HIT reached:", sum(1 for r in sel if r.get('ah')), " (stage6 NOHIT:", sum(1 for r in sel if r['cls'].startswith('NOHIT-stage6')), ")")
        s8 = [r for r in sel if r.get('bfOOB') is not None]
        print("  R8 reached:", len(s8))
        found = [r for r in s8 if r.get('found_k') is not None]
        print("  FOUND (stage9):", len(found), "/", len(s8), "=", f"{100*len(found)/max(1,len(s8)):.1f}%", "  NOFOUND:", sum(1 for r in s8 if r.get('nofound')))
        print("  FOUND k:", sorted(collections.Counter(r['found_k'] for r in found).items()))
        print("  FOUND cidx:", sorted(collections.Counter(r['found_cidx'] for r in found).items()))
        print("  NOFOUND hitIdx/HIT? :", sorted(collections.Counter((r.get('ah_idx'), r.get('p')) for r in s8 if r.get('nofound')).items())[:12])
        print("  FOUND hitIdx:", sorted(collections.Counter(r.get('ah_idx') for r in found).items()))
    # stage6 nohit detail
    print("\n-- stage-6 NOHIT / other anomalies --")
    for r in rows:
        if r['cls'].startswith('NOHIT-stage') or r['cls'] == 'BAD-other' or r['cls'].startswith('NOKEEP'):
            print("  ", r['t'], r['pref'], r['cls'], {k: r[k] for k in ('hit_iter','ah_idx','bfK','nohit','armedHits') if k in r})
    print("\n-- parameter variations (START msg) --")
    # parse START messages again quickly
    starts = collections.Counter()
    for t, tag, msg in ev:
        if tag.endswith('-START') and since <= t <= until:
            starts[re.sub(r'^p?\d+[-:]?v?\d*\s*', '', msg)[:160]] += 1
    for k, v in starts.most_common(10):
        print(f"  {v:4d}  {k}")

if __name__ == '__main__':
    main()
