"""공개된 v6 판의 선지를 전부 다시 쓴다(선지 → 의학 검토). 운영에는 아무것도 쓰지 않는다.

    python redo.py check 261202_03              # 모델 없이: 재료·문항이 맞는지만
    python redo.py build 261202_03 [...]        # 24문항씩 나눠서(REDO_BATCH, 0이면 한 번에 전부)

읽는 것: 운영에서 받아 둔 공개판 문서·선지(`source/<편>/before/`, fetch.py), 이 PC의 실행 폴더(`runs/_root-generation/<gid>`).
쓰는 것: `runs/_development/2026-12-03-v6-choices-redo/built/<편>/`(REDO_NAME). 문항·판·등급·학습 기록은 읽기만 한다.
시험 재생 때의 원본은 `REDO_SOURCE=…-refill-groups REDO_STAGE=live`였다.

둘째 회차(표기 검사 오탐으로 오답을 잃은 문항만): `REDO_STAGE=before2 REDO_NAME=built2 REDO_ONLY=<{편: [문항]} json>`.
고른 문항만 다시 묻고, 그 회차 원본의 선지 파일에 새로 얻은 칸만 덮는다. 새 칸을 못 얻은 문항은 있던 칸 그대로다."""
import hashlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import manual

from runner import root_v6
from runner.root_front import read, tree_hashes, write
from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots import mcq

RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
SOURCE, STAGE = manual.SOURCE, manual.STAGE
DEV = RUNS / '_development' / '2026-12-03-v6-choices-redo' / os.environ.get('REDO_NAME', 'built')
ONLY = json.loads(Path(os.environ['REDO_ONLY']).read_text(encoding='utf-8')) if os.environ.get('REDO_ONLY') else None
BATCH = int(os.environ.get('REDO_BATCH', '24'))    # 한 번에 부르는 문항 수. 0: 한 번에 전부(시험 재생에서 24문항씩이 더 나았다)


def block_of(rid: str, subject: str) -> dict:
    """같은 과목 다른 강의의 짧은 정답. 운영에서 읽은 공개판 문서로 만든다(로컬 결과는 제자리 수정 전 글일 수 있다)."""
    lectures = []
    for folder in sorted(SOURCE.iterdir()):
        if folder.name == rid or not (folder / STAGE / 'document.json').is_file():
            continue
        if read(folder / STAGE / 'meta.json')['subject'] != subject:
            continue
        document = read(folder / STAGE / 'document.json')
        lectures.append({'title': document.get('title', ''), 'facts': mcq.lecture_facts(document, limit=root_v6.BLOCK_FACTS)})
    return {'subject': subject, 'lectures': lectures}


def _same(q: dict, live: dict) -> bool:
    """단계 기록의 정답과 공개 문서의 정답이 같은 글인가. 순서·빈칸 문항은 이어 붙인 글로 견준다."""
    mine, theirs = root_v6.Run._correct(q), mcq.correct_texts(live)
    if q['format'] in ('sequence', 'cloze'):
        return mcq.normalized(''.join(mine)) == mcq.normalized(''.join(theirs))
    return sorted(map(mcq.normalized, mine)) == sorted(map(mcq.normalized, theirs))


def load(rid: str):
    live = SOURCE / rid / STAGE
    meta, document, old = read(live / 'meta.json'), read(live / 'document.json'), read(live / 'root_mcq.json')
    out = RUNS / '_root-generation' / meta['revision'].removeprefix('auto-')
    packet = read(out / 'packet.json')
    assert packet['runId'] == rid and packet['subject'] == meta['subject'] and packet['revision'] == meta['revision']
    now = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    questions = read(out / 'v6' / 'result.json')['manifest']['v6']['questions']
    assert {q['id'] for q in questions} == set(now), '문항 집합이 공개판과 다르다'
    reworded = [q['id'] for q in questions if q['question'] != now[q['id']]['question']]
    questions = [{**q, 'question': now[q['id']]['question']} for q in questions]
    # 정답 선지는 공개 문서의 정답이다. 단계 기록의 정답과 다르면 그 문항은 다시 쓰지 않는다(표기 검사가 엉뚱한 정답과 견준다).
    differ = [q['id'] for q in questions if q['format'] in root_v6.CHOICE_FORMATS and not v6.choice_groups(q) and mcq.eligible(now[q['id']])
              and _same(q, now[q['id']]) is False]
    return meta, document, old, out, packet, now, questions, reworded, differ


def check(rid: str) -> dict:
    meta, document, old, out, packet, now, questions, reworded, differ = load(rid)
    block = block_of(rid, meta['subject'])
    targets = [q['id'] for q in questions if q['format'] in root_v6.CHOICE_FORMATS and q['id'] not in differ]
    info = {'runId': rid, 'title': document.get('title', ''), 'questions': len(questions), 'targets': len(targets), 'oldAttached': len(old['questions']),
            'reworded': len(reworded), 'answerDiffers': differ, 'blockLectures': len(block['lectures']),
            'blockFacts': sum(len(x['facts']) for x in block['lectures']), 'blockBytes': len(json.dumps(block, ensure_ascii=False).encode('utf-8'))}
    print(json.dumps(info, ensure_ascii=False), flush=True)
    return info


def build(rid: str) -> dict:
    meta, document, old, out, packet, now, questions, reworded, differ = load(rid)
    block = block_of(rid, meta['subject'])
    base = DEV / rid
    by_hand = set(manual.MANUAL.get(rid, {}))          # 발문이 후보를 든 문항은 손으로 쓴 선지를 쓴다. 모델에게 묻지 않는다
    targets = [q['id'] for q in questions if q['format'] in root_v6.CHOICE_FORMATS and q['id'] not in differ and q['id'] not in by_hand]
    if ONLY is not None:
        targets = [t for t in targets if t in ONLY.get(rid, [])]
    parts = [targets[i:i + BATCH] for i in range(0, len(targets), BATCH)] if BATCH else [targets]
    front = tree_hashes(out / 'front')
    runs = []
    for n, _ in enumerate(parts):          # 준비는 차례로(같은 front 폴더를 본다), 모델 호출만 나란히
        run = root_v6.Run(packet, out)
        run.prepare()
        run.work = base / 'work' / (f'b{n + 1:02d}' if BATCH else 'all')
        run.work.mkdir(parents=True, exist_ok=True)
        runs.append(run)

    def one(pair):
        run, part = pair
        chosen = run.choices(questions, only=set(part), block=block)
        stage = dict(run.stages['choices'])
        wrote = sum(len(c['wrong']) for c in chosen.values())
        run.review([q for q in questions if q['id'] in chosen], chosen)      # 실패하면 이 편은 멈춘다(검토 없는 선지는 싣지 않는다)
        return chosen, stage, dict(run.stages['review']), wrote

    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(one, zip(runs, parts, strict=True)))
    chosen = {i: c for part, *_ in done for i, c in part.items()}
    document = manual.edited(rid, document)            # 정답에 붙은 수치를 해설로 옮긴 문항(운영 문서도 같이 고쳐야 한다)
    new = v6.mcq_asset(document, chosen)
    if ONLY is not None:
        # 새 칸을 못 얻은 문항은 있던 칸 그대로 둔다. 다만 있던 칸의 오답이 지금 검사로 티가 나면 그 칸은 뺀다(전체를 다시 만들 때와 같게).
        by_id = {q['id']: q for q in questions}
        stale = sorted(i for i in targets if i not in new['questions'] and i in old['questions'] and not v6.choice_groups(by_id[i])
                       and any(root_v6._cue(root_v6.Run._correct(by_id[i]), w['text']) for w in old['questions'][i]['wrong']))
        new = {**old, 'questions': {k: v for k, v in {**old['questions'], **new['questions']}.items() if k not in stale}}
    else:
        new['questions'].update(manual.entries(rid, document))
    mcq.validate_v2(new, document)
    after = base / 'after'
    after.mkdir(parents=True, exist_ok=True)
    body = json.dumps(new, ensure_ascii=False).encode('utf-8')
    (after / 'root_mcq.json').write_bytes(body)
    count = lambda asset: dict(Counter(w['source'] for e in asset['questions'].values() for w in e['wrong']))   # noqa: E731
    summary = {
        'runId': rid, 'title': document.get('title', ''), 'batch': BATCH, 'byHand': sorted(by_hand),
        'documentEdits': sorted(q for q, r in manual.MANUAL.get(rid, {}).items() if 'answer' in r or 'explanation' in r), 'calls': len(parts), 'targets': len(targets), 'staleDropped': stale if ONLY is not None else [], 'answerDiffers': differ,
        'old': {'attached': len(old['questions']), 'wrong': sum(len(e['wrong']) for e in old['questions'].values()), 'from': count(old)},
        'new': {'attached': len(new['questions']), 'wrong': sum(len(e['wrong']) for e in new['questions'].values()), 'from': count(new)},
        'wroteBeforeReview': sum(d[3] for d in done), 'assetSkipped': new['skipped'],
        'skipped': {k: v for d in done for k, v in d[1]['skipped'].items()}, 'dropped': [x for d in done for x in d[1]['dropped']],
        'removedByReview': [x for d in done for x in d[2].get('removedChoices', [])], 'lostByReview': [x for d in done for x in d[2].get('lostChoices', [])],
        'blockLectures': len(block['lectures']), 'rewordedSinceGeneration': len(reworded), 'frontUnchanged': tree_hashes(out / 'front') == front,
        'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body),
        'seconds': {'choices': [round(d[1].get('duration_ms', 0) / 1000) for d in done], 'review': [round(d[2].get('duration_ms', 0) / 1000) for d in done]},
        'usage': {'choices': [d[1].get('usage', {}) for d in done], 'review': [d[2].get('usage', {}) for d in done]}}
    write(after / 'summary.json', summary)
    print(json.dumps({k: summary[k] for k in ('runId', 'calls', 'targets', 'old', 'new', 'seconds')}, ensure_ascii=False), flush=True)
    return summary


if __name__ == '__main__':
    step, rids = sys.argv[1], sys.argv[2:]
    for rid in rids:
        (check if step == 'check' else build)(rid)
