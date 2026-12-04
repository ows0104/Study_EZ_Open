"""edits.json(scan.py)을 공개판 사본에 적용하고 검사한다(운영 쓰기 없음). 결과는 <runId>/after/.

발문만 바꾼다. v6 문서는 발문을 목표 제목·방향 cue·포인트·개념 제목·생성 기록의 문항 사본에도 그대로 적어 두므로
그 자리도 같은 글로 맞춘다. 판·문항·과제 ID는 그대로라 학습 기록은 task_id로 이어진다.
글이 바뀐 문항은 선지·순서 asset의 문항 지문만 새로 맞춘다(선지 내용은 그대로).
"""
import copy
import json
import sys
from pathlib import Path

from studyez_contracts.bank.slide_focus import authored_hash
from studyez_contracts.learning_links.validate import question_hash as links_question_hash
from studyez_contracts.roots import document_hash, validate_document
from studyez_contracts.roots import mcq as mcq_contract
from studyez_contracts.roots import order as order_contract

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-02-ox-wording-inplace')


def load(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


def number(qid):
    return qid[1:]


def apply(rid, edits):
    before, after = WORK / rid / 'before', WORK / rid / 'after'
    doc, result = load(before / 'document.json'), load(before / 'generation-result.json')
    mcq, order = load(before / 'root_mcq.json'), load(before / 'root_order.json')
    assert load(before / 'root_evidence.json') is None, (rid, '근거 asset이 있다 — 이 도구는 다루지 않는다')
    assert result['document'] == doc
    new = copy.deepcopy(doc)
    originals = {q['question_id']: q for q in doc['bank_snapshot']['questions']}
    questions = {q['question_id']: q for q in new['bank_snapshot']['questions']}
    mirrored = 0
    for e in edits:
        qid, old, text = e['qid'], e['before'], e['after']
        q = questions[qid]
        assert q['question'] == old, (rid, qid, '운영 발문이 스캔 때와 다르다')
        assert text.count('{') == old.count('{') and text != old
        q['question'] = text
        n = number(qid)
        # v6가 발문을 그대로 옮겨 적은 자리(문항 번호로 묶인 것만, 글이 발문과 같을 때만)
        spots = []
        review = new['review']
        spots += [(c, 'label') for c in review['concepts'] if c.get('concept_id') == 'C' + n]
        spots += [(c, 'title') for c in new['bank_snapshot']['concepts'] if c.get('concept_id') == 'C' + n]
        spots += [(p, 'text') for p in review['points'] if p.get('point_id') == 'P' + n]
        for t in review['targets']:
            if t.get('target_id') == 'T' + n:
                spots.append((t, 'title'))
                spots += [(d, 'cue') for d in t['directions'] if d.get('direction_id') == 'D' + n]
        for holder, key in spots:
            if holder.get(key) == old:
                holder[key] = text
                mirrored += 1
    changed = {e['qid'] for e in edits}
    for qid, q in questions.items():
        o = originals[qid]
        assert set(q) == set(o) and all(q[k] == o[k] for k in o if k != 'question'), (qid, '발문 말고 다른 칸이 바뀜')
        assert (q['question'] != o['question']) == (qid in changed)

    bank = new['bank_snapshot']
    assert new['review']['bank_sha256'] == document_hash(doc['bank_snapshot'])
    new['review']['bank_sha256'] = document_hash(bank)
    # 문항 지문은 그 문항의 개념 제목·선행 문항 글도 품는다 — 글이 안 바뀐 문항도 지문이 달라질 수 있어 전부 다시 맞춘다.
    for mapping in new['review']['mappings']:
        assert mapping['question_sha256'] == links_question_hash(originals[mapping['question_id']], doc['bank_snapshot'])
        mapping['question_sha256'] = links_question_hash(questions[mapping['question_id']], bank)
    validate_document(new)
    assert new['tasks'] == doc['tasks'] and new['revision'] == doc['revision'] and new['prerequisites'] == doc['prerequisites']

    kept = {}
    for name, asset, attach, errors in (('root_mcq', mcq, mcq_contract.attachable_v2, mcq_contract.entry_errors_v2),
                                        ('root_order', order, order_contract.attachable, order_contract.row_errors)):
        if asset is None:
            continue
        rows = asset['questions']
        was = {qid for qid, o in originals.items() if attach(asset, doc['revision'], o) is not None}
        for qid in changed & set(rows):
            assert rows[qid]['question_hash'] == authored_hash(originals[qid]) or qid not in was, (name, qid)
            if qid in was:
                rows[qid]['question_hash'] = authored_hash(questions[qid])
        now = {qid for qid, q in questions.items() if attach(asset, doc['revision'], q) is not None}
        assert was == now, (rid, name, sorted(was ^ now)[:10])
        kept[name] = {'attached': len(now), 'rehashed': len(changed & was)}

    manifest = copy.deepcopy(result['manifest'])
    copies = {q.get('id'): q for q in (manifest.get('v6') or {}).get('questions') or []}
    for e in edits:
        c = copies.get(e['qid'])
        if c is not None and c.get('question') == e['before']:
            c['question'] = e['after']
            mirrored += 1
    if manifest.get('bankHash') == document_hash(doc['bank_snapshot']):
        manifest['bankHash'] = document_hash(bank)
    result = {**result, 'document': new, 'manifest': manifest}

    after.mkdir(parents=True, exist_ok=True)
    (after / 'document.json').write_text(json.dumps(new, ensure_ascii=False), encoding='utf-8')
    (after / 'generation-result.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    for name, asset in (('root_mcq', mcq), ('root_order', order)):
        if asset is not None:
            (after / f'{name}.json').write_text(json.dumps(asset, ensure_ascii=False), encoding='utf-8')
    summary = {'runId': rid, 'title': doc['title'], 'questions': len(questions), 'changedQuestions': len(changed),
               'mirroredSpots': mirrored, **kept, 'digestBefore': document_hash(doc), 'digestAfter': document_hash(new)}
    (after / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


if __name__ == '__main__':
    all_edits = load(WORK / 'edits.json')
    for rid in sys.argv[1:] or [r for r, rows in all_edits.items() if rows]:
        print(json.dumps(apply(rid, all_edits[rid]), ensure_ascii=False), flush=True)
