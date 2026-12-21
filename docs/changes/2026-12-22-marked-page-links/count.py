# 12-22: marked-links/1을 족집게 강의의 기존 v6 결과에 돌려 등급 전후를 본다(계약·러너 코드 그대로, 모델·DB 없음)
import json,glob,os,sys,collections
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
from studyez_contracts.roots import generation_v6 as v6
from runner.root_v6 import page_texts
G='C:/Users/ows01/Documents/Python Scripts/Study_EZ_Open/runs/_root-generation/'
ORDER=['Essential','Core','Important','Optional']
for p in sorted(glob.glob(G+'*/packet.json')):
    d=os.path.dirname(p); j=json.load(open(p,encoding='utf-8'))
    if not os.path.exists(d+'/published.json') or not os.path.exists(d+'/v6/result.json'): continue
    r=json.load(open(d+'/v6/result.json',encoding='utf-8')); m=r['manifest']; v=m['v6']
    if not v.get('marked'): continue
    on=v6.marked_pages(v['marked'])
    links=v6.marked_links(v['questions'],v['marked'],page_texts(Path(d)/'source-0.pdf',on))
    kw=dict(cover={'cover':v.get('cover') or {},'marks':v.get('writerMarks') or [],'lines':v.get('writerLines') or []}) if v.get('coverBasis') else {}
    kw=({'cover':kw['cover']['cover'],'marks':kw['cover']['marks'],'lines':kw['cover']['lines']} if kw else {})
    if v.get('emphasisBasis'): kw['no_own']=True
    before=v6.tiers(v['questions'],v['examItems'],v['marked'],**kw)
    after=v6.tiers(v['questions'],v['examItems'],v['marked'],links=links,**kw)
    pub={q['question_id']:q['tier'] for q in r['document']['bank_snapshot']['questions']}
    same=all(before[k]['tier']==pub[k] for k in pub)
    cnt=lambda t: [collections.Counter(x['tier'] for x in t.values())[o] for o in ORDER]
    print(f"{j['runId']} {j['title']} | 공개판과 같은 계산 {same} | MK/Core/Imp/Opt {cnt(before)} → {cnt(after)}")
    qs={q['id']:q for q in v['questions']}
    for k,pg in links.items():
        if before[k]['tier']!=after[k]['tier']:
            print(f"   {k} p{qs[k].get('learning_page')}→{pg} {before[k]['tier']}→{after[k]['tier']} | {qs[k]['question'][:55]} => {str(qs[k].get('answers'))[:40]}")
