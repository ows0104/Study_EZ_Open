"""v6 등급: 문항이 적은 사실 근거를 기존 계산(studyez_contracts.bank.importance)에 넣는다. 모델 호출 없음.

    python grade.py <v6 out 폴더>

사용자 결정(2026-12-01 밤): 유전양식 I에서 Core가 78문항 중 49개로 부풀어, v6에서는 두 가지를 바꾼다(공용 importance.py는 그대로).
- 학습목표·Summary는 1.5점이 아니라 1.0점: Summary 한 쪽에 18문항이 걸려 그것만으로 Core가 됐다.
- 슬라이드 강조가 문항의 30% 넘게 붙은 강의에서는 슬라이드 강조를 세지 않는다: 슬라이드 대부분에 색을 쓰는 교수면 가르는 힘이 없다(30%는 임시 선).

사용자 결정(2026-12-01): 이전 계산 방식을 쓴다. 다만 모델은 사실 근거만 적고(clinical·structural 없음),
구조 근거는 코드가 선행 문항에서 계산한다 — 다른 문항이 딛고 선 문항은 그 문항들 가운데 가장 높은 등급을 물려받는다
(기존 `_carry`, 11-26 「줄기 문항은 위에 선 문항과 같은 등급」). Optional은 있어도 된다.
교수의 「알아 두라·기억하라」는 예고(exam_forecast)로 센다.
"""
import json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from studyez_contracts.bank import importance

TIERS = ('Essential', 'Core', 'Important', 'Optional')
OBJECTIVE_WEIGHT, COMMON_SLIDE_EMPHASIS = 1.0, 0.30


def basis(question, items):
    """기존 importance_basis 줄. 족보는 item_id에서 연도·올해 교수 여부를 읽는다."""
    page = [{'source_id': 'S1', 'pages': [question['learning_page'] or 1]}]
    rows = []
    if (question['forecast'] or '').strip():
        rows.append({'kind': 'exam_forecast', 'refs': page, 'quote': (question['forecast'] or '').strip(), 'reason': 'forecast', 'year': None})
    for item_id in question['exam']:
        item = items.get(item_id)
        if item is None: continue   # 색인에 없는 id는 세지 않는다
        ref = [{'source_id': item['source_id'], 'pages': item['pages']}]
        if item['own']: rows.append({'kind': 'current_exam', 'refs': ref, 'quote': '', 'reason': item_id, 'year': int(str(item['year'])[:4])})
        else: rows.append({'kind': 'other_exam', 'refs': ref, 'quote': '', 'reason': item_id, 'year': None})
    for e in question.get('emphasis', []):
        rows.append({'kind': e['kind'], 'refs': [{'source_id': 'S1', 'pages': [e['page']]}], 'quote': '', 'reason': e['kind'], 'year': None})
    return rows


def table(questions, items, carry='chain', marked=None):
    """v6 가중치로 `_table`을 부른다. 공용 가중치는 부르는 동안만 바꾸고 되돌린다."""
    share = sum(any(e['kind'] == 'slide_emphasis' for e in q.get('emphasis', [])) for q in questions) / max(1, len(questions))
    kept = dict(importance.WEIGHTS)
    importance.WEIGHTS.update(learning_objective=OBJECTIVE_WEIGHT, slide_emphasis=0.0 if share > COMMON_SLIDE_EMPHASIS else kept['slide_emphasis'])
    try: return _table(questions, items, carry, marked)
    finally: importance.WEIGHTS.clear(); importance.WEIGHTS.update(kept)


def _table(questions, items, carry='chain', marked=None):
    """carry: 'chain'은 사슬 끝까지(기존), 'step'은 바로 위에 선 문항에서만, 'none'은 물려받지 않음."""
    # marked: 족집게형 교수의 짚은 쪽 기록(marked.py). 다른 교수 족보를 올해 것으로 올리지 않고, 짚은 쪽 문항은 Core 이상이다.
    own = any(i['own'] for i in items.values()) or bool(marked)
    items = items if own else {k: {**v, 'own': True} for k, v in items.items()}   # 올해 교수 문항이 없으면 참고 기출을 올해 것처럼
    by = {q['id']: basis(q, items) for q in questions}
    pre = {q['id']: q['prerequisites'] for q in questions}
    carries = {}
    for q in questions:
        for p in q['prerequisites']:
            assert p in pre and p != q['id'], f"{q['id']}: 선행 {p}는 다른 문항이어야 한다"
            carries.setdefault(p, []).append(q['id'])
    # 번호 순서는 묻지 않는다. 돌고 도는 선행이 있어도 멈추지 않는다: 물려받기는 더 오를 것이 없을 때 끝나고, 순서는 order.py가 푼다.
    profile = {'emphasis_style': 'slide'}
    if carry == 'chain':
        return importance.question_table(by, profile, carries=carries)['questions']
    rows = importance.question_table(by, profile, carries={})['questions']
    if marked:
        on = {p for row in marked['pages'] if row['source_id'] == 'S1' for p in row['pages']}
        for q in questions:
            r = rows[q['id']]
            if q['learning_page'] in on and r['rule'] != 'exclusion' and importance.ORDER[r['tier']] < importance.ORDER['Core']:
                r.update(tier='Core', importance=importance.BANK_IMPORTANCE['Core'], rule='marked_page')
    if carry == 'step':
        own_tier = {k: v['tier'] for k, v in rows.items()}
        for trunk, leaves in carries.items():
            top = max((own_tier[l] for l in leaves), key=importance.ORDER.get)
            if rows[trunk]['rule'] != 'exclusion' and importance.ORDER[rows[trunk]['tier']] < importance.ORDER[top]:
                rows[trunk].update(tier=top, importance=importance.BANK_IMPORTANCE[top], rule='carries')
    if carry == 'decay':
        # 사용자 2026-12-01: 중요도 = max(원래 중요도, 위에 선 문항의 중요도 - 1). 한 단 내려올 때마다 한 등급씩 줄어 멀리 퍼지지 않는다.
        name = {v: k for k, v in importance.ORDER.items()}
        changed = True
        while changed:
            changed = False
            for trunk, leaves in carries.items():
                if rows[trunk]['rule'] == 'exclusion': continue
                level = max(importance.ORDER[rows[l]['tier']] for l in leaves) - 1
                if level > importance.ORDER[rows[trunk]['tier']]:
                    rows[trunk].update(tier=name[level], importance=importance.BANK_IMPORTANCE[name[level]], rule='carries')
                    changed = True
    return rows


if __name__ == '__main__':
    out = Path(sys.argv[1])
    questions = json.loads((out / 'questions.json').read_bytes().decode('utf-8-sig'))['questions']
    items = {i['item_id']: i for s in json.loads((out / 'exam-items.json').read_text(encoding='utf-8'))['sources'] for i in s['items']}
    import marked as marked_module
    marked_record = marked_module.of(out)
    result = {}
    for carry in ('none', 'decay', 'step', 'chain'):
        rows = table(questions, items, carry, marked_record)
        count = Counter(r['tier'] for r in rows.values())
        print(f"물려받기 {carry:5}:", ' '.join(f'{importance.LABEL[t]}:{count[t]}' for t in TIERS), '| 물려받아 오른 문항', sum(r['rule'] == 'carries' for r in rows.values()))
        result[carry] = {k: {'tier': importance.LABEL[v['tier']], 'rule': v['rule'], 'score': v['score']} for k, v in rows.items()}
    (out / 'grades.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    kinds = Counter(k for q in questions for k in {e['kind'] for e in q.get('emphasis', [])})
    print('강조 종류별 문항 수', dict(kinds), '| 근거가 하나도 없는 문항', sum(1 for q in questions if not (q['forecast'] or '').strip() and not q['exam'] and not q.get('emphasis')))
    quotes = Counter((q['forecast'] or '').strip() for q in questions if (q['forecast'] or '').strip())
    print('교수 발언', len(quotes), '종:', ' / '.join(f'{n}문항 「{t[:36]}」' for t, n in quotes.most_common(6)))
