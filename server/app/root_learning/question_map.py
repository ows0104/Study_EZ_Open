"""Main-Quiz 문항 지도(docs/changes/2026-12-01-question-map-split).

준비된 과제의 문항을 선행 문항으로 이은 그래프의 재료. 판 문서에 이미 있는 `prerequisites`만 읽는다 —
새 저장 칸이 없고, 그림 바이트·근거 asset도 읽지 않는다. 답이 들어 있으므로 지도 열람 기록 경로로만 내보낸다.
"""
from app.root_learning import content
from app.root_learning.question_list import reference_pages


def has_concept_map(document):
    """개념 지도가 있는 판인가. 칸이 없으면 있다(기존 판 전부)."""
    return document.get('concept_map') != 'none'


def rows(document, current):
    """과제 순서(학습 순서)의 문항 행. `current`: 문항 → 내게 보이는 문항(개인 수정·내 중요도 반영).

    선행은 준비된 문항만 남긴다. 한 문항이 여러 과제면 처음 나온 자리 하나다."""
    questions = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    order = list(dict.fromkeys(t['question_id'] for t in document['tasks'] if t['question_id'] in questions))
    planned = set(order)
    out = []
    for qid in order:
        q = current(questions[qid])
        front = content.front({**q, 'stimuli': []})
        page = next((p['page'] for p in reference_pages(document, q) if not p['exam']), None)
        out.append({'questionId': qid, 'tier': front['tier'], 'format': front['format'], 'question': front['question'],
                    'answer': q.get('answer') if type(q.get('answer')) is str else '',
                    'figures': len(q.get('stimuli') or []), 'page': page,
                    'prerequisites': [p for p in dict.fromkeys(q.get('prerequisites') or []) if p in planned and p != qid]})
    return out
