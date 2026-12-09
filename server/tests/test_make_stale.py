"""강의 패널의 만들기 버튼이 읽는 두 값(docs/changes/2026-12-08-make-left-stale).

복습 퀴즈: `materialsReady`(올해 필기 등록) · `materialsChanged`(공개판을 만든 자료와 지금 자료의 asset id가 다름).
예습 퀴즈: `materialsChanged`(마지막으로 다 만든 뒤 예습 링크가 바뀜).
격리된 sqlite·로컬 저장소(root_support.setup). 운영 DB·러너·모델 없음."""
from datetime import UTC, datetime, timedelta
from tests.root_support import setup, ADMIN
client, user, SessionLocal = setup()
from app.models import Asset, PrequizJob, Preview
from app.models.root_generation import RootGeneration
from app.models.root_learning import RootControl

user('admin', True)
GEN = ADMIN + '/generation'
PRE = '/api/admin/lectures/test/demo/prequiz-job?kind=pre'


def review():
    r = client.get(GEN); assert r.status_code == 200, r.text
    body = r.json(); return body['materialsReady'], body['materialsChanged']


def asset(aid, kind):
    with SessionLocal() as db:
        db.add(Asset(id=aid, subject='test', run_id='demo', kind=kind, filename=aid + '.pdf', object_key='k/' + aid)); db.commit()


def drop(aid):
    with SessionLocal() as db:
        db.delete(db.get(Asset, aid)); db.commit()


def published(gid, sources, notes_only=False):
    with SessionLocal() as db:
        job = PrequizJob(subject='test', run_id='demo', kind='bank', state='done', stage='', message='')
        db.add(job); db.flush()
        packet = {'revision': 'auto-' + gid, 'privatePilot': False, 'conceptMap': '', 'points': '', 'scope': '', 'examDate': None,
                  'inputMode': 'source', 'authoring': 'cli', 'sources': [{'id': f'S{i + 1}', 'kind': k, 'assetId': a, 'filename': a + '.pdf'}
                                                                         for i, (k, a) in enumerate(sources)]}
        if notes_only: packet['notesOnly'] = True
        db.add(RootGeneration(id=gid, job_id=job.id, subject='test', run_id='demo', user_id='admin', request_id='req-' + gid,
                              input_digest=gid.ljust(64, '0'), baseline='b' * 64, packet=packet, result={}, result_digest='d' * 64))
        control = db.get(RootControl, ('test', 'demo')) or RootControl(subject='test', run_id='demo')
        control.revision, control.enabled, control.allowed_users = 'auto-' + gid, True, []
        db.merge(control); db.commit()


assert review() == (False, False)
assert client.get(GEN).json()['generation'] is None
asset('notes-1', 'notes_current')
assert review() == (True, False)
print('PASS a first 복습 퀴즈 waits for this year\'s notes')

published('g1', [('notes_current', 'notes-1')])
assert review() == (True, False)
asset('jokbo-1', 'jokbo')
assert review() == (True, True)
published('g2', [('notes_current', 'notes-1'), ('jokbo', 'jokbo-1')])
assert review() == (True, False)
drop('notes-1'); asset('notes-2', 'notes_current')
assert review() == (True, True)
published('g3', [('notes_current', 'notes-2')], notes_only=True)
assert review() == (True, False)                    # 족보 빼고 만든 판은 족보를 안 본다
print('PASS the published revision\'s materials are compared by asset id; a notes-only revision ignores the jokbo')


def pre():
    r = client.get(PRE); assert r.status_code == 200, r.text
    return r.json()['materialsChanged']


with SessionLocal() as db:
    db.add(Preview(subject='test', run_id='demo', share_url='https://chatgpt.com/share/one')); db.commit()
    stamp = db.get(Preview, ('test', 'demo')).updated_at
assert pre() is False                               # 다 만든 예습 퀴즈가 없다
with SessionLocal() as db:
    db.add(PrequizJob(subject='test', run_id='demo', kind='pre', state='done', stage='', message='',
                      finished_at=datetime.now(UTC) + timedelta(hours=1))); db.commit()
assert pre() is False
with SessionLocal() as db:
    db.get(Preview, ('test', 'demo')).share_url = 'https://chatgpt.com/share/one'; db.commit()   # 같은 주소를 다시 저장
    assert db.get(Preview, ('test', 'demo')).updated_at == stamp
    job = db.scalars(__import__('sqlalchemy').select(PrequizJob).where(PrequizJob.kind == 'pre')).one()
    job.finished_at = datetime.now(UTC) - timedelta(hours=1)
    db.get(Preview, ('test', 'demo')).updated_at = datetime.now(UTC) - timedelta(hours=2); db.commit()
assert pre() is False                               # 링크를 붙인 뒤에 다 만들었다
with SessionLocal() as db:
    db.get(Preview, ('test', 'demo')).share_url = 'https://chatgpt.com/share/two'; db.commit()
assert pre() is True
assert client.get('/api/admin/lectures/test/demo/prequiz-job?kind=main').json()['materialsChanged'] is False
print('PASS the 예습 퀴즈 remake lights up only when the link changed after the last finished one')


# 무엇이 바뀌었나(docs/changes/2026-12-09-remake-changed-materials): 종류별로, 같은 asset id 기준.
def changes():
    body = client.get(GEN).json()
    return {c['kind']: (c['change'], c['label'], c['before'], c['after'], c['uploadedAt'] is not None) for c in body['materialsChanges']}


published('g4', [('notes_current', 'notes-2'), ('jokbo', 'jokbo-1')])
assert changes() == {}                                        # 같으면 빈 목록
drop('jokbo-1')
assert changes() == {'jokbo': ('removed', '족보', ['jokbo-1.pdf'], [], False)}
asset('jokbo-2', 'jokbo')
assert changes() == {'jokbo': ('new-file', '족보', ['jokbo-1.pdf'], ['jokbo-2.pdf'], True)}
published('g5', [('notes_current', 'notes-2'), ('jokbo', 'jokbo-2')])
assert changes() == {}
drop('notes-2'); asset('notes-3', 'notes_current')
assert changes() == {'notes_current': ('new-file', '올해 필기', ['notes-2.pdf'], ['notes-3.pdf'], True)}
drop('jokbo-2')
with SessionLocal() as db:                                    # 같은 파일명으로 다시 올림 = 새 asset
    db.add(Asset(id='jokbo-3', subject='test', run_id='demo', kind='jokbo', filename='jokbo-2.pdf', object_key='k/jokbo-3')); db.commit()
got = changes()
assert list(got) == ['notes_current', 'jokbo'], got           # 올해 필기가 먼저
assert got['jokbo'] == ('reuploaded', '족보', ['jokbo-2.pdf'], ['jokbo-2.pdf'], True)
published('g6', [('notes_current', 'notes-3')])
assert changes() == {'jokbo': ('added', '족보', [], ['jokbo-2.pdf'], True)}
published('g7', [('notes_current', 'notes-3')], notes_only=True)
assert changes() == {}                                        # 족보 빼고 만든 판은 족보를 안 본다
print('PASS the panel learns which material changed: added, new file, re-uploaded, removed')
