"""공개된 v6 판에서 선지가 없는 문항만 새로 쓰고(선지 → 의학 검토), 지금 올라가 있는 선지 파일에 더한다.

    python refill.py build 261201_03 [...]     # 모델 호출. 운영에는 아무것도 쓰지 않는다
    (운영에 넣는 것은 write.py)

문항·판·등급·학습 기록은 읽기만 한다. 있는 선지는 그대로 둔다. `fetch.py before`가 먼저다."""
import hashlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from runner import root_v6
from runner.root_front import read, tree_hashes, write
from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots import mcq

RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
DEV = RUNS / '_development' / os.environ.get('REFILL_NAME', '2026-12-03-v6-choices-refill')
GROUPED = DEV.name.endswith('-groups')   # 둘째 회차: 나눠 묻는 문항만


def build(rid: str) -> dict:
    base = DEV / rid
    meta, document = read(base / 'before' / 'meta.json'), read(base / 'before' / 'document.json')
    live = read(base / 'before' / 'root_mcq.json')
    out = RUNS / '_root-generation' / meta['revision'].removeprefix('auto-')
    packet = read(out / 'packet.json')
    assert packet['runId'] == rid and packet['subject'] == meta['subject'] and packet['revision'] == meta['revision']
    # v6 모양의 문항(단계 기록) + 지금 공개된 발문(제자리 수정이 발문을 바꿨다)
    now = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    questions = read(out / 'v6' / 'result.json')['manifest']['v6']['questions']
    assert {q['id'] for q in questions} == set(now), '문항 집합이 공개판과 다르다'
    reworded = [q['id'] for q in questions if q['question'] != now[q['id']]['question']]
    questions = [{**q, 'question': now[q['id']]['question']} for q in questions]
    run = root_v6.Run(packet, out)
    front = tree_hashes(out / 'front')
    run.prepare()
    run.work = base / 'work'
    run.work.mkdir(parents=True, exist_ok=True)
    chosen = run.choices(questions, only=set(meta['groupedMissing'] if GROUPED else meta['missing']))
    stage = dict(run.stages['choices'])
    wrote = {i: [o['text'] for o in c['choices'] if o['id'] in c['wrong']] for i, c in chosen.items()}
    run.review([q for q in questions if q['id'] in chosen], chosen)      # 실패하면 이 편은 멈춘다(검토 없는 선지는 올리지 않는다)
    review = run.stages['review']
    new = v6.mcq_asset(document, chosen)
    merged = json.loads(json.dumps(live))
    for qid, entry in new['questions'].items():
        assert mcq.attachable_v2(live, meta['revision'], now[qid]) is None, f'{qid}: 이미 선지가 있다'
        merged['questions'][qid] = entry
        (merged.get('skipped') or {}).pop(qid, None)
    mcq.validate_v2(merged, document)
    for qid in live.get('questions', {}):                                   # 있는 선지는 한 글자도 안 바뀐다
        if qid not in new['questions']:
            assert merged['questions'][qid] == live['questions'][qid]
    after = base / 'after'
    after.mkdir(exist_ok=True)
    body = json.dumps(merged, ensure_ascii=False).encode('utf-8')
    (after / 'root_mcq.json').write_bytes(body)
    able = [q for q in now.values() if mcq.eligible(q) and (GROUPED or not mcq.groups(q))]
    summary = {
        'runId': rid, 'title': document.get('title', ''), 'eligible': len(able), 'before': meta['attached'], 'targets': stage['targets'],
        'wrote': len(wrote), 'afterReview': len(chosen), 'added': len(new['questions']), 'assetSkipped': new['skipped'],
        'after': sum(mcq.attachable_v2(merged, meta['revision'], q) is not None for q in able),
        'skipped': stage['skipped'], 'dropped': stage['dropped'], 'removedByReview': review.get('removedChoices', []), 'lostByReview': review.get('lostChoices', []),
        'from': dict(Counter(w['source'] for e in new['questions'].values() for w in e['wrong'])), 'blockLectures': stage.get('blockLectures'),
        'rewordedSinceGeneration': len(reworded), 'frontUnchanged': tree_hashes(out / 'front') == front,
        'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body),
        'seconds': {'choices': round(stage.get('duration_ms', 0) / 1000), 'review': round(review.get('duration_ms', 0) / 1000)}}
    write(after / 'summary.json', summary)
    print(json.dumps({k: summary[k] for k in ('runId', 'eligible', 'before', 'targets', 'wrote', 'added', 'after', 'from', 'seconds')}, ensure_ascii=False), flush=True)
    return summary


def _safe(fn, rid):
    try:
        return fn(rid)
    except Exception as error:  # noqa: BLE001 — 한 편의 실패가 다른 편을 멈추지 않는다
        return error


if __name__ == '__main__':
    step, runs = sys.argv[1], sys.argv[2:]
    if step == 'build':
        with ThreadPoolExecutor(3) as pool:
            for rid, result in zip(runs, pool.map(lambda r: _safe(build, r), runs), strict=False):
                if isinstance(result, Exception):
                    print(rid, '실패', repr(result)[:400], flush=True)
