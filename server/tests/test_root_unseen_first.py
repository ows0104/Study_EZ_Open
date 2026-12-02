"""오늘 학습 「미열람 먼저」(docs/changes/2026-12-02-mix-unseen-first).

켜면 본 적 없는 과제가 모두 앞에, 본 과제(선행으로 앞당겨진 복습·답만 연 과제 포함)가 뒤에 온다. 각 묶음 안의 순서는 그대로다.
저장은 오늘 학습 중요도와 같은 root_event(kind='focus'). 칩처럼 오늘 흐름의 안 푼 뒷부분을 다시 놓는다."""
from datetime import timedelta
from tests.test_root_prereq_release import two_goal_document, rated, studied, ids, every, later, focus, EXISTENCE
from tests.root_support import POLICY, NOW, BASE, publish, view, action
from app.root_learning.planning import plan

doc = two_goal_document()

# 1. 어제 틀린 선행 목표(T1)가 오늘 새 목표(T2) 앞을 통째로 차지한다. 미열람 먼저면 새 목표가 먼저, 나머지 순서는 그대로.
missed = studied('independent', 'missed', 'independent')
base = ids(plan(doc, missed, every, later, POLICY, focus=focus))
assert [t for t, _ in base] == EXISTENCE + ['task-q2'], base
first = ids(plan(doc, missed, every, later, POLICY, focus=focus, unseen_first=True))
assert first == [base[-1]] + base[:-1], first

# 2. 본 것이 없으면 같다.
assert ids(plan(doc, [], every, later, POLICY, focus=focus, unseen_first=True)) == ids(plan(doc, [], every, later, POLICY, focus=focus))

# 3. 답만 연(평가 없음) 과제도 본 과제다: 앞쪽 슬라이드여도 뒤로.
opened = rated('task-q1', 'D1', NOW, 'missed')[:1]
normal = [t for t, _ in ids(plan(doc, opened, every, later, POLICY))]
moved = [t for t, _ in ids(plan(doc, opened, every, later, POLICY, unseen_first=True))]
assert normal[0] == 'task-q1' and moved[-1] == 'task-q1' and sorted(normal) == sorted(moved), (normal, moved)
assert [t for t in moved if t != 'task-q1'] == [t for t in normal if t != 'task-q1'], (normal, moved)

# ── API: 저장·생략·멱등·흐름 다시 놓기 ──
from fastapi.testclient import TestClient
from app.main import app
from app.auth import CurrentUser, get_current_user, APP_POLICY, ROLE_ADMIN
from app.database import SessionLocal
from app.routes import root_learning


def user(uid='a', admin=False):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=uid, email=f'{uid}@example.com', is_admin=admin, apps=dict.fromkeys(APP_POLICY, ROLE_ADMIN))


client = TestClient(app)
publish(client, user)
user('a')
FOCUS = BASE + '/focus'
assert client.get(BASE).json()['focus']['unseenFirst'] is False   # 기본 꺼짐
r = client.post(BASE + '/sessions', json={'requestId': 's1'}); assert r.status_code == 200, r.text
sid = r.json()['sessionId']
task = view(client, sid)['task']['id']
assert action(client, sid, 'u-r1', 'reveal', attempted=True, response='x').status_code == 200
assert action(client, sid, 'u-g1', 'rate', grade='missed').status_code == 200

root_learning.now = lambda: NOW + timedelta(days=3)
planned = [t['task_id'] for t in client.get(BASE).json()['plan']['tasks']]
r = client.put(FOCUS, json={'requestId': 'u-f1', 'tiers': ['Essential', 'Core', 'Important', 'Optional'], 'unseenFirst': True})
assert r.status_code == 200, r.text
assert r.json()['focus']['unseenFirst'] is True and r.json()['focus']['prereqs'] is True
after = [t['task_id'] for t in r.json()['plan']['tasks']]
assert task in planned and planned[-1] != task and after[-1] == task and sorted(after) == sorted(planned), (planned, after)
# 생략하면 지난 선택을 둔다. 멱등: 같은 ID의 다른 내용은 409.
r = client.put(FOCUS, json={'requestId': 'u-f2', 'tiers': ['Core']}); assert r.json()['focus']['unseenFirst'] is True
assert client.put(FOCUS, json={'requestId': 'u-f1', 'tiers': ['Essential', 'Core', 'Important', 'Optional'], 'unseenFirst': False}).status_code == 409
r = client.put(FOCUS, json={'requestId': 'u-f3', 'tiers': ['Essential', 'Core', 'Important', 'Optional'], 'unseenFirst': False})
assert r.json()['focus']['unseenFirst'] is False and [t['task_id'] for t in r.json()['plan']['tasks']] == planned

# 오늘 흐름을 연 뒤 켜면 안 푼 뒷부분이 다시 놓인다.
r = client.post(BASE + '/sessions', json={'requestId': 's2'}); assert r.status_code == 200, r.text
sid = r.json()['sessionId']
assert view(client, sid)['task']['id'] == planned[0]
client.put(FOCUS, json={'requestId': 'u-f4', 'tiers': ['Essential', 'Core', 'Important', 'Optional'], 'unseenFirst': True})
from app.models.root_learning import RootSession
with SessionLocal() as db:
    assert [t['task_id'] for t in db.get(RootSession, sid).tasks] == after, after

print('root unseen first: ok')
