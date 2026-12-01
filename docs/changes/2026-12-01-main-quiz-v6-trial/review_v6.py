"""v6 의학 검토: 표시만 한다. 문항을 고치거나 빼지 않는다. 게시·서버 호출 없음.

    python review_v6.py <문항 폴더>

결과는 <문항 폴더>/review/reviews.json. 실패해도 문항은 그대로다(「미검토」로 남는다).
"""
import hashlib, json, shutil, sys, time
from collections import Counter
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
from studyez_llm import codex

QDIR = Path(sys.argv[1]); OUT = QDIR / 'review'; FILENAME = 'reviews.json'
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))
questions = read(QDIR / 'questions.json')['questions']
if not (OUT / FILENAME).exists():
    OUT.mkdir(exist_ok=True)
    if not (OUT / 'material').exists(): shutil.copytree(QDIR / 'material', OUT / 'material')
    for name in ('exam-items.json', 'input.json'): shutil.copyfile(QDIR / name, OUT / name)
    keep = ('id', 'format', 'question', 'answers', 'options', 'explanation', 'learning_page', 'exam', 'image')
    (OUT / 'questions.json').write_text(json.dumps({'questions': [{k: q[k] for k in keep} for q in questions]}, ensure_ascii=False, indent=1), encoding='utf-8')
    task = Template((HERE / 'review-prompt.md').read_text(encoding='utf-8')).substitute(title=read(OUT / 'input.json')['title'], filename=FILENAME)
    (OUT / 'task.md').write_text(task, encoding='utf-8')
    frozen = tree_hashes(OUT)
    started = time.time()
    info = codex.run(task + inline_inputs(OUT, frozen), blind=False, cwd=OUT, timeout=2400, label='v6-review', schema=RECEIPT, system=SYSTEM)
    (QDIR / 'review.model-response.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
    assert hashlib.sha256((OUT / FILENAME).read_bytes()).hexdigest() == json.loads(info['text'])['sha256'], 'Output receipt mismatch'
    print(f"review {(time.time()-started)/60:.1f} min · usage {info.get('usage')}", flush=True)
reviews = read(OUT / FILENAME)['reviews']
by = {q['id']: q for q in questions}
unknown = [r['id'] for r in reviews if r['id'] not in by]
print(f"문항 {len(questions)} | 의견 {len(reviews)} {dict(Counter(r['kind'] for r in reviews))} | 없는 문항 id {unknown}")
for r in reviews:
    q = by.get(r['id'])
    if q: print(f"  {r['id']} [{r['kind']}] {q['question'][:70]} → {' / '.join(q['answers'])[:50]}\n      의견: {r['note'][:230]} ({r.get('where', '')})")
