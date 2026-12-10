#!/usr/bin/env python3
import json, glob, os, statistics
HERE=os.path.dirname(os.path.abspath(__file__))
rows=[]
for f in sorted(glob.glob(os.path.join(HERE,'trials','*.json'))):
    d=json.load(open(f)); name=os.path.basename(f)[:-5]
    for ph in d['phases']:
        rows.append({'trial':name,'mode':d['mode'],'n':d['n'],'phase':ph['label'],
          'construction_s':ph.get('construction_s'),'clause_build_s':ph.get('clause_build_s'),
          'baseline_s':ph.get('baseline_s'),'cpu_s':ph.get('cpu_s'),'wall_s':ph.get('wall_s'),
          'rss_peak_mb':ph.get('rss_peak_mb'),'eval_median_s':(ph.get('eval_s') or {}).get('median'),
          'n_seeded':ph.get('n_seeded',len(ph['seeds'])),
          'seeds_cum_s':round(sum(s['seconds'] for s in ph['seeds']),2),
          'load_start':ph['load_start'][0],'load_end':(ph.get('load_end') or [None])[0],
          'complete':bool(d.get('complete'))})
json.dump(rows,open(os.path.join(HERE,'facts.json'),'w'),indent=1)
def pct(data,q):
    s=sorted(data); return s[min(len(s)-1,max(0,int(round(q*(len(s)-1)))))]
def summ(vals):
    vals=[v for v in vals if v is not None]
    if not vals: return None
    return {'n':len(vals),'median':round(statistics.median(vals),2),
            'p90':round(pct(vals,0.9),2),'min':round(min(vals),2),'max':round(max(vals),2)}
for mode,phase in [('cold','cold-construction'),('warm','warm-construction')]:
    print(f"== {mode} {phase}")
    for n in [1,2,4,8,12,16,24]:
        rs=[r for r in rows if r['mode']==mode and r['phase']==phase and r['n']==n]
        if not rs: continue
        print(n,'constr',summ([r['construction_s'] for r in rs]),
              'cpu',summ([r['cpu_s'] for r in rs]),
              'rss',summ([r['rss_peak_mb'] for r in rs]),
              'evalmed',summ([r['eval_median_s'] for r in rs]),
              'loads',[r['load_start'] for r in rs],
              'seeded',[r['n_seeded'] for r in rs])
print("== per-trial")
for r in rows: print(r)
