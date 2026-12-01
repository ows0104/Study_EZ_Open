"""v6 채우기: 족보 문항·교수의 말·발문이 그냥 준 연결을 하나씩 확인하고 빠진 문항만 더 쓴다. 게시·서버 호출 없음.

    python fill_v6.py <questions 폴더> <out 폴더>

철학·형식·규칙·필드 설명은 prompt.md의 것을 그대로 옮겨 쓴다(두 지시문이 갈라지지 않게).
결과 questions.json은 원래 문항 + 새 문항이다.
"""
import hashlib, json, re, shutil, sys, time
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
from studyez_llm import codex

QDIR, OUT = Path(sys.argv[1]), Path(sys.argv[2])
FILENAME = 'cover.json'
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))
base = read(QDIR / 'questions.json')['questions']
if not (OUT / FILENAME).exists():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copytree(QDIR / 'material', OUT / 'material')
    for name in ('exam-items.json', 'input.json', 'questions.schema.json'):
        shutil.copyfile(QDIR / name, OUT / name)
    (OUT / 'questions.json').write_text(json.dumps({'questions': base}, ensure_ascii=False, indent=1), encoding='utf-8')
    prompt = (HERE / 'prompt.md').read_text(encoding='utf-8')
    part = lambda a, b: prompt[prompt.index(a):prompt.index(b)].rstrip()   # noqa: E731
    fields = prompt[prompt.index('- learning_page:'):].rstrip()
    title = read(OUT / 'input.json')['title']
    task = Template((HERE / 'fill-prompt.md').read_text(encoding='utf-8')).substitute(
        title=title, filename=FILENAME, next='Q%03d' % (len(base) + 1), fields=fields,
        philosophy=part('# 2. 철학', '# 3. 형식'), format=part('# 3. 형식', '# 4. 규칙'), rules=part('# 4. 규칙', '# 5. 계약'))
    sys.path.insert(0, str(HERE)); import marked
    if marked.SIGN in (QDIR / 'task.md').read_text(encoding='utf-8'):   # 최초 출제가 족집게 문단을 받았으면 채우기도 받는다
        task = marked.into(task, marked.paragraph(marked.of(OUT)))
    (OUT / 'task.md').write_text(task, encoding='utf-8')
    frozen = tree_hashes(OUT)
    started = time.time()
    info = codex.run(task + inline_inputs(OUT, frozen), blind=False, cwd=OUT, timeout=2400, label='v6-fill', schema=RECEIPT, system=SYSTEM)
    (OUT.parent / (OUT.name + '.model-response.json')).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
    receipt = json.loads(info['text'])
    assert receipt['path'] == FILENAME and hashlib.sha256((OUT / FILENAME).read_bytes()).hexdigest() == receipt['sha256'], 'Output receipt mismatch'
    for rel, expected in frozen.items():
        assert hashlib.sha256((OUT / rel).read_bytes()).hexdigest() == expected, 'Model modified input ' + rel
    print(f"fill {(time.time()-started)/60:.1f} min · usage {info.get('usage')}", flush=True)

cover = read(OUT / FILENAME)
new = cover['questions']
import jsonschema
errors = list(jsonschema.Draft202012Validator(read(HERE / 'questions.schema.json')).iter_errors({'questions': base + new})) if new else []
ids = [q['id'] for q in base + new]
assert len(ids) == len(set(ids)), '문항 id가 겹친다'
known, fresh = set(ids), {q['id'] for q in new}
items = [i for s in read(QDIR / 'exam-items.json')['sources'] for i in s['items']]
own = [i['item_id'] for i in items if i['own']] or [i['item_id'] for i in items]
rows = {e['item_id']: e for e in cover['exam']}
twists = [(e['item_id'], w) for e in cover['exam'] for w in e.get('twists', [])]
groups = [cover['exam'], [w for _, w in twists], cover['remarks'], cover['roots']]
bad = sorted({q for g in groups for e in g for k in ('asked_by', 'given_by') for q in e.get(k, []) if q not in known})
print(f"새 문항 {len(new)} (원래 {len(base)}) | 형식 오류 {len(errors)} | 없는 문항 id {bad}")
inside = [i for i in own if i in rows and not rows[i]['outside'].strip()]


def tally(entries):
    had = sum(1 for e in entries if set(e['asked_by']) - fresh)
    wrote = sum(1 for e in entries if e['asked_by'] and not set(e['asked_by']) - fresh)
    return f"원래 있음 {had} · 새로 씀 {wrote} · 없음 {len(entries) - had - wrote}"


print(f"족보 {len(own)}: 범위 밖 {sum(1 for i in own if i in rows and rows[i]['outside'].strip())} · 보고에서 빠짐 {[i for i in own if i not in rows]} | 정답의 연결: {tally([rows[i] for i in inside])}")
print(f"오답 선지 {len(twists)}: {tally([w for _, w in twists])}")
print(f"교수의 말 {len(cover['remarks'])}: {tally(cover['remarks'])}")
print(f"발문이 그냥 준 연결 {len(cover['roots'])}: {tally(cover['roots'])}")
cited = {q for g in groups for e in g for q in e['asked_by']}
count = {name: len({q for e in g for q in e['asked_by']} & fresh) for name, g in zip(('족보 정답', '오답 선지', '교수의 말', '뿌리'), groups)}
print('쪽 번호가 없는 새 문항(강의록으로 답할 수 없는 것)', [q['id'] for q in new if q['learning_page'] is None])
print('새 문항이 걸린 목록(겹침 있음)', count, '| 어디에도 안 걸린 새 문항', sorted(fresh - cited))
(OUT / 'base-questions.json').write_text(json.dumps({'questions': base}, ensure_ascii=False, indent=1), encoding='utf-8')
(OUT / 'questions.json').write_text(json.dumps({'questions': base + new}, ensure_ascii=False, indent=1), encoding='utf-8')
