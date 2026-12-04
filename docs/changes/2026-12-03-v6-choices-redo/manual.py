"""손으로 쓴 선지(manual.json)를 공개판 문서에 대 본다. 읽기만 한다.

    python manual.py            # 문항마다 정답·오답, 자산 검사 결과

`entries(rid, document)`: {문항 id: 선지 자산 칸}, 그리고 글을 고친 문서. redo.py가 모델이 쓴 칸 위에 덮는다."""
import json
import os
import sys
from pathlib import Path

from studyez_contracts.bank.slide_focus import authored_hash
from studyez_contracts.roots import mcq

HERE = Path(__file__).resolve().parent
MANUAL = {k: v for k, v in json.loads((HERE / 'manual.json').read_text(encoding='utf-8')).items() if not k.startswith('_')}
SOURCE = Path(os.environ.get('REDO_SOURCE') or r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-03-v6-choices-redo\source')
STAGE = os.environ.get('REDO_STAGE', 'before')     # fetch.py가 쓰기 전에 운영에서 받은 사본


def edited(rid: str, document: dict) -> dict:
    """정답·해설을 고친 문서(사본). 고칠 것이 없으면 그대로."""
    rows = MANUAL.get(rid, {})
    if not any('answer' in r or 'explanation' in r for r in rows.values()):
        return document
    document = json.loads(json.dumps(document))
    for q in document['bank_snapshot']['questions']:
        row = rows.get(q['question_id'], {})
        if 'answer' in row:
            assert q['format'] == 'basic' and q['answer_units'] == [q['answer']], q['question_id']
            q['answer'], q['answer_units'] = row['answer'], [row['answer']]
        if 'explanation' in row:
            q['explanation'] = row['explanation']
    return document


def entries(rid: str, document: dict) -> dict:
    """문서(고친 뒤)에 맞는 선지 칸. 자산 검사를 통과하지 못하면 멈춘다."""
    questions = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    out = {}
    for qid, row in MANUAL.get(rid, {}).items():
        q = questions[qid]
        assert mcq.listed_head(q['question'], q['format'], mcq.correct_texts(q)), f'{rid} {qid}: 발문이 후보를 든 문항이 아니다'
        entry = {'question_hash': authored_hash(q),
                 'wrong': [{'id': mcq.choice_id(qid, w['text']), 'text': w['text'], 'source': 'lecture', 'why_wrong': w['why_wrong']} for w in row['wrong']]}
        errors = mcq.entry_errors_v2(q, entry)
        assert not errors, f'{rid} {qid}: {errors}'
        out[qid] = entry
    return out


if __name__ == '__main__':
    total = 0
    for rid in sorted(MANUAL):
        document = json.loads((SOURCE / rid / STAGE / 'document.json').read_text(encoding='utf-8'))
        now = {q['question_id']: q for q in document['bank_snapshot']['questions']}
        after = edited(rid, document)
        made = entries(rid, after)
        for q in after['bank_snapshot']['questions']:
            if q['question_id'] in made:
                total += 1
                old = now[q['question_id']]
                changed = f"  ← 정답 「{old['answer']}」" if old['answer'] != q['answer'] else ''
                print(f"{rid} {q['question_id']} | {q['question']}\n    정답: {q['answer']}{changed}\n    오답: " + ' · '.join(w['text'] for w in made[q['question_id']]['wrong']))
    print('문항', total, file=sys.stderr)
