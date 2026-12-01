"""v6 선행 그래프를 한 장으로 그린다. 모델 호출 없음.

    python graph.py <v6 out 폴더> <쓸 폴더> <이름>

왼쪽이 뿌리(선행이 없는 문항), 오른쪽으로 갈수록 그 위에 선 문항이다. 화살표는 「이 문항을 먼저」.
선행도 없고 위에 선 문항도 없는 문항은 아래에 따로 모은다. 색은 등급(decay), 점선 테두리는 채우기가 더한 문항.
"""
import html, json, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2]))
from studyez_contracts.bank import importance
from grade import table
from order import order

OUT, DEST, NAME = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))
questions = read(OUT / 'questions.json')['questions']
by = {q['id']: q for q in questions}
base = {q['id'] for q in read(OUT / 'base-questions.json')['questions']} if (OUT / 'base-questions.json').exists() else set(by)
items = {i['item_id']: i for s in read(OUT / 'exam-items.json')['sources'] for i in s['items']}
reviewed = {r['id'] for r in read(OUT / 'review' / 'reviews.json')['reviews']} if (OUT / 'review' / 'reviews.json').exists() else set()
import marked as marked_module
rows = table(questions, items, 'decay', marked_module.of(OUT))
ids, skipped = order(questions)
number = {i: n + 1 for n, i in enumerate(ids)}
pre = {i: [p for p in by[i]['prerequisites'] if p in by and (i, p) not in skipped] for i in ids}
above = {i: [] for i in ids}
for i in ids:
    for p in pre[i]: above[p].append(i)
depth = {}
for i in ids: depth[i] = 1 + max((depth[p] for p in pre[i]), default=-1)   # 학습 순서가 선행을 먼저 놓으므로 한 번에 정해진다
alone = [i for i in ids if not pre[i] and not above[i]]
linked = [i for i in ids if i not in alone]

W, H, GAPX, GAPY, PAD = 250, 40, 70, 8, 20
pos = {}
for d in range(max((depth[i] for i in linked), default=0) + 1):
    column = [i for i in linked if depth[i] == d]
    want = {i: (sum(pos[p][1] for p in pre[i]) / len(pre[i]) if pre[i] else None) for i in column}
    column.sort(key=lambda i: (want[i] if want[i] is not None else 1e9, number[i]))
    y = PAD
    for i in column:
        y = max(y, want[i] if want[i] is not None else y)
        pos[i] = (PAD + d * (W + GAPX), y); y += H + GAPY
bottom = max((y for _, y in pos.values()), default=PAD) + H + 50
per_row = max(1, (max((x for x, _ in pos.values()), default=PAD) + W) // (W + 12))
for n, i in enumerate(alone): pos[i] = (PAD + (n % per_row) * (W + 12), bottom + 24 + (n // per_row) * (H + GAPY))
width = max(x for x, _ in pos.values()) + W + PAD
height = max(y for _, y in pos.values()) + H + PAD

TIER = {'Essential': 't1', 'Core': 't2', 'Important': 't3', 'Optional': 't4'}
cut = lambda s, n: (s if len(s) <= n else s[:n - 1] + '…')   # noqa: E731
one = lambda s: ' '.join(str(s).split())   # noqa: E731


def answer(q):
    if q['format'] == 'cloze':
        import re
        return ' / '.join(re.findall(r'\{([^{}]*)\}', q['question']))
    if q['format'] == 'mcq': return ' / '.join(o['text'] for o in q['options'] if o['id'] in q['answers'])
    return (' → ' if q['format'] == 'sequence' else ' / ').join(q['answers'])


parts = []
for i in linked:
    for p in pre[i]:
        (x1, y1), (x2, y2) = pos[p], pos[i]
        a, b, c, d = x1 + W, y1 + H / 2, x2, y2 + H / 2
        parts.append(f'<path class="e" data-a="{p}" data-b="{i}" d="M{a:.0f},{b:.0f} C{a + GAPX / 2:.0f},{b:.0f} {c - GAPX / 2:.0f},{d:.0f} {c:.0f},{d:.0f}"/>')
if alone: parts.append(f'<text class="h" x="{PAD}" y="{bottom + 8}">혼자 선 문항 {len(alone)}개 — 선행도 없고, 이 문항을 딛고 선 문항도 없다</text>')
for i in ids:
    q = by[i]; x, y = pos[i]; e = html.escape
    marks = ('➕' if i not in base else '') + ('⚠' if i in reviewed else '') + ('▣' if q['image'] else '')
    tip = e(f"{number[i]}. [{importance.LABEL[rows[i]['tier']]}] {one(q['question'])}\n→ {one(answer(q))}\n{i} · {q['format']} · " + (f"p.{q['learning_page']}" if q['learning_page'] is not None else '족보만'))
    parts.append(f'<g class="n {TIER[rows[i]["tier"]]}{" new" if i not in base else ""}" data-id="{i}" transform="translate({x:.0f},{y:.0f})"><title>{tip}</title>'
                 f'<rect width="{W}" height="{H}" rx="6"/><text x="8" y="16" class="q">{number[i]}. {e(cut(one(q["question"]), 24))}</text>'
                 f'<text x="8" y="32" class="a">→ {e(cut(one(answer(q)), 25))}</text><text x="{W - 6}" y="15" class="m" text-anchor="end">{marks}</text></g>')

count = Counter(importance.LABEL[rows[i]['tier']] for i in ids)
title = read(OUT / 'input.json')['title']
page = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} 선행 그래프</title><style>
:root{{--bg:#fbfaf7;--fg:#22211e;--mut:#77736a;--line:#b9b4a8;--hot:#c2410c;--t1:#f6c9b5;--t1s:#b4532a;--t2:#f7e3b0;--t2s:#a47a17;--t3:#dbe8dc;--t3s:#5f8a66;--t4:#efeeea;--t4s:#a8a49b}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1b1a18;--fg:#ece9e2;--mut:#99948a;--line:#5a564e;--hot:#fb923c;--t1:#5a2c1b;--t1s:#e08a63;--t2:#4f3f14;--t2s:#d6ad45;--t3:#24382a;--t3s:#7fb089;--t4:#2a2926;--t4s:#6d6a62}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:13px/1.5 "Pretendard","Malgun Gothic",system-ui,sans-serif}}
header{{padding:12px 16px 6px}}h1{{font-size:16px;margin:0 0 4px}}p{{margin:2px 0;color:var(--mut)}}
.k{{display:inline-block;padding:0 8px;border-radius:4px;margin-right:6px;border:1px solid}}.k1{{background:var(--t1);border-color:var(--t1s)}}.k2{{background:var(--t2);border-color:var(--t2s)}}.k3{{background:var(--t3);border-color:var(--t3s)}}.k4{{background:var(--t4);border-color:var(--t4s)}}
#box{{overflow:hidden;height:calc(100vh - 96px);border-top:1px solid var(--line);cursor:grab;touch-action:none}}svg{{display:block}}
.e{{fill:none;stroke:var(--line);stroke-width:1.1}}.e.on{{stroke:var(--hot);stroke-width:2.2}}.e.off{{opacity:.15}}
.n rect{{stroke-width:1.2}}.n.new rect{{stroke-dasharray:5 3;stroke-width:1.8}}.n.off{{opacity:.25}}.n.on rect{{stroke:var(--hot);stroke-width:2.4}}
.t1 rect{{fill:var(--t1);stroke:var(--t1s)}}.t2 rect{{fill:var(--t2);stroke:var(--t2s)}}.t3 rect{{fill:var(--t3);stroke:var(--t3s)}}.t4 rect{{fill:var(--t4);stroke:var(--t4s)}}
text{{fill:var(--fg);font-size:11.5px}}.a{{fill:var(--mut)}}.q{{font-weight:600}}.m{{font-size:10px}}.h{{font-size:13px;font-weight:600}}
</style></head><body><header><h1>{html.escape(title)} — 선행 그래프 ({len(ids)}문항, 화살표 {sum(map(len, pre.values()))}개)</h1>
<p><span class="k k1">Must-Know {count['Must-Know']}</span><span class="k k2">Core {count['Core']}</span><span class="k k3">Important {count['Important']}</span><span class="k k4">Optional {count['Optional']}</span>
점선 테두리·➕ 채우기가 더한 문항 · ⚠ 검토 의견 · ▣ 이미지 문항</p>
<p>왼쪽이 뿌리, 오른쪽이 그 위에 선 문항. 번호는 학습 순서. 문항에 마우스를 올리면 전문과 이어진 문항이 보인다. 휠로 확대, 끌어서 이동, 두 번 누르면 처음으로.</p></header>
<div id="box"><svg id="g" viewBox="0 0 {width:.0f} {height:.0f}" width="100%" height="100%" preserveAspectRatio="xMidYMin meet">{''.join(parts)}</svg></div>
<script>
const svg=document.getElementById('g'),full=[0,0,{width:.0f},{height:.0f}];let v=[...full];const set=()=>svg.setAttribute('viewBox',v.join(' '));
svg.addEventListener('wheel',e=>{{e.preventDefault();const r=svg.getBoundingClientRect(),k=e.deltaY>0?1.15:1/1.15,s=Math.max(v[2]/r.width,v[3]/r.height);
const mx=v[0]+v[2]/2+(e.clientX-r.left-r.width/2)*s,my=v[1]+(e.clientY-r.top)*s;v=[mx-(mx-v[0])*k,my-(my-v[1])*k,v[2]*k,v[3]*k];set()}},{{passive:false}});
let d=null;svg.addEventListener('pointerdown',e=>{{d=[e.clientX,e.clientY,v[0],v[1]];svg.setPointerCapture(e.pointerId)}});
svg.addEventListener('pointermove',e=>{{if(!d)return;const r=svg.getBoundingClientRect(),s=Math.max(v[2]/r.width,v[3]/r.height);v[0]=d[2]-(e.clientX-d[0])*s;v[1]=d[3]-(e.clientY-d[1])*s;set()}});
svg.addEventListener('pointerup',()=>d=null);svg.addEventListener('dblclick',()=>{{v=[...full];set()}});
const E=[...document.querySelectorAll('.e')],N=[...document.querySelectorAll('.n')];
N.forEach(n=>{{n.addEventListener('mouseenter',()=>{{const id=n.dataset.id,near=new Set([id]);
E.forEach(e=>{{const on=e.dataset.a===id||e.dataset.b===id;e.classList.toggle('on',on);e.classList.toggle('off',!on);if(on){{near.add(e.dataset.a);near.add(e.dataset.b)}}}});
N.forEach(m=>{{m.classList.toggle('off',!near.has(m.dataset.id));m.classList.toggle('on',m===n)}})}});
n.addEventListener('mouseleave',()=>{{E.forEach(e=>e.classList.remove('on','off'));N.forEach(m=>m.classList.remove('on','off'))}})}});
</script></body></html>'''
DEST.mkdir(parents=True, exist_ok=True)
(DEST / f'{NAME}-graph.html').write_text(page, encoding='utf-8')
roots = [i for i in linked if not pre[i]]
print(NAME, '| 문항', len(ids), '| 화살표', sum(map(len, pre.values())), '| 뿌리', len(roots), '| 혼자 선 문항', len(alone), '| 깊이별', sorted(Counter(depth[i] for i in linked).items()),
      '| 가장 많이 딛는 뿌리', [(number[i], len(above[i])) for i in sorted(ids, key=lambda i: -len(above[i]))[:5]], '| 크기', int(width), int(height))
