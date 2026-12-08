"""Main-Quiz 오답노트(docs/changes/2026-12-08-wrong-notes-redesign).

담기는 조건은 하나다: 그 과제의 **마지막 평가가 Again(missed)**. 다음에 Hard 이상으로 평가하면 저절로 빠진다.
사람이 오답노트에서 X로 뺀 것은 `root_event(kind='wrongnote')` 한 줄로 남는다(표 추가 없음, 기존 내 중요도·메모와 같은 방식).
뺀 뒤에 다시 Again으로 평가하면 다시 담긴다 — 빼기는 그때까지의 오답에만 듣는다.

별표(2026-12-08-mq-star): 별표 붙은 문항은 오답이 아니어도 싣는다(`wrong` 거짓). 빼기(X)는 오답에만 듣는다 —
별표 문항은 별표를 떼야 빠진다.

읽기만 한다. 복습일·학습률·평가 기록은 바꾸지 않는다. 내 문제(mine)는 판 문서에 없어 담지 않는다.
"""
import copy

from . import content
from .policy import instant
from .state import direction_owners, per_task, replay, replay_tasks

KIND = 'wrongnote'  # root_event.kind는 16자 칸이다.


def removals(events, revision, carried=None):
    """question_id → 마지막 빼기/다시 담기 {'removed': bool, 'at': datetime}. 이전 판의 것은 링크된 같은 지문에만 잇는다."""
    carried = carried or {}
    out = {}
    rows = sorted((e for e in events if e['kind'] == KIND), key=lambda e: (e['payload'].get('seq', 0), instant(e['at'])))
    for e in rows:
        p = e['payload']
        qid = p['question_id'] if e['revision'] == revision else carried.get((e['revision'], p['question_id']))
        if qid:
            out[qid] = {'removed': bool(p['removed']), 'at': instant(e['at'])}
    return out


def next_seq(events):
    return 1 + sum(e['kind'] == KIND for e in events)


def entries(document, events, now, policy, starred=frozenset()):
    """이 판의 오답: [{'task_id', 'question_id', 'lastAt', 'wrongCount', 'removed', 'wrong'}] 판 문서의 과제 순서.

    `starred`(question_id 집합, 오답노트 목록만 준다)의 문항은 오답이 아니어도 싣는다(`wrong` 거짓).
    오답 풀기(mix)는 주지 않으므로 오답만 받는다.

    `removed`는 사람이 뺐는가(목록에는 안 싣지만 「다시 담기」 직후 응답을 만들 때 쓴다).
    /4 판은 과제마다, 그 전 판은 방향마다 첫 과제(강의 목록 칸과 같은 단위)."""
    doc = copy.copy(document)
    doc.setdefault('exam_date', None)
    if per_task(doc):
        _, _, values = replay_tasks(doc, events, now, policy)
        value_of = lambda task: values.get(task['task_id'])
        tasks = doc['tasks']
    else:
        _, values = replay(doc, events, now, policy)
        value_of = lambda task: values.get(task['direction_id'])
        owners, served = direction_owners(doc), {}
        for task in doc['tasks']:
            if task['direction_id'] in owners:
                served.setdefault(task['direction_id'], task)
        tasks = list(served.values())
    carried = getattr(document, 'carried_questions', None) or {}  # 가벼운 문서의 속성(light.py)
    excluded = content.excluded_ids(events, doc['revision'], carried)
    gone = removals(events, doc['revision'], carried)
    misses = {}
    for e in events:
        if e['kind'] == 'rate' and e['revision'] == doc['revision'] and e['payload'].get('grade') == 'missed':
            misses[e['payload'].get('task_id')] = misses.get(e['payload'].get('task_id'), 0) + 1
    # 한 문항에 과제가 여럿이면(/4) 오답인 첫 과제를, 오답이 없으면 별표 문항의 첫 과제를 싣는다.
    picked, order = {}, []
    for task in tasks:
        value = value_of(task)
        qid = task['question_id']
        if qid in excluded:
            continue
        wrong = bool(value) and value.get('rating') == 'missed'
        if qid not in picked:
            if wrong or qid in starred:
                picked[qid] = (task, value, wrong)
                order.append(qid)
        elif wrong and not picked[qid][2]:
            picked[qid] = (task, value, wrong)
    out = []
    for qid in order:
        task, value, wrong = picked[qid]
        last = (value or {}).get('lastAt')
        mark = gone.get(qid)
        removed = wrong and bool(mark and mark['removed'] and (last is None or mark['at'] >= instant(last)))
        if removed and qid in starred:
            wrong = removed = False  # 오답에서는 뺐지만 별표가 남아 있다.
        out.append({'task_id': task['task_id'], 'question_id': qid, 'lastAt': instant(last).isoformat() if last else None,
                    'wrongCount': max(1, misses.get(task['task_id'], 0)) if wrong else misses.get(task['task_id'], 0),
                    'removed': removed, 'wrong': wrong})
    return out
