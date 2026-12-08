import collections, glob, json, os
from studyez_contracts.roots import generation_v6 as v6
R = r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_root-generation'
ORDER = ['Essential', 'Core', 'Important', 'Optional']
by_run = {}
for p in sorted(glob.glob(os.path.join(R, '*', 'v6', 'result.json')), key=os.path.getmtime):
    pk = json.load(open(os.path.join(os.path.dirname(os.path.dirname(p)), 'packet.json'), encoding='utf-8'))
    by_run[(pk['subject'], pk['runId'])] = json.load(open(p, encoding='utf-8'))
tot = [collections.Counter(), collections.Counter()]
changed = 0
for (subj, rid), r in sorted(by_run.items()):
    m = r['manifest']['v6']
    args = (m['questions'], m['examItems'], m.get('marked'))
    kw = dict(cover=m.get('cover') or {}, marks=m.get('writerMarks') or [], lines=m.get('writerLines') or [])
    a, b = v6.tiers(*args, **kw), v6.tiers(*args, **kw, no_own=True)
    if a != b:
        changed += 1
        ca, cb = (collections.Counter(x['tier'] for x in t.values()) for t in (a, b))
        tot[0].update(ca); tot[1].update(cb)
        down = [k for k in a if ORDER.index(b[k]['tier']) > ORDER.index(a[k]['tier'])]
        print(subj, rid, [ca[t] for t in ORDER], '->', [cb[t] for t in ORDER], 'down', len(down))
print('changed lectures', changed, [tot[0][t] for t in ORDER], '->', [tot[1][t] for t in ORDER])
