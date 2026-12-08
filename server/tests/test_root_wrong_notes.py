"""Main-Quiz 오답노트(docs/changes/2026-12-08-wrong-notes-redesign).

마지막 평가가 Again인 문항만 담긴다, 사람이 빼고 다시 담는다, 뺀 뒤 다시 Again이면 다시 담긴다,
오답 풀기 회차는 오답노트 문항만 낸다."""
from datetime import timedelta
from tests.root_support import setup, publish, view, action, NOW, BASE
client, user, SessionLocal = setup()
from app.routes import root_learning
publish(client, user)
SESSIONS = BASE + '/mix-sessions'
NOTES = '/api/root-learning/wrong-notes'
ALL = ['Essential', 'Core', 'Important', 'Optional']


def begin(request, **more):
    return client.post(SESSIONS, json={'requestId': request, 'tiers': ALL, 'unseen': False, 'ignoreSchedule': False,
                                       'order': 'ordered', **more})


def tasks(sid):
    with SessionLocal() as db:
        from app.models.root_learning import RootSession
        return db.get(RootSession, sid).tasks


def notes():
    r = client.get(NOTES); assert r.status_code == 200, r.text
    return r.json()


def put(question, request, removed):
    return client.put(f'{BASE}/questions/{question}/wrong-note', json={'requestId': request, 'removed': removed})


# 아무것도 안 풀었다: 비어 있다. 오답 풀기도 열 것이 없다.
assert notes() == {'lectures': [], 'items': [], 'stars': True}
assert begin('w0', wrong=True).status_code == 409

# task1은 Again, task2는 Good.
sid = begin('m1', unseen=True).json()['sessionId']
first, second = tasks(sid)[0], tasks(sid)[1]
assert action(client, sid, 'r1', 'reveal', attempted=True, response='x').status_code == 200
assert action(client, sid, 'g1', 'rate', grade='missed').status_code == 200
assert action(client, sid, 'r2', 'reveal', attempted=True, response='y').status_code == 200
assert action(client, sid, 'g2', 'rate', grade='independent').status_code == 200

got = notes()
assert [(i['taskId'], i['questionId'], i['wrongCount'], i['starred']) for i in got['items']] == [
    (first['task_id'], first['question_id'], 1, False)], got
assert [(l['count'], l['title']) for l in got['lectures']] == [(1, 'Synthetic root lecture')], got   # 판 문서 제목(모아풀기 시작 화면과 같다)
# 블럭 거르기(2026-12-08-wrongnote-block): lecture=과목/runId를 주면 그 강의만.
def scoped(*lectures):
    r = client.get(NOTES, params=[('lecture', l) for l in lectures]); assert r.status_code == 200, r.text
    return r.json()
assert scoped('test/demo') == got
assert scoped('test/demo', 'other/run') == got
assert scoped('other/run') == {'lectures': [], 'items': [], 'stars': True}
assert scoped('malformed') == {'lectures': [], 'items': [], 'stars': True}
item = got['items'][0]
assert item['question']['question_id'] == first['question_id'] and not item['question'].get('stimuli') and item['question']['figures'] == 0
assert 'answer' not in item and 'answer' not in item['question']   # 답은 상세가 준다
assert item['lastAt']

# 빼기 → 목록에서 사라진다. 같은 요청은 같은 결과, 다른 내용은 409, 없는 문항은 404.
r = put(first['question_id'], 'x1', True); assert r.status_code == 200 and r.json() == {'removed': True}, r.text
assert put(first['question_id'], 'x1', True).json() == {'removed': True}
assert put(first['question_id'], 'x1', False).status_code == 409
assert put('no-such-question', 'x2', True).status_code == 404
assert notes()['items'] == []
assert begin('w1', wrong=True).status_code == 409          # 뺀 문항은 오답 풀기에도 없다
# 다시 담기.
assert put(first['question_id'], 'x3', False).json() == {'removed': False}
assert [i['taskId'] for i in notes()['items']] == [first['task_id']]

# 오답 풀기: 오답노트 문항만, 복습 주기와 상관없이. 같은 조건은 잇고, 보통 모아풀기 회차와는 따로다.
r = begin('w2', wrong=True); assert r.status_code == 200, r.text
wrong_sid = r.json()['sessionId']
assert [t['task_id'] for t in tasks(wrong_sid)] == [first['task_id']] and wrong_sid != sid
assert begin('w3', wrong=True).json()['sessionId'] == wrong_sid
assert begin('w4', wrong=True, tiers=['Optional']).status_code == 409   # 중요도는 그대로 거른다

# 뺀 뒤 다시 Again으로 평가하면 다시 담긴다(틀림 2).
root_learning.now = lambda: NOW + timedelta(hours=1)
assert put(first['question_id'], 'x4', True).status_code == 200 and notes()['items'] == []
root_learning.now = lambda: NOW + timedelta(hours=2)
assert action(client, wrong_sid, 'r3', 'reveal', attempted=True, response='x').status_code == 200
assert action(client, wrong_sid, 'g3', 'rate', grade='missed').status_code == 200
again = notes()['items']
assert [(i['taskId'], i['wrongCount']) for i in again] == [(first['task_id'], 2)], again

# Hard 이상으로 평가하면 저절로 빠진다.
root_learning.now = lambda: NOW + timedelta(days=3)
r = begin('w5', wrong=True); assert r.status_code == 200, r.text
assert action(client, r.json()['sessionId'], 'r4', 'reveal', attempted=True, response='x').status_code == 200
assert action(client, r.json()['sessionId'], 'g4', 'rate', grade='partial').status_code == 200
assert notes() == {'lectures': [], 'items': [], 'stars': True}
# Z로 그 평가를 되돌리면 다시 오답이다.
assert action(client, r.json()['sessionId'], 'u4', 'undo').status_code == 200
assert [i['taskId'] for i in notes()['items']] == [first['task_id']]
print('root wrong notes ok')
