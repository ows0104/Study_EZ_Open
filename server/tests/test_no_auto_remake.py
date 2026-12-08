"""예습 링크가 바뀌어도 이미 만든 예습 퀴즈는 저절로 다시 만들지 않는다(docs/changes/2026-12-08-no-auto-remake).

처음 붙은 링크는 지금처럼 자동 일감이 서고, 다 만든 뒤 링크가 바뀌면 일감이 안 서고 패널의 「다시 만들기」가 색을 띤다.
격리된 sqlite·로컬 저장소(root_support.setup). 운영 DB·러너 없음."""
from tests.root_support import setup
client, user, SessionLocal = setup()
from sqlalchemy import select
from app.main import app
from app.auth import CurrentUser, require_runner
from app.models import PrequizJob
app.dependency_overrides[require_runner] = lambda: CurrentUser(id='runner', email='', is_admin=True)
user('admin', True)
LINK = '/api/admin/lectures/test/demo/preview'
JOB = '/api/admin/lectures/test/demo/prequiz-job?kind=pre'


def save(url):
    r = client.put(LINK, json={'shareUrl': url}); assert r.status_code == 200, r.text
    return r.json()['queued']


first = save('https://chatgpt.com/share/first')
assert first is not None and first['kind'] == 'pre' and first['origin'] == 'auto', first
print('PASS the first link queues the automatic 예습 퀴즈')

with SessionLocal() as db:
    job = db.get(PrequizJob, first['id']); job.state = 'done'; db.commit()
assert save('https://chatgpt.com/share/second') is None
with SessionLocal() as db:
    assert [j.state for j in db.scalars(select(PrequizJob).where(PrequizJob.kind == 'pre'))] == ['done']
assert client.get(JOB).json()['materialsChanged'] is True
print('PASS a changed link on a made 예습 퀴즈 queues nothing and lights the remake button')

made = client.post(JOB, json={'force': True}); assert made.status_code == 200, made.text
assert made.json()['created'] is True and made.json()['job']['force'] is True
print('PASS the administrator still remakes it by pressing 다시 만들기')
