import json, collections, fitz, re, sys, copy
from pathlib import Path
sys.path.insert(0, r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\.runtime\main-quiz-2251dd6b07da')
from studyez_contracts.roots import generation_v6 as v6
R = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_root-generation')
tok=lambda s: {w for w in re.findall(r'[a-z0-9]{4,}|[가-힣]{2,}', s.lower())}
STOP={'with','from','that','this','have','been','were','which','into','than','other','based','using','between','their','there','these'}
T=['Essential','Core','Important','Optional']
rows=[]; sample=None
for d in R.iterdir():
    if not (d/'v6/result.json').exists(): continue
    pk=json.loads((d/'packet.json').read_text(encoding='utf-8')); m=json.loads((d/'v6/result.json').read_text(encoding='utf-8'))['manifest']['v6']
    qs=m['questions']; doc=fitz.open(d/'source-0.pdf')
    marks=[]
    for i,p in enumerate(doc,1):
        for a in p.annots():
            if a.type[1] in('Highlight','Underline'):
                t=' '.join(p.get_textbox(a.rect).split())
                if len(t)>=2: marks.append((i,t))
    byp=collections.defaultdict(list)
    for q in qs: byp[q['learning_page']].append(q)
    hitA=collections.defaultdict(list); hitQ=set(); mA=mQ=mNoq=mNone=0
    for pg,t in marks:
        tk=tok(t)-STOP
        if not byp[pg]: mNoq+=1; continue
        a=[q for q in byp[pg] if tk & tok(' '.join(map(str,q['answers']))+' '+' '.join(v6.blanks(q) if q['format']=='cloze' else []))]
        b=[q for q in byp[pg] if tk & tok(q['question'])]
        if a:
            mA+=1
            for q in a: hitA[q['id']].append(t)
        elif b: mQ+=1; hitQ|={q['id'] for q in b}
        else: mNone+=1
    had={q['id'] for q in qs if any(e['kind']=='writer_mark' for e in q.get('emphasis',[]))}
    q2=copy.deepcopy(qs)
    for q in q2:
        if q['id'] in hitA and q['id'] not in had:
            q.setdefault('emphasis',[]).append({'kind':'writer_mark','page':q['learning_page'],'quote':hitA[q['id']][0][:100]})
    t0=v6.tiers(qs, m['examItems'], m.get('marked'), cover=m['cover'], marks=m.get('writerMarks'))
    try: t1=v6.tiers(q2, m['examItems'], m.get('marked'), cover=m['cover'], marks=m.get('writerMarks'))
    except Exception as e: t1=None; err=str(e)[:100]
    c0=collections.Counter(x['tier'] for x in t0.values()); c1=collections.Counter(x['tier'] for x in t1.values()) if t1 else {}
    rows.append((pk['runId'],'표시',len(marks),'답에맞음',mA,'발문만',mQ,'안맞음',mNone,'그쪽문항없음',mNoq,'| 모델이 적은 문항',len(had),'코드가 찾은 문항',len(hitA),'겹침',len(had&set(hitA)),'| 등급',[c0[t] for t in T],'→',[c1[t] for t in T] if t1 else err,'족집게' if m.get('marked') else ''))
    if pk['runId']=='261202_05':
        sample=[(q['id'],q['learning_page'],t0[q['id']]['tier'],t1[q['id']]['tier'],hitA[q['id']][0][:40],str(q['answers'])[:50]) for q in qs if q['id'] in hitA and t0[q['id']]['tier']!=t1[q['id']]['tier']]
        print(json.dumps(qs[49].get('emphasis'),ensure_ascii=False))
for r in sorted(rows): print(*r)
print('--- 05 등급이 바뀌는 문항')
for s in sample: print(*s)
