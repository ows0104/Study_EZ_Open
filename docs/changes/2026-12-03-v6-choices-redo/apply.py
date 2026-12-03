"""운영에 넣을 사본을 만든다(운영 쓰기 없음): source/<편>/before/ + built/<편>/after/root_mcq.json → source/<편>/after/.

    python apply.py [편 ...]
    REDO_BEFORE=before2 REDO_AFTER=after2 REDO_NAME=built2 python apply.py 261130_08      # 둘째 회차

- 모든 편: 새 선지 파일(after/root_mcq.json). 문서와 맞는지(`mcq.validate_v2`), 칸마다 서버가 붙일 수 있는지 본다.
- 정답 글을 고치는 편(manual.json에 answer·explanation이 있는 문항): 문서도 같이 고친다. v6 문서는 정답을 연결의 condition,
  방향의 answer_scope·component, 개념의 core_facts, 생성 기록의 문항 사본에도 그대로 적어 두므로 그 자리도 같은 글로 맞춘다.
  판·문항·과제 ID는 그대로라 학습 기록은 task_id로 이어진다. 순서 asset은 그 문항이 들어 있으면 지문만 다시 맞춘다.
  생성 기록의 선지 단계 기록(manifest.v6.choices)은 그때 쓴 것이라 그대로 둔다.
"""
import copy
import json
import os
import sys
from pathlib import Path

import manual

from studyez_contracts.bank.slide_focus import authored_hash
from studyez_contracts.learning_links.validate import question_hash as links_question_hash
from studyez_contracts.roots import document_hash, validate_document
from studyez_contracts.roots import mcq as mcq_contract
from studyez_contracts.roots import order as order_contract

SOURCE = manual.SOURCE
BEFORE, AFTER = os.environ.get('REDO_BEFORE', 'before'), os.environ.get('REDO_AFTER', 'after')
BUILT = SOURCE.parent / os.environ.get('REDO_NAME', 'built')
RUNS = sorted(p.name for p in SOURCE.iterdir() if (p / BEFORE / 'meta.json').is_file())


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else None


def dump(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def holds(value, needle) -> bool:
    if isinstance(value, dict):
        return any(holds(v, needle) for v in value.values())
    if isinstance(value, list):
        return any(holds(v, needle) for v in value)
    return value == needle


def edit_document(rid: str, doc: dict, result: dict, order):
    """고친 문서·생성 기록·순서 asset과 고친 자리 수."""
    rows = {q: r for q, r in manual.MANUAL.get(rid, {}).items() if 'answer' in r or 'explanation' in r}
    new = manual.edited(rid, doc)          # 문항의 answer·answer_units·explanation (redo.py가 선지를 만들 때 본 것과 같은 글)
    originals = {q['question_id']: q for q in doc['bank_snapshot']['questions']}
    questions = {q['question_id']: q for q in new['bank_snapshot']['questions']}
    manifest = copy.deepcopy(result['manifest'])
    copies = {q['id']: q for q in manifest['v6']['questions']}
    mirrored = 0
    for qid in rows:
        old, q, n = originals[qid], questions[qid], qid[1:]
        assert set(q) == set(old) and all(q[k] == old[k] for k in old if k not in ('answer', 'answer_units', 'explanation')), (rid, qid)
        was, now = old['answer'], q['answer']
        if was != now:
            review = new['review']
            spots = [(r, 'condition') for r in review['relations'] if r.get('relation_id') == 'R' + n]
            for t in review['targets']:
                if t.get('target_id') != 'T' + n:
                    continue
                for d in t['directions']:
                    spots.append((d, 'answer_scope'))
                    spots += [(c, 'text') for c in d['components']]
            for holder, key in spots:
                if holder.get(key) == was:
                    holder[key] = now
                    mirrored += 1
            for c in new['bank_snapshot']['concepts']:
                if c.get('concept_id') == 'C' + n:
                    mirrored += c['core_facts'].count(was)
                    c['core_facts'] = [now if f == was else f for f in c['core_facts']]
            assert not holds(new, was), (rid, qid, '옛 정답 글이 문서에 남았다')
            assert copies[qid]['answers'] == [was], (rid, qid, '생성 기록의 문항 사본이 다르다')
            copies[qid]['answers'] = [now]
            mirrored += 1
        if old['explanation'] != q['explanation']:
            assert copies[qid]['explanation'] == old['explanation'], (rid, qid)
            copies[qid]['explanation'] = q['explanation']
            mirrored += 1
    changed = set(rows)
    for qid, q in questions.items():
        assert (q != originals[qid]) == (qid in changed), (rid, qid, '다른 문항이 바뀌었다')

    bank = new['bank_snapshot']
    assert new['review']['bank_sha256'] == document_hash(doc['bank_snapshot'])
    new['review']['bank_sha256'] = document_hash(bank)
    # 문항 지문은 선행 문항의 글도 품는다 — 글이 안 바뀐 문항도 지문이 달라질 수 있어 전부 다시 맞춘다.
    for mapping in new['review']['mappings']:
        assert mapping['question_sha256'] == links_question_hash(originals[mapping['question_id']], doc['bank_snapshot'])
        mapping['question_sha256'] = links_question_hash(questions[mapping['question_id']], bank)
    validate_document(new)
    assert new['tasks'] == doc['tasks'] and new['revision'] == doc['revision'] and new['prerequisites'] == doc['prerequisites']
    if manifest.get('bankHash') == document_hash(doc['bank_snapshot']):
        manifest['bankHash'] = document_hash(bank)

    if order is not None:
        order = copy.deepcopy(order)
        attach = order_contract.attachable
        was_on = {qid for qid, o in originals.items() if attach(order, doc['revision'], o) is not None}
        for qid in changed & set(order['questions']) & was_on:
            order['questions'][qid]['question_hash'] = authored_hash(questions[qid])
        assert was_on == {qid for qid, q in questions.items() if attach(order, doc['revision'], q) is not None}, (rid, '순서 asset')
    return new, {**result, 'document': new, 'manifest': manifest}, order, mirrored


def apply(rid: str) -> dict:
    before, after = SOURCE / rid / BEFORE, SOURCE / rid / AFTER
    meta, doc, result = load(before / 'meta.json'), load(before / 'document.json'), load(before / 'generation-result.json')
    old, order = load(before / 'root_mcq.json'), load(before / 'root_order.json')
    assert meta['assets']['root_evidence'] is None, (rid, '근거 asset이 있다 — 이 도구는 다루지 않는다')
    assert result['document'] == doc and document_hash(doc) == meta['digest']
    built = BUILT / rid / 'after' / 'root_mcq.json'
    body = built.read_bytes()
    new_mcq = json.loads(body)
    now_q = {q['question_id']: q for q in manual.edited(rid, doc)['bank_snapshot']['questions']}
    edits = sorted(q['question_id'] for q in doc['bank_snapshot']['questions'] if q != now_q[q['question_id']])   # 이미 고친 회차에서는 비어 있다
    after.mkdir(parents=True, exist_ok=True)
    summary = {'runId': rid, 'title': doc['title'], 'questions': len(doc['bank_snapshot']['questions']), 'documentEdits': edits}
    new_doc = doc
    if edits:
        new_doc, new_result, new_order, mirrored = edit_document(rid, doc, result, order)
        dump(after / 'document.json', new_doc)
        dump(after / 'generation-result.json', new_result)
        if new_order is not None and new_order != order:
            dump(after / 'root_order.json', new_order)
        summary.update(mirroredSpots=mirrored, digestBefore=meta['digest'], digestAfter=document_hash(new_doc),
                       orderChanged=new_order is not None and new_order != order)
    assert new_mcq['revision'] == meta['revision'] == new_doc['revision']
    mcq_contract.validate_v2(new_mcq, new_doc)
    questions = {q['question_id']: q for q in new_doc['bank_snapshot']['questions']}
    originals = {q['question_id']: q for q in doc['bank_snapshot']['questions']}
    was = {qid for qid, q in originals.items() if mcq_contract.attachable_v2(old, meta['revision'], q) is not None}
    now = {qid for qid, q in questions.items() if mcq_contract.attachable_v2(new_mcq, meta['revision'], q) is not None}
    assert now == set(new_mcq['questions']), (rid, '붙지 않는 칸이 있다', sorted(set(new_mcq['questions']) - now)[:10])
    (after / 'root_mcq.json').write_bytes(body)
    count = lambda asset, keys: sum(len(asset['questions'][k]['wrong']) for k in keys)   # noqa: E731
    summary.update(eligible=sum(mcq_contract.eligible(q) for q in questions.values()),
                   attachedBefore=len(was), attachedAfter=len(now), gained=sorted(now - was), lost=sorted(was - now),
                   wrongBefore=count(old, was), wrongAfter=count(new_mcq, now), bytes=len(body))
    dump(after / 'summary.json', summary)
    return summary


if __name__ == '__main__':
    for run_id in sys.argv[1:] or RUNS:
        s = apply(run_id)
        print(json.dumps({k: (len(v) if k in ('gained', 'lost') else v) for k, v in s.items() if k != 'title'}, ensure_ascii=False), flush=True)
