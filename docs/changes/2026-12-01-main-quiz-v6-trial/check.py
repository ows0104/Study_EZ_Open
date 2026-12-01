"""v6 형식 검사: 코드가 먼저 보고, 걸린 문항만 모델이 고친다. 두 번 고쳐도 남으면 오류로 멈춘다.

    python check.py <v6 out 폴더>

뜻을 바꾸지 않는 것은 코드가 바로 맞춘다(빈 칸 null → "", 앞뒤 공백). 그 밖의 형식 오류는 그 문항과 오류 문장만 모델에 보내
같은 id로 다시 받는다. 문항을 빼지 않는다. 결과는 questions.json을 덮어쓰고, 받은 그대로는 questions.raw.json에 남긴다.
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))


def normalize(q):
    """뜻이 같은 채로 모양만 맞춘다. 바꾼 칸의 이름을 돌려준다."""
    changed = []
    for key, empty in (('forecast', ''), ('explanation', ''), ('answers', []), ('options', []), ('prerequisites', []), ('exam', []), ('emphasis', [])):
        if q.get(key) is None:
            q[key] = empty; changed.append(key)
    for key in ('question', 'explanation', 'forecast'):
        if isinstance(q.get(key), str) and q[key] != q[key].strip():
            q[key] = q[key].strip(); changed.append(key)
    return changed


def errors(questions, items, pages, sources):
    """{문항 id: [오류 문장]}"""
    import jsonschema
    out = {}
    add = lambda i, m: out.setdefault(i, []).append(m)   # noqa: E731
    schema = read(HERE / 'questions.schema.json')['properties']['questions']['items']
    ids = [q.get('id') for q in questions]
    for q in questions:
        i = q.get('id')
        for e in jsonschema.Draft202012Validator(schema).iter_errors(q):
            add(i, '형식: ' + '.'.join(map(str, e.path)) + ' ' + e.message[:120])
        if i in out: continue
        if ids.count(i) > 1: add(i, 'id가 겹친다')
        text = q['question'] + ' '.join(q['answers']) + ' '.join(o['text'] for o in q['options'])
        if '�' in text or re.search(r'\?{2,}', text): add(i, '글자가 깨졌다')
        blanks = re.findall(r'\{[^{}]*\}', q['question'])
        if q['format'] == 'cloze':
            if not blanks or any(not b[1:-1].strip() for b in blanks): add(i, 'cloze: question에 {정답}이 있어야 한다')
            if q['answers']: add(i, 'cloze: answers는 비운다')
        elif not q['answers']: add(i, 'answers가 비었다')
        if q['format'] == 'basic' and len(q['answers']) != 1: add(i, 'basic: answers는 하나다')
        if q['format'] in ('list', 'sequence') and len(q['answers']) < 2: add(i, q['format'] + ': answers가 둘 이상이어야 한다')
        if q['format'] == 'ox':
            if q['answers'] not in (['O'], ['X']): add(i, 'ox: answers는 ["O"] 또는 ["X"]다')
            if not q['explanation']: add(i, 'ox: explanation 첫 문장에 이유를 쓴다')
        if q['format'] == 'mcq':
            option_ids = [o['id'] for o in q['options']]
            if len(option_ids) < 2 or len(option_ids) != len(set(option_ids)): add(i, 'mcq: 선지가 둘 이상이고 id가 서로 달라야 한다')
            if not q['answers'] or any(a not in option_ids for a in q['answers']): add(i, 'mcq: answers는 선지 id다')
        elif q['options']: add(i, q['format'] + ': options는 mcq에만 쓴다')
        for p in q['prerequisites']:
            if p not in ids or p == i: add(i, f'prerequisites: {p}는 다른 문항의 id여야 한다')
        for e in q['exam']:
            if e not in items: add(i, f'exam: {e}는 족보 색인에 없다')
        if q['learning_page'] is not None and q['learning_page'] > pages: add(i, f"learning_page {q['learning_page']}가 S1 쪽수 {pages}를 넘는다")
        for e in q['emphasis']:
            if e['page'] > pages: add(i, f"emphasis 쪽 {e['page']}가 S1 쪽수 {pages}를 넘는다")
        image = q['image']
        if image:
            left, top, right, bottom = image['crop']
            if image['source_id'] not in sources or image['page'] > sources[image['source_id']]: add(i, 'image: 없는 자료나 쪽이다')
            if not (left < right and top < bottom): add(i, 'image: crop은 left<right, top<bottom이다')
    return out


REPAIR = '''questions.json의 문항 일부가 형식 검사에 걸렸다. errors.json에 문항마다 걸린 이유가 있다.
걸린 문항만 형식에 맞게 고쳐 $filename 에 {"questions": [...]}로 쓴다. id는 그대로 둔다. 묻는 것과 답의 뜻은 바꾸지 않는다.
형식 설명은 task.md에 있다. 마지막 응답은 {"path": "$filename", "sha256": "그 파일의 소문자 SHA256"}만.'''


def repair(out, questions, found, attempt):
    import hashlib
    from string import Template
    from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
    from studyez_llm import codex
    work = out / f'repair-{attempt}'
    work.mkdir(exist_ok=True)
    (work / 'questions.json').write_text(json.dumps({'questions': [q for q in questions if q.get('id') in found]}, ensure_ascii=False, indent=1), encoding='utf-8')
    (work / 'errors.json').write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding='utf-8')
    (work / 'task.md').write_text((out / 'task.md').read_text(encoding='utf-8'), encoding='utf-8')
    name = 'repaired.json'
    task = Template(REPAIR).substitute(filename=name)
    info = codex.run(task + inline_inputs(work, tree_hashes(work)), blind=False, cwd=work, timeout=1200, label='v6-repair', schema=RECEIPT, system=SYSTEM)
    assert hashlib.sha256((work / name).read_bytes()).hexdigest() == json.loads(info['text'])['sha256'], 'Output receipt mismatch'
    fixed = {q['id']: q for q in read(work / name)['questions']}
    return [fixed.get(q.get('id'), q) if q.get('id') in found else q for q in questions]


if __name__ == '__main__':
    out = Path(sys.argv[1])
    questions = read(out / 'questions.json')['questions']
    if not (out / 'questions.raw.json').exists():
        (out / 'questions.raw.json').write_text(json.dumps({'questions': questions}, ensure_ascii=False, indent=1), encoding='utf-8')
    info = read(out / 'input.json')
    sources = {s['source_id']: s['page_count'] for s in info['sources']}
    items = {i['item_id'] for s in read(out / 'exam-items.json')['sources'] for i in s['items']}
    for attempt in range(3):
        fixed = {q.get('id'): c for q in questions for c in [normalize(q)] if c}
        found = errors(questions, items, sources['S1'], sources)
        print(f'형식 검사 {attempt + 1}회: 문항 {len(questions)} | 코드가 맞춘 문항 {len(fixed)} {fixed if fixed else ""} | 걸린 문항 {len(found)}')
        for i, messages in found.items(): print('  ', i, messages)
        if not found: break
        if attempt == 2: raise SystemExit('형식 오류가 두 번 고친 뒤에도 남았다: ' + ', '.join(found))
        questions = repair(out, questions, found, attempt + 1)
    (out / 'questions.json').write_text(json.dumps({'questions': questions}, ensure_ascii=False, indent=1), encoding='utf-8')
