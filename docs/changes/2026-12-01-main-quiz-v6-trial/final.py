"""v6 결과를 사람이 읽는 한 장으로: 학습 순서대로, 등급·근거·검토 의견을 붙인다. 모델 호출 없음.

    python final.py <v6 out 폴더> <쓸 폴더> <이름>

<쓸 폴더>/<이름>.md 와 이미지 문항의 잘라 낸 그림 <쓸 폴더>/<이름>-img/ 를 쓴다.
등급의 물려받기는 decay(사용자 2026-12-01: max(원래 등급, 위에 선 문항 등급 - 1)).
"""
import json, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))
from studyez_contracts.bank import importance
from grade import TIERS, table
from order import order

OUT, DEST, NAME = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))
questions = read(OUT / 'questions.json')['questions']
base = {q['id'] for q in read(OUT / 'base-questions.json')['questions']} if (OUT / 'base-questions.json').exists() else {q['id'] for q in questions}
items = {i['item_id']: i for s in read(OUT / 'exam-items.json')['sources'] for i in s['items']}
reviews = {}
if (OUT / 'review' / 'reviews.json').exists():
    for r in read(OUT / 'review' / 'reviews.json')['reviews']: reviews.setdefault(r['id'], []).append(r)
import marked as marked_module
MARKED = marked_module.of(OUT)
rows = table(questions, items, 'decay', MARKED)
chosen = read(OUT / 'choices.json')['choices'] if (OUT / 'choices.json').exists() else {}
plain = table(questions, items, 'none', MARKED)
ids, skipped = order(questions)
by = {q['id']: q for q in questions}
number = {i: n + 1 for n, i in enumerate(ids)}
KIND = {'wrong': '자료를 잘못 옮김', 'conflict': '자료끼리 다름', 'current': '현재 의학과 다름'}
EMPH = {'learning_objective': '학습목표', 'slide_emphasis': '슬라이드 강조', 'professor_remark': '교수 설명', 'writer_stamp': '필기자 스탬프', 'writer_mark': '필기자 표시', 'last_year_emphasis': '작년 강조'}
one = lambda s: ' '.join(str(s).split())   # noqa: E731


def picture(q):
    from PIL import Image
    image = q['image']
    source = OUT / 'material' / f"{image['source_id']}-{image['page']:04d}.png"
    folder = DEST / f'{NAME}-img'; folder.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as page:
        w, h = page.size; left, top, right, bottom = image['crop']
        page.crop((int(left * w), int(top * h), int(right * w), int(bottom * h))).save(folder / f"{q['id']}.png")
    return f"{NAME}-img/{q['id']}.png"


tier = lambda i: importance.LABEL[rows[i]['tier']]   # noqa: E731
count = Counter(tier(i) for i in ids)
lines = [f"# {read(OUT / 'input.json')['title']} — v6 결과 {len(ids)}문항", '',
         f"- 등급: " + ' · '.join(f'{importance.LABEL[t]} {count[importance.LABEL[t]]}' for t in TIERS),
         f"- 최초 출제 {len(base & set(ids))}문항 + 채우기 {len(ids) - len(base & set(ids))}문항(➕ 표시)",
         f"- 의학 검토 의견 {sum(map(len, reviews.values()))}개(⚠ 표시) | 이미지 문항 {sum(1 for q in questions if q['image'])}개 | 순서에서 건너뛴 선행 {len(skipped)}줄",
         f"- 객관식 선지가 붙은 문항 {len(chosen)}개(의학 검토가 본 뒤)",
         '- 번호는 학습 순서다(쪽이 낮은 것부터, 선행 문항 먼저). 「선행」의 번호도 이 순서 번호다.', '']
for i in ids:
    q = by[i]; r = rows[i]
    rose = ' ↑물려받음' if r['rule'] == 'carries' and plain[i]['tier'] != r['tier'] else ''
    page = f"p.{q['learning_page']}" if q['learning_page'] is not None else '족보만'
    lines += [f"### {number[i]}. [{tier(i)}{rose}] {'➕ ' if i not in base else ''}{one(q['question'])}", '']
    if q['image']: lines += [f"![{i}]({picture(q)})", f"<sub>{q['image']['source_id']} p.{q['image']['page']}</sub>", '']
    if q['format'] == 'mcq':
        lines += [f"- {'**' if o['id'] in q['answers'] else ''}{o['id']}. {one(o['text'])}{'** ✔' if o['id'] in q['answers'] else ''}" for o in q['options']] + ['']
    elif q['format'] == 'sequence': lines += ['**답:** ' + ' → '.join(map(one, q['answers'])), '']
    elif q['format'] != 'cloze': lines += ['**답:** ' + ' / '.join(map(one, q['answers'])), '']
    if q['explanation']: lines += [f"해설: {one(q['explanation'])}", '']
    if i in chosen: lines += ['선지: ' + ' · '.join(('**' + one(o['text']) + '** ✔') if o['id'] in chosen[i]['correct_ids'] else one(o['text']) for o in chosen[i]['choices']), '']
    meta = [f"`{i}` {q['format']} · {page}"]
    if q['prerequisites']: meta.append('선행 ' + ', '.join(str(number[p]) for p in q['prerequisites'] if p in number))
    if q['exam']: meta.append('족보 ' + ', '.join(e.split(':', 1)[1] + ('' if items.get(e, {}).get('own') else '(참고)') for e in q['exam']))
    if q['emphasis']: meta.append('강조 ' + ', '.join(sorted({EMPH[e['kind']] for e in q['emphasis']})))
    lines += ['<sub>' + ' | '.join(meta) + '</sub>', '']
    if (q['forecast'] or '').strip(): lines += [f"> 교수의 말: {one(q['forecast'])}", '']
    for v in reviews.get(i, []): lines += [f"> ⚠ **{KIND[v['kind']]}** — {one(v['note'])}" + (f" ({v['where']})" if v.get('where') else ''), '']
DEST.mkdir(parents=True, exist_ok=True)
(DEST / f'{NAME}.md').write_text('\n'.join(lines), encoding='utf-8')
print(NAME, len(ids), dict(count), '| 건너뛴 선행', skipped, '| 물려받아 오른', sum(1 for i in ids if plain[i]['tier'] != rows[i]['tier']))
