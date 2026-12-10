"""자유 노트의 「메모 모음」(routes/memo_collection.py `GET /api/me/memo-collection`, docs/changes/2026-12-10-memo-collection).

퀴즈·족보 「내 메모」를 강의별로 모아 읽기만 한다. 강의는 날짜순, 퀴즈 메모는 처음 쓴 순서(고쳐도 자리 그대로,
지웠다 다시 쓰면 맨 뒤), 족보 메모는 마지막으로 고친 순서. 같은 강의의 퀴즈·족보 메모는 한 제목 아래. 자기 것만.
"""
import os
from datetime import date, timedelta

os.environ.update(RUNNER_TOKEN='runner-token')
from tests.root_support import setup, publish, document, NOW, BASE  # noqa: E402
client, user, SessionLocal = setup()
from app.models import Lecture, TimetableEvent  # noqa: E402
from app.models.root_learning import RootEvent  # noqa: E402
from app.models import JokboNote  # noqa: E402
from app.routes import root_learning  # noqa: E402

PATH = '/api/me/memo-collection'
RUNNER = {'Authorization': 'Bearer runner-token'}
ticks = iter(range(1, 10_000))
root_learning.now = lambda: NOW + timedelta(minutes=next(ticks))   # 메모마다 쓴 때가 다르다


def jokbo_doc(event_id, number, ids):
    return {
        'schema': 'jokbo-solve/1',
        'lecture': {'eventId': event_id, 'runId': None, 'number': number, 'title': f'족보 강의 {number}',
                    'currentProfessors': ['갑'], 'professorSource': 'notes'},
        'sections': [{'kind': 'same', 'professors': ['갑'], 'years': ['2025'], 'itemIds': ids}],
        'items': [{'id': i, 'year': 2025, 'number': n, 'stem': f'발문 {i}\n둘째 줄', 'choices': ['1', '2'], 'answers': [1],
                   'answerMode': 'one_of', 'answerStatus': 'key', 'verification': 'pending', 'explanation': None}
                  for n, i in enumerate(ids, 1)],
    }


def collection():
    r = client.get(PATH); assert r.status_code == 200, r.text
    return r.json()


def memo(request, qid, text):
    r = client.put(f'{BASE}/questions/{qid}/memo', json={'requestId': request, 'text': text}); assert r.status_code == 200, r.text


def jokbo_memo(event_id, item_id, text):
    r = client.put(f'/api/jokbo/events/{event_id}/items/{item_id}/memo', json={'text': text}); assert r.status_code == 200, r.text


def rows(kind):
    with SessionLocal() as db:
        return db.query(RootEvent).count() if kind == 'root' else db.query(JokboNote).count()


publish(client, user)
with SessionLocal() as db:
    for n, event_id in enumerate(['ev1', 'ev2'], 1):
        db.add(TimetableEvent(id=event_id, date=date(2026, 12, n), start_time='09:00', end_time='09:50',
                              title=f'강의 {n}', category='lecture', course='과목'))
    db.get(Lecture, ('test', 'demo')).timetable_event_id = 'ev1'     # 퀴즈 강의와 족보 칸 ev1은 같은 강의다
    db.commit()
for n, (event_id, ids) in enumerate([('ev1', ['a', 'b']), ('ev2', ['c'])], 1):
    r = client.put(f'/api/admin/jokbo/events/{event_id}?audience=all', json=jokbo_doc(event_id, str(n), ids), headers=RUNNER)
    assert r.status_code == 200, r.text

questions = {q['question_id']: q for q in document()['bank_snapshot']['questions']}
Q1, Q2 = list(questions)[:2]

# 메모가 없으면 비어 있다(웹은 목록 줄을 그리지 않는다).
assert collection() == {'updatedAt': '', 'lectures': []}

# 퀴즈 메모: 처음 쓴 순서. 고쳐 써도 자리는 그대로.
memo('m1', Q1, '첫 메모')
memo('m2', Q2, '**둘째** 메모\n- 목록')
memo('m3', Q1, '첫 메모 고침')
got = collection()
assert [(l['key'], l['title'], l['date']) for l in got['lectures']] == [('event:ev1', 'Synthetic root lecture', '2026-11-03')], got
quiz = got['lectures'][0]['quiz']
assert [(m['id'], m['text']) for m in quiz] == [(f'test/demo/{Q1}', '첫 메모 고침'), (f'test/demo/{Q2}', '**둘째** 메모\n- 목록')], quiz
assert quiz[0]['at'] < quiz[1]['at'] and got['lectures'][0]['jokbo'] == []
# 문제 글은 앞면 첫 줄 — 답이 섞이지 않는다.
for m, qid in zip(quiz, (Q1, Q2)):
    assert m['question'] and '\n' not in m['question'] and len(m['question']) <= 160, m
    assert questions[qid]['answer'] not in m['question'] or questions[qid]['answer'] in questions[qid]['question'], m
latest = got['updatedAt']
assert latest > quiz[1]['at']                      # 마지막으로 고친 때(m3)

# 지웠다 다시 쓰면 맨 뒤로 간다.
memo('m4', Q1, '')
assert [m['id'] for m in collection()['lectures'][0]['quiz']] == [f'test/demo/{Q2}']
memo('m5', Q1, '다시 씀')
assert [m['text'] for m in collection()['lectures'][0]['quiz']] == ['**둘째** 메모\n- 목록', '다시 씀']

# 족보 메모: 같은 강의(ev1)는 같은 제목 아래, 다른 칸(ev2)은 그 칸의 제목·날짜로. 강의는 날짜순.
jokbo_memo('ev2', 'c', '둘째 강의 족보')
jokbo_memo('ev1', 'b', 'b 먼저')
jokbo_memo('ev1', 'a', 'a 나중')
got = collection()
assert [(l['key'], l['title'], l['date']) for l in got['lectures']] == [
    ('event:ev1', 'Synthetic root lecture', '2026-11-03'), ('event:ev2', '족보 강의 2', '2026-12-02')], got
first, second = got['lectures']
assert [(m['id'], m['question'], m['text']) for m in first['jokbo']] == [
    ('ev1/b', '2025 2번 · 발문 b', 'b 먼저'), ('ev1/a', '2025 1번 · 발문 a', 'a 나중')], first
assert len(first['quiz']) == 2 and second['quiz'] == [] and [m['text'] for m in second['jokbo']] == ['둘째 강의 족보']
assert got['updatedAt'] > latest
# 고치면 그 메모가 맨 뒤로(족보는 마지막으로 고친 때).
jokbo_memo('ev1', 'b', 'b 고침')
assert [m['text'] for m in collection()['lectures'][0]['jokbo']] == ['a 나중', 'b 고침']
# 지우면 사라지고, 메모가 하나도 없는 강의는 빠진다.
jokbo_memo('ev2', 'c', '')
assert [l['key'] for l in collection()['lectures']] == ['event:ev1']

# 읽기만 한다: 여러 번 읽어도 기록이 늘지 않는다.
before = rows('root'), rows('jokbo')
collection(); collection()
assert (rows('root'), rows('jokbo')) == before

# 족보가 내려가면(볼 수 없으면) 그 메모는 모음에서 빠지고, 퀴즈 메모는 남는다.
from app.routes import jokbo as jokbo_routes  # noqa: E402
jokbo_routes._cache.clear()
real = jokbo_routes._load
jokbo_routes._load = lambda event_id: None
only_quiz = collection()['lectures']
assert len(only_quiz) == 1 and only_quiz[0]['jokbo'] == [] and len(only_quiz[0]['quiz']) == 2, only_quiz
jokbo_routes._load = real
jokbo_routes._cache.clear()

# 퀴즈 강의에 시간표 칸이 안 붙어 있으면 족보와 따로 선다.
with SessionLocal() as db:
    db.get(Lecture, ('test', 'demo')).timetable_event_id = None
    db.commit()
assert [l['key'] for l in collection()['lectures']] == ['lecture:test/demo', 'event:ev1']

# 남의 메모는 안 보인다.
user('b')
assert collection() == {'updatedAt': '', 'lectures': []}
print('PASS memo collection')
