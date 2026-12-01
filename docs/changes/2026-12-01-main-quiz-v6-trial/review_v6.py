"""v6 의학 검토: 표시만 한다. 문항을 고치거나 빼지 않는다. 게시·서버 호출 없음.
객관식 선지(choices.json, choices_v6.py가 만든 것)가 있으면 같이 보여 주고, 검토가 지목한 오답만 선지에서 뺀다.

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
    before = QDIR / 'choices.before-review.json'   # 다시 검토할 때도 검토 전 선지를 보여 준다
    chosen = read(before if before.exists() else QDIR / 'choices.json')['choices'] if (QDIR / 'choices.json').exists() else {}
    (OUT / 'choices.json').write_text(json.dumps({'choices': {i: {'choices': c['choices'], 'correct_ids': c['correct_ids']} for i, c in chosen.items()}}, ensure_ascii=False, indent=1), encoding='utf-8')   # 오답을 쓴 쪽의 이유는 주지 않는다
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

# 검토가 지목한 오답을 선지에서 뺀다. 오답이 2개가 안 남으면 그 문항은 선지 없이 주관식으로 남는다. 문항은 그대로다.
if (QDIR / 'choices.json').exists():
    import unicodedata
    norm = lambda t: ''.join(c for c in unicodedata.normalize('NFKC', t or '').casefold() if c.isalnum())   # noqa: E731
    if not (QDIR / 'choices.before-review.json').exists(): shutil.copyfile(QDIR / 'choices.json', QDIR / 'choices.before-review.json')
    data = read(QDIR / 'choices.before-review.json'); chosen = data['choices']
    removed, lost, unmatched = [], [], []
    for c in read(OUT / FILENAME).get('choices', []):
        row = chosen.get(c['id'])
        hit = next((o for o in row['choices'] if norm(o['text']) == norm(c['text']) and o['id'] not in row['correct_ids']), None) if row else None
        if hit is None: unmatched.append((c['id'], c['text'])); continue
        row['choices'].remove(hit); row['wrong'].pop(hit['id'], None); removed.append((c['id'], hit['text'], c['reason']))
    for i in [i for i, row in chosen.items() if len(row['wrong']) < 2]:
        data['skipped'][i] = '의학 검토 뒤 쓸 수 있는 오답이 2개가 안 된다'; lost.append(i); del chosen[i]
    (QDIR / 'choices.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"선지: 뺀 오답 {len(removed)} | 그래서 선지가 없어진 문항 {lost} | 선지 붙은 문항 {len(chosen)} | 짝을 못 찾은 지목 {unmatched}")
    for i, text, reason in removed: print(f"  {i} ✗ {text[:50]} — {reason[:150]}")
