"""Main-Quiz 순서 맞추기(`root-order/1`, docs/changes/2026-11-18-ordering-screen).

순서가 곧 내용인 나열 문항(예: 「폭스바이러스의 복제주기 단계는?」)은 선지 대신 단계를 순서대로 놓아 푼다.
출제는 sequence 형식을 쓰지 않아 이런 문항도 `list`로 저장되고, 문항에는 순서형 표시가 없다.
그래서 판(revision)마다 판별 asset 하나(`root_order`, `<revision>.json`)에 모델 판정을 둔다.
문항·판·학습 기록·선지 asset은 읽기만 한다. DB·서버·모델 실행에 의존하지 않는다.

asset 모양:
    {"schema": "root-order/1", "revision": "...", "questions": {qid: {"question_hash", "order", "basis"}},
     "not_ordered": {qid: "이유"}}
`order`는 정답 단위(`answer_units`) 번호의 순열이다 — 올바른 순서로 늘어놓은 단위 번호.

순서대로 고르기(2026-12-10, docs/changes/2026-12-10-ordered-pick): 문항 칸에 `slots`(자리 이름, 정답 단위마다 하나)가 있으면
발문이 여러 대상을 각각 묻는 문항이다(「시판 전 임상시험과 시판후 연구의 목적은 각각?」). 순서가 내용인 것은 아니지만 답은 순서쌍이다.
자리는 정답 단위 순서 그대로이고(`order`는 0..n-1), 서버가 선지 asset의 오답을 섞어 자리마다 하나씩 고르게 한다. 그래서 2개부터 받는다.
"""
from __future__ import annotations

import hashlib

from studyez_contracts.bank.slide_focus import authored_hash
from studyez_contracts.roots import mcq
from studyez_contracts.roots.choices import normalized

SCHEMA = 'root-order/1'
# 2개는 순서를 맞춰도 반반이라 뺀다(spec R1). 많아도 선지 상한과 같게 둔다.
MIN_UNITS = 3
MAX_UNITS = mcq.MAX_LIST_UNITS
# 순서대로 고르기는 오답이 섞여 2개도 반반이 아니다.
MIN_SLOTS = 2
SLOT_MAX = 24


def units(question: dict) -> list[str]:
    return [u.strip() for u in question.get('answer_units') or [] if isinstance(u, str) and u.strip()]


def eligible(question: dict, *, slots: bool = False) -> bool:
    """판정 대상: 자체 선지가 없는 list, 단위 3~12개(순서대로 고르기는 2개부터), 단위 글이 서로 다르고, 「항목: 값」 묶음 문항이 아니다."""
    if question.get('format') != 'list' or question.get('options'):
        return False
    found = units(question)
    if not (MIN_SLOTS if slots else MIN_UNITS) <= len(found) <= MAX_UNITS:
        return False
    keys = [normalized(u) for u in found]
    return all(keys) and len(set(keys)) == len(keys) and not mcq.groups(question)


def item_id(question_id: str, text: str) -> str:
    """단계 ID. 글에서 만들어 앞면만으로는 순서를 알 수 없다. 같은 글이면 늘 같다."""
    return 'o' + hashlib.sha256(f'order\n{question_id}\n{normalized(text)}'.encode()).hexdigest()[:8]


def slot_errors(question: dict, slots) -> list[str]:
    """자리 이름 목록의 결함. 정답 단위마다 하나, 짧고 서로 다른 글이어야 한다."""
    if not eligible(question, slots=True):
        return ['순서대로 고르기 대상이 아닌 문항']
    n = len(units(question))
    if not isinstance(slots, list) or len(slots) != n or any(not isinstance(s, str) for s in slots):
        return [f'slots는 자리 이름 {n}개']
    keys = [normalized(s) for s in slots]
    if not all(keys) or len(set(keys)) != n or any(len(s.strip()) > SLOT_MAX for s in slots):
        return [f'자리 이름은 비지 않고 서로 다르며 {SLOT_MAX}자 이하']
    return []


def slot_names(row) -> list[str] | None:
    """순서대로 고르기 칸이면 자리 이름, 순서 맞추기 칸이면 None."""
    slots = row.get('slots') if isinstance(row, dict) else None
    return [s.strip() for s in slots] if isinstance(slots, list) and slots and all(isinstance(s, str) for s in slots) else None


def row_errors(question: dict, row) -> list[str]:
    """한 문항 칸을 문항과 대조한다(만들 때·서버가 붙이기 전)."""
    if not isinstance(row, dict):
        return ['순서 칸 형식 오류']
    picking = 'slots' in row
    if picking:
        errors = slot_errors(question, row['slots'])
        if errors:
            return errors
        if row.get('order') != list(range(len(units(question)))):
            return ['순서대로 고르기의 order는 단위 순서 그대로']
    elif not eligible(question):
        return ['순서 맞추기 대상이 아닌 문항']
    if row.get('question_hash') != authored_hash(question):
        return ['문항 지문 불일치']
    order = row.get('order')
    n = len(units(question))
    if not isinstance(order, list) or any(not isinstance(i, int) or isinstance(i, bool) for i in order) \
            or sorted(order) != list(range(n)):
        return [f'order가 단위 {n}개의 순열이 아님']
    if not str(row.get('basis') or '').strip():
        return ['근거 없음']
    return []


def entry(question: dict, order: list[int], basis: str, slots: list[str] | None = None) -> dict:
    row = {'question_hash': authored_hash(question), 'order': list(order), 'basis': str(basis).strip()}
    if slots is not None:
        row['slots'] = [s.strip() if isinstance(s, str) else s for s in slots]
    errors = row_errors(question, row)
    if errors:
        raise ValueError(f"{question.get('question_id')}: {'; '.join(errors)}")
    return row


def validate(asset, document: dict) -> None:
    if not isinstance(asset, dict) or asset.get('schema') != SCHEMA:
        raise ValueError('root-order/1: schema 오류')
    if asset.get('revision') != document.get('revision'):
        raise ValueError('root-order/1: 다른 판의 판정')
    questions = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    rows, rest = asset.get('questions'), asset.get('not_ordered')
    if not isinstance(rows, dict) or not isinstance(rest, dict):
        raise ValueError('root-order/1: questions·not_ordered 필요')
    for qid, row in rows.items():
        errors = row_errors(questions[qid], row) if qid in questions else ['판에 없는 문항']
        if errors:
            raise ValueError(f'root-order/1 {qid}: {"; ".join(errors)}')


def attachable(asset, revision: str, question: dict):
    """서버용: 이 판·이 문항 글에 맞는 순서 칸, 없거나 안 맞으면 None. 예외를 내지 않는다."""
    try:
        if not isinstance(asset, dict) or asset.get('schema') != SCHEMA or asset.get('revision') != revision:
            return None
        row = (asset.get('questions') or {}).get(question.get('question_id'))
        return row if row is not None and not row_errors(question, row) else None
    except Exception:  # noqa: BLE001 — 깨진 asset은 판정 없음과 같다
        return None


def correct(question: dict, row: dict) -> list[dict]:
    """올바른 순서의 단계 [{id, text}]."""
    found = units(question)
    return [{'id': item_id(question['question_id'], found[i]), 'text': found[i]} for i in row['order']]


def _rank(seed: str, salt: str, key: str) -> str:
    return hashlib.sha256(f'{salt}\n{seed}\n{key}'.encode()).hexdigest()


def shuffled(question: dict, row: dict, seed: str) -> list[dict]:
    """앞면에 보일 섞은 단계. 같은 씨앗이면 늘 같다. 올바른 순서와 같게 섞이면 다른 소금으로 다시 섞는다."""
    right = correct(question, row)
    ids = [c['id'] for c in right]
    for attempt in range(8):
        out = sorted(right, key=lambda c: _rank(seed, f'order-items-{attempt}', c['id']))
        if [c['id'] for c in out] != ids:
            return out
    return right[1:] + right[:1]   # 여덟 번 다 같게 나올 일은 사실상 없다. 그래도 정답 순서는 보이지 않게 한다.
