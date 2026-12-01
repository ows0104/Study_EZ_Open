"""v6 대조: 문항과 독립 연결 목록을 한 호출로 대조하고, 빈 연결을 코드로 가른다. 게시·서버 호출 없음.

    python match_v6.py <questions 폴더> <links 폴더> <out 폴더>

채울 후보(코드가 고른다): 답으로 묻는 문항이 없는 연결 가운데
  ① 올해 교수 족보가 물은 것  ② 교수의 예고·강조 발언이 붙은 것  ③ 어느 문항의 발문·해설이 그냥 준 것.
나머지 빈 연결은 「안 쓴 연결」 목록으로만 남긴다.
"""
import hashlib, json, shutil, sys, time
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
from studyez_llm import codex

QDIR, LDIR, OUT = (Path(a) for a in sys.argv[1:4])
FILENAME = 'matches.json'
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))
if not (OUT / FILENAME).exists():
    OUT.mkdir(parents=True, exist_ok=True)
    questions = [{k: q[k] for k in ('id', 'format', 'question', 'answers', 'options')} for q in read(QDIR / 'questions.json')['questions']]
    links = [{k: l[k] for k in ('id', 'link', 'under')} for l in read(LDIR / 'links.json')['links']]
    (OUT / 'questions.json').write_text(json.dumps({'questions': questions}, ensure_ascii=False, indent=1), encoding='utf-8')
    (OUT / 'links.json').write_text(json.dumps({'links': links}, ensure_ascii=False, indent=1), encoding='utf-8')
    task = Template((HERE / 'match-prompt.md').read_text(encoding='utf-8')).substitute(filename=FILENAME)
    (OUT / 'task.md').write_text(task, encoding='utf-8')
    frozen = tree_hashes(OUT)
    started = time.time()
    info = codex.run(task + inline_inputs(OUT, frozen), blind=False, cwd=OUT, timeout=2400, label='v6-match', schema=RECEIPT, system=SYSTEM)
    (OUT.parent / (OUT.name + '.model-response.json')).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
    receipt = json.loads(info['text'])
    assert receipt['path'] == FILENAME and hashlib.sha256((OUT / FILENAME).read_bytes()).hexdigest() == receipt['sha256'], 'Output receipt mismatch'
    print(f"match {(time.time()-started)/60:.1f} min · usage {info.get('usage')}", flush=True)

links = {l['id']: l for l in read(LDIR / 'links.json')['links']}
qids = {q['id'] for q in read(QDIR / 'questions.json')['questions']}
items = [i for s in read(QDIR / 'exam-items.json')['sources'] for i in s['items']]
own = {i['item_id'] for i in items if i['own']} or {i['item_id'] for i in items}
matches = {m['link']: m for m in read(OUT / FILENAME)['matches']}
missing = sorted(set(links) - set(matches)); unknown = sorted(q for m in matches.values() for q in m['asked_by'] + m['given_by'] if q not in qids)
asked = [i for i in links if matches.get(i, {}).get('asked_by')]
gaps = [i for i in links if i in matches and not matches[i]['asked_by']]


def reasons(i):
    link, out = links[i], []
    if any(e in own for e in link['exam']): out.append('exam')
    if link['forecast'].strip(): out.append('forecast')
    if matches[i]['given_by']: out.append('given')
    return out


fill = {i: reasons(i) for i in gaps if reasons(i)}
unwritten = [i for i in gaps if i not in fill]
(OUT / 'gaps.json').write_text(json.dumps({'fill': [{'link': i, 'why': w, **{k: links[i][k] for k in ('link', 'under', 'page', 'exam', 'forecast')}, 'given_by': matches[i]['given_by']} for i, w in fill.items()],
                                           'unwritten': [{'id': i, **{k: links[i][k] for k in ('link', 'page')}} for i in unwritten]}, ensure_ascii=False, indent=1), encoding='utf-8')
print(f'연결 {len(links)} | 답으로 물음 {len(asked)} | 빈 연결 {len(gaps)} | 대조에서 빠진 연결 {len(missing)} | 없는 문항 id {len(unknown)}')
print(f"채울 후보 {len(fill)}: 족보 {sum('exam' in w for w in fill.values())} · 교수 발언 {sum('forecast' in w for w in fill.values())} · 발문이 그냥 줌 {sum('given' in w for w in fill.values())} | 안 쓴 연결 {len(unwritten)}")
never = sorted(qids - {q for m in matches.values() for q in m['asked_by']})
print('어느 연결에도 대응 안 된 문항', len(never), never)
