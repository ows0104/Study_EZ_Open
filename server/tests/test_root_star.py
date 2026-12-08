"""복습 퀴즈(Main-Quiz) 별표(docs/changes/2026-12-08-mq-star).

별표를 붙이고 뗀다(root_event kind='star'), 풀이 화면 과제·미리 받기에 `starred`가 실린다,
오답노트 퀴즈 탭은 별표 문항을 오답이 아니어도 싣는다(`wrong` 거짓) — 오답 풀기에는 들어가지 않는다,
오답에서 뺀 문항도 별표가 남아 있으면 보인다, 남의 별표는 안 보인다."""
from tests.root_support import setup, publish, view, action, BASE
client, user, SessionLocal = setup()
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


def star(question, request, starred):
    return client.put(f'{BASE}/questions/{question}/star', json={'requestId': request, 'starred': starred})


assert notes() == {'lectures': [], 'items': [], 'stars': True}

sid = begin('m1', unseen=True).json()['sessionId']
first, second, third = tasks(sid)[0], tasks(sid)[1], tasks(sid)[2]
assert view(client, sid)['task']['starred'] is False

# 별표: 답 전에도 붙는다. 같은 요청은 같은 결과, 다른 내용은 409, 없는 문항은 404.
r = star(first['question_id'], 's1', True); assert r.status_code == 200 and r.json() == {'starred': True}, r.text
assert star(first['question_id'], 's1', True).json() == {'starred': True}
assert star(first['question_id'], 's1', False).status_code == 409
assert star('no-such-question', 's2', True).status_code == 404
assert view(client, sid)['task']['starred'] is True
frames = client.get(f'/api/root-learning/sessions/{sid}/prepare?start=0&count=2').json()['frames']
assert [f['task']['starred'] for f in frames] == [True, False], frames

# 안 풀었어도 별표 문항은 오답노트에 보인다(오답 아님, X 없음). 오답 풀기에는 없다.
got = notes()
assert [(i['questionId'], i['starred'], i['wrong'], i['wrongCount']) for i in got['items']] == [
    (first['question_id'], True, False, 0)], got
assert [l['count'] for l in got['lectures']] == [1]
assert begin('w0', wrong=True).status_code == 409

# 첫 문항 Again, 둘째 Good. 첫 문항은 오답이자 별표, 셋째에 별표.
assert action(client, sid, 'r1', 'reveal', attempted=True, response='x').status_code == 200
assert view(client, sid)['task']['starred'] is True and view(client, sid)['task']['answer'] is not None
assert action(client, sid, 'g1', 'rate', grade='missed').status_code == 200
assert action(client, sid, 'r2', 'reveal', attempted=True, response='y').status_code == 200
assert action(client, sid, 'g2', 'rate', grade='independent').status_code == 200
assert star(third['question_id'], 's3', True).status_code == 200
got = notes()['items']
assert [(i['questionId'], i['starred'], i['wrong']) for i in got] == [
    (first['question_id'], True, True), (third['question_id'], True, False)], got

# 오답에서 빼도 별표가 남아 있으면 보인다(오답 아님으로). 오답 풀기에서는 빠진다.
assert client.put(f'{BASE}/questions/{first["question_id"]}/wrong-note', json={'requestId': 'x1', 'removed': True}).status_code == 200
got = notes()['items']
assert [(i['questionId'], i['wrong']) for i in got] == [(first['question_id'], False), (third['question_id'], False)], got
assert begin('w1', wrong=True).status_code == 409

# 별표를 떼면 사라진다. 다시 담은 오답은 별표 없이 남는다.
assert star(third['question_id'], 's4', False).json() == {'starred': False}
assert client.put(f'{BASE}/questions/{first["question_id"]}/wrong-note', json={'requestId': 'x2', 'removed': False}).status_code == 200
assert star(first['question_id'], 's5', False).status_code == 200
got = notes()['items']
assert [(i['questionId'], i['starred'], i['wrong']) for i in got] == [(first['question_id'], False, True)], got

# 둘째(Good)에 별표를 붙였다 떼면 목록에 없다.
assert star(second['question_id'], 's6', True).status_code == 200 and star(second['question_id'], 's7', False).status_code == 200
assert [i['questionId'] for i in notes()['items']] == [first['question_id']]

# ── 별표 모아풀기: 별표 문항만, 복습 주기와 상관없이. 오답 풀기·보통 모아풀기와 따로 잇는다. ──
overview = client.get(BASE + '/mix').json()
assert sum(overview['starred'].values()) == 0, overview['starred']
assert begin('st0', starred=True).status_code == 409                    # 별표가 없으면 열 것이 없다
assert star(second['question_id'], 's8', True).status_code == 200       # Good으로 푼(복습 주기 전) 문항
assert star(third['question_id'], 's9', True).status_code == 200        # 아직 안 푼 문항
counts = client.get(BASE + '/mix').json()['starred']
assert sum(counts.values()) == 2, counts
r = begin('st1', starred=True); assert r.status_code == 200, r.text
star_sid = r.json()['sessionId']
assert sorted(t['question_id'] for t in tasks(star_sid)) == sorted([second['question_id'], third['question_id']]), tasks(star_sid)  # 묶음 순서는 보통 모아풀기와 같다
assert star_sid != sid and begin('st2', starred=True).json()['sessionId'] == star_sid   # 같은 조건은 잇는다
assert begin('st3', starred=True, tiers=['Optional']).status_code == 409             # 중요도는 그대로 거른다
# 오답이자 별표인 문항만: 첫 문항은 오답이지만 별표가 없고, 별표 문항은 오답이 아니다 → 없음.
assert begin('st4', starred=True, wrong=True).status_code == 409
assert star(first['question_id'], 's10', True).status_code == 200
r = begin('st5', starred=True, wrong=True); assert r.status_code == 200, r.text
assert [t['question_id'] for t in tasks(r.json()['sessionId'])] == [first['question_id']]
# 별표 모아풀기에서 한 평가는 보통 풀이와 같이 기록되고, 별표는 그대로다.
assert action(client, star_sid, 'sr1', 'reveal', attempted=True, response='z').status_code == 200
assert action(client, star_sid, 'sg1', 'rate', grade='independent').status_code == 200
assert second['question_id'] in {i['questionId'] for i in notes()['items'] if i['starred']}
print('root star ok')
