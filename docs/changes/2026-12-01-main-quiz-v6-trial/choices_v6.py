"""v6 객관식 선지: 모델은 오답만 쓰고, 정답 선지는 코드가 문항의 정답에서 만든다. 게시·서버 호출 없음.

    python choices_v6.py <문항 폴더>

대상은 basic·list·cloze·sequence 가운데 Optional이 아닌 문항이다(ox·mcq는 문항이 이미 선지다. Optional의 뒤 단계는 미룬다 — 사용자 2026-12-01).
결과는 <문항 폴더>/choices/choices.json(모델이 쓴 그대로)과 <문항 폴더>/choices.json(검사를 거쳐 문항에 붙일 선지).
문항은 바꾸지도 빼지도 않는다. 오답이 2개가 안 되거나 검사에 걸린 문항은 선지 없이 주관식으로 남는다.
"""
import hashlib, json, re, shutil, sys, time, unicodedata
from collections import Counter
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2]))
from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
from studyez_llm import codex
from grade import table

QDIR = Path(sys.argv[1]); OUT = QDIR / 'choices'; FILENAME = 'choices.json'
FORMATS = ('basic', 'list', 'cloze', 'sequence'); MIN_WRONG = 2; IDS = 'ABCDEFGHIJKLMNOP'
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))
norm = lambda t: ''.join(c for c in unicodedata.normalize('NFKC', t or '').casefold() if c.isalnum())   # noqa: E731
questions = read(QDIR / 'questions.json')['questions']
by = {q['id']: q for q in questions}
items = {i['item_id']: i for s in read(QDIR / 'exam-items.json')['sources'] for i in s['items']}
tiers = table(questions, items, 'decay')
targets = [q['id'] for q in questions if q['format'] in FORMATS and tiers[q['id']]['tier'] != 'Optional']
blanks = lambda q: re.findall(r'\{([^{}]*)\}', q['question'])   # noqa: E731


def correct(q):
    """선지에 그대로 들어갈 정답 글."""
    if q['format'] == 'list': return list(q['answers'])
    if q['format'] == 'sequence': return [' → '.join(q['answers'])]
    if q['format'] == 'cloze': return [' / '.join(blanks(q))]
    return [q['answers'][0]]


def shown(q, w):
    """오답 한 줄이 화면에 보일 글. 모양이 안 맞으면 None."""
    need = len(q['answers']) if q['format'] == 'sequence' else len(blanks(q)) if q['format'] == 'cloze' and len(blanks(q)) > 1 else 0
    if not need: return (w.get('text') or '').strip() or None
    parts = [p.strip() for p in w.get('parts') or []]
    if len(parts) != need or not all(parts): return None
    if q['format'] == 'sequence' and sorted(map(norm, parts)) != sorted(map(norm, q['answers'])): return None
    return (' → ' if q['format'] == 'sequence' else ' / ').join(parts)


if not (OUT / FILENAME).exists():
    OUT.mkdir(exist_ok=True)
    if not (OUT / 'material').exists(): shutil.copytree(QDIR / 'material', OUT / 'material')
    for name in ('exam-items.json', 'input.json'): shutil.copyfile(QDIR / name, OUT / name)
    keep = ('id', 'format', 'question', 'answers', 'options', 'explanation', 'learning_page', 'exam', 'image')
    (OUT / 'questions.json').write_text(json.dumps({'questions': [{k: q[k] for k in keep} for q in questions]}, ensure_ascii=False, indent=1), encoding='utf-8')
    (OUT / 'targets.json').write_text(json.dumps({'targets': targets}, ensure_ascii=False), encoding='utf-8')
    task = Template((HERE / 'choices-prompt.md').read_text(encoding='utf-8')).substitute(title=read(OUT / 'input.json')['title'], filename=FILENAME)
    (OUT / 'task.md').write_text(task, encoding='utf-8')
    frozen = tree_hashes(OUT)
    started = time.time()
    info = codex.run(task + inline_inputs(OUT, frozen), blind=False, cwd=OUT, timeout=2400, label='v6-choices', schema=RECEIPT, system=SYSTEM)
    (QDIR / 'choices.model-response.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
    assert hashlib.sha256((OUT / FILENAME).read_bytes()).hexdigest() == json.loads(info['text'])['sha256'], 'Output receipt mismatch'
    for rel, expected in frozen.items():
        assert hashlib.sha256((OUT / rel).read_bytes()).hexdigest() == expected, 'Model modified input ' + rel
    print(f"choices {(time.time()-started)/60:.1f} min · usage {info.get('usage')}", flush=True)

rows = {r['id']: r for r in read(OUT / FILENAME)['choices']}
result, dropped, skipped, source = {}, [], {}, Counter()
for i in targets:
    q = by[i]; row = rows.get(i)
    if row is None: skipped[i] = '모델이 줄을 쓰지 않았다'; continue
    right = correct(q); taken = {norm(t) for t in right}; stem = norm(q['question']); good = []
    for w in row.get('wrong') or []:
        text = shown(q, w)
        why = ('모양이 형식과 다르다' if text is None else '정답과 같다' if norm(text) in taken else '이유가 없다' if not (w.get('why_wrong') or '').strip()
               else '발문에 그대로 있다' if q['format'] != 'cloze' and len(norm(text)) >= 2 and norm(text) in stem
               else '족보 id가 색인에 없다' if w.get('from') == 'jokbo' and w.get('exam') not in items else '')
        if why: dropped.append((i, text or str(w.get('parts') or w.get('text')), why)); continue
        taken.add(norm(text)); good.append({'text': text, 'from': w.get('from', ''), 'exam': w.get('exam', ''), 'why_wrong': w['why_wrong'].strip()})
    if len(good) < MIN_WRONG: skipped[i] = (row.get('skip') or '').strip() or f'쓸 수 있는 오답 {len(good)}개'; continue
    source.update(w['from'] for w in good)
    ordered = sorted([*((t, None) for t in right), *((w['text'], w) for w in good)], key=lambda p: hashlib.sha256(f'{i}\n{norm(p[0])}'.encode()).hexdigest())
    result[i] = {'choices': [{'id': IDS[n], 'text': t} for n, (t, _) in enumerate(ordered)],
                 'correct_ids': [IDS[n] for n, (_, w) in enumerate(ordered) if w is None],
                 'wrong': {IDS[n]: {k: w[k] for k in ('from', 'exam', 'why_wrong')} for n, (_, w) in enumerate(ordered) if w is not None}}
(QDIR / 'choices.json').write_text(json.dumps({'choices': result, 'skipped': skipped}, ensure_ascii=False, indent=1), encoding='utf-8')
extra = sorted(set(rows) - set(targets))
print(f"문항 {len(questions)} | 대상 {len(targets)} (ox·mcq {sum(q['format'] not in FORMATS for q in questions)}, Optional {sum(1 for q in questions if q['format'] in FORMATS and q['id'] not in targets)} 제외)"
      f" | 선지 붙음 {len(result)} | 선지 없이 남음 {len(skipped)} | 빠진 오답 {len(dropped)} | 대상 밖 줄 {extra}")
print('오답 수', sorted(Counter(len(r['wrong']) for r in result.values()).items()), '| 출처', dict(source))
for i, why in skipped.items(): print('  선지 없음', i, by[i]['question'][:50], '—', why[:80])
for i, text, why in dropped: print('  빠진 오답', i, text[:50], '—', why)
