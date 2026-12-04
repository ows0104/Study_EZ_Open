"""map-tree/6 (Main-Quiz v6, docs/changes/2026-12-01-main-quiz-v6-runner): 요청 → 접수 → 공개 → 학습 화면.

서버는 받은 문항으로 문서를 다시 조립해 러너가 보낸 것과 대조한다. 개념 지도가 없는 판이라 지도 응답은 문항 지도를 싣고
`conceptMap`은 거짓이다. 격리된 sqlite·로컬 저장소(root_support.setup). 러너·모델·운영 데이터 없음(PyMuPDF도 쓰지 않는다)."""
import copy
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(1, str(ROOT))
from tests.root_support import setup, ADMIN, BASE
client, user, SessionLocal = setup()
from app.models import Asset, PrequizJob
from app.models.root_generation import RootGeneration
from app.models.root_learning import RootControl
from app.main import app
from app.auth import CurrentUser, require_runner
from app.routes import root_generation as routes
from app.routes.prequiz_jobs import claimed_job
from app.root_learning.review_notes import extract
from app.storage import ObjectStorage
from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots import map_tree
from studyez_contracts.roots.automation import packet_hash
app.dependency_overrides[require_runner] = lambda: CurrentUser(id='runner', email='', is_admin=True)

storage = ObjectStorage()
storage.put_bytes('v6/notes.pdf', b'%PDF-1.4 synthetic notes'); storage.put_bytes('v6/jokbo.pdf', b'%PDF-1.4 synthetic jokbo')
with SessionLocal() as db:
    db.add(Asset(id='notes-v6', subject='test', run_id='demo', kind='notes_current', filename='notes.pdf', object_key='v6/notes.pdf'))
    db.add(Asset(id='jokbo-v6', subject='test', run_id='demo', kind='jokbo', filename='jokbo.pdf', object_key='v6/jokbo.pdf'))
    db.commit()
user('admin', True)
URL = ADMIN + '/generation'
NEW = {'conceptMap': '', 'points': '', 'scope': '', 'examDate': None, 'inputMode': 'source', 'authoring': 'cli',
       'parallelAuthoring': False, 'pipeline': map_tree.PIPELINE6, 'privatePilot': False, 'resume': False}

r = client.post(URL, json={**NEW, 'requestId': 'v6-1'}); assert r.status_code == 200, r.text
job = r.json()['generation']
assert job['pipeline'] == 'map-tree/6' and job['state'] == 'queued'
with SessionLocal() as db:
    row = db.get(RootGeneration, job['id'])
    assert row.packet['pipeline'] == map_tree.PIPELINE6 and row.packet['sourceAssessmentFormat'] == map_tree.FORMAT6
    assert packet_hash(row.packet) == row.packet['inputHash']
    map_tree.require_server_packet(row.packet)
    claim = db.get(PrequizJob, job['jobId']); claim.state = 'running'; db.commit()
    assert claimed_job(db, claim)['rootGenerationId'] == job['id']          # 러너가 집는 일감에 묶인다
print('PASS a map-tree/6 request is stored with its own packet format and reaches the runner')

import inspect
assert 'pipeline=map_tree.PIPELINE6' in inspect.getsource(routes.auto_request)   # 2026-12-02: 자동 요청은 v6 (docs/changes/2026-12-02-auto-request-v6)
print('PASS the automatic request names map-tree/6')

base = '/api/admin/root-generation/' + job['id']
packet = client.get(base + '/input').json()['packet']


def q(i, form='basic', answers=('답',), page=1, pre=(), **more):
    return {'id': f'Q{i:03d}', 'format': form, 'question': f'문항 {i}의 발문은?', 'answers': list(answers), 'options': [], 'explanation': '',
            'learning_page': page, 'prerequisites': [f'Q{p:03d}' for p in pre], 'exam': [], 'forecast': '', 'emphasis': [], 'image': None, **more}


QUESTIONS = [q(1, page=2), q(2, 'list', ('가', '나'), pre=(1,), forecast='알아 두세요'), q(3, 'ox', ('O',), explanation='이유.'),
             q(4, 'sequence', ('하나', '둘', '셋'), emphasis=[{'kind': 'professor_remark', 'page': 1}])]
SOURCES = [{'source_id': s['id'], 'label': s['filename'], 'sha256': s['sha256'], 'kind': 'exam' if s['kind'] == 'jokbo' else 'notes', 'page_count': 3}
           for s in packet['sources']]
built = v6.assemble(subject=packet['subject'], run_id=packet['runId'], title=packet['title'], revision=packet['revision'], sources=SOURCES,
                    scope='S1은 올해 필기(3쪽)다.', questions=QUESTIONS, items={}, exam_date=packet.get('examDate'))
REVIEWS = [{'id': 'Q001', 'kind': 'current', 'note': '현재 의학: 다르다.', 'where': 'S1 p.2'}]
STAGES = [{'name': 'author', 'status': 'completed', 'attempt': 1}, {'name': 'fill', 'status': 'failed', 'error': 'RuntimeError: 끊겼다'},
          {'name': 'check', 'status': 'completed'}, {'name': 'choices', 'status': 'completed', 'attempt': 2}, {'name': 'review', 'status': 'completed', 'attempt': 1}]
result = {'brief': {'targets': []}, 'document': built['document'],
          'sourceAudit': {'input_issues': [], 'question_checks': {'reviews': []}, 'review': {'coverage': []}},
          'medical': v6.medical(REVIEWS, {x['id'] for x in QUESTIONS}), 'validation': {'pass': True, 'errors': [], 'warnings': []},
          'manifest': {'pipelineVersion': v6.POLICY, 'inputHash': packet['inputHash'], 'model': 'synthetic', 'medicalFinal': True, 'stages': STAGES,
                       'tiers': {'Essential': 1, 'Core': 1, 'Important': 1, 'Optional': 1},
                       'v6': {'questions': QUESTIONS, 'examItems': {}, 'marked': None, 'order': built['order'], 'skippedPrerequisites': [],
                              'authored': 4, 'filled': 0, 'cover': {}, 'choices': {'Q001': {}}, 'reviews': REVIEWS, 'medicalReviewed': True,
                              'markedParagraph': False}}}

# 등급을 올려 보낸 문서, 문항을 뺀 문서는 받지 않는다. 받은 문항으로 다시 조립한 것과 같아야 한다.
raised = copy.deepcopy(result)
next(x for x in raised['document']['bank_snapshot']['questions'] if x['question_id'] == 'Q003').update(tier='Essential', importance=5)
assert client.put(base + '/result', json=raised).status_code == 422
fewer = copy.deepcopy(result); fewer['manifest']['v6']['questions'] = QUESTIONS[:3]
assert client.put(base + '/result', json=fewer).status_code == 422
other = copy.deepcopy(result); other['manifest']['pipelineVersion'] = 'root-generation/5'
assert client.put(base + '/result', json=other).status_code == 422
with SessionLocal() as db:
    assert db.get(RootControl, ('test', 'demo')) is None and db.get(RootGeneration, job['id']).result_digest is None
print('PASS a result whose document is not the assembly of its questions is refused and nothing is published')

r = client.put(base + '/result', json=json.loads(json.dumps(result))); assert r.status_code == 200, r.text
assert r.json()['revision'] == packet['revision'] and client.put(base + '/result', json=json.loads(json.dumps(result))).json()['reused']
with SessionLocal() as db:
    control = db.get(RootControl, ('test', 'demo'))
    assert control.revision == packet['revision'] and control.enabled and control.allowed_users == []
print('PASS the v6 result is published')

report = client.get(URL).json()['generation']['report']
assert report['pipelineVersion'] == 'root-generation/6' and report['taskCount'] == 4
assert report['v6']['authored'] == 4 and report['v6']['choices'] == 1 and report['v6']['reviews'] == 1 and report['v6']['medicalReviewed'] is True
assert [s['name'] for s in report['v6']['stages'] if s['status'] == 'failed'] == ['fill'] and any('fill' in line for line in report['issues'])
assert [n['source'] for n in report['questionNotes']] == ['의학 검토'] and report['questionNotes'][0]['note'].startswith('[현재 의학과 다름]')
notes = extract(result)
assert [(n['source'], n['question_id']) for n in notes['notes']] == [('의학 검토', 'Q001')] and notes['issues'] == []
print('PASS the report names the skipped stage and the learner note carries its kind')

# 학생: 개념 지도가 없는 판이다. 지도 응답은 문항 지도를 싣고, 과제 순서는 선행 문항이 먼저다.
user('a')
overview = client.get(BASE); assert overview.status_code == 200, overview.text
assert overview.json()['conceptMap'] is False and overview.json()['questionProgress']['total'] == 4
data = client.post(BASE + '/map', json={'requestId': 'm1'}); assert data.status_code == 200, data.text
data = data.json()
assert data['conceptMap'] is False and [x['questionId'] for x in data['questionMap']] == built['order']
rows = {x['questionId']: x for x in data['questionMap']}
assert rows['Q002']['prerequisites'] == ['Q001'] and rows['Q002']['tier'] == 'Essential' and rows['Q001']['tier'] == 'Core'
assert built['order'].index('Q001') < built['order'].index('Q002') and rows['Q004']['format'] == 'list'
started = client.post(BASE + '/sessions', json={'requestId': 's1'}); assert started.status_code == 200, started.text
view = client.get('/api/root-learning/sessions/' + started.json()['sessionId']).json()
assert view['task']['question']['question_id'] == 'Q001' and view['count'] >= 3
print('PASS a learner studies the v6 revision: no concept map, the question map, prerequisites first')

# 「족보 빼고 출제」(docs/changes/2026-12-04-main-quiz-notes-only): 족보가 등록돼 있어도 올해 필기만 싣고, 게시 전 자료 대조도 같은 기준이다.
user('admin', True)
AGAIN = {**NEW, 'restart': True, 'replacePublished': True, 'resumeReason': '교수가 강의록을 바꿨다'}
assert client.post(URL, json={**AGAIN, 'requestId': 'v6-n0', 'notesOnly': True, 'pipeline': map_tree.PIPELINE3}).status_code == 422
r = client.post(URL, json={**AGAIN, 'requestId': 'v6-n1', 'notesOnly': True}); assert r.status_code == 200, r.text
only = r.json()['generation']
assert only['notesOnly'] is True and [s['id'] for s in only['sources']] == ['S1'] and only['id'] != job['id']
assert client.post(URL, json={**AGAIN, 'requestId': 'v6-n1'}).status_code == 409           # 같은 요청 ID에 다른 입력
with SessionLocal() as db:
    row = db.get(RootGeneration, only['id'])
    assert row.packet['notesOnly'] is True and [s['kind'] for s in row.packet['sources']] == ['notes_current']
    assert packet_hash(row.packet) == row.packet['inputHash']
    map_tree.require_server_packet(row.packet)
    assert [s['kind'] for s in routes.assets_now(db, 'test', 'demo')] == ['notes_current', 'jokbo']   # 족보 자산은 그대로 등록돼 있다
print('PASS a notes-only request carries this year\'s notes alone and leaves the jokbo registered')

base2 = '/api/admin/root-generation/' + only['id']
packet2 = client.get(base2 + '/input').json()['packet']
built2 = v6.assemble(subject=packet2['subject'], run_id=packet2['runId'], title=packet2['title'], revision=packet2['revision'], sources=SOURCES[:1],
                     scope='S1은 올해 필기(3쪽)다.', questions=QUESTIONS, items={}, exam_date=packet2.get('examDate'))
result2 = copy.deepcopy(result)
result2['document'] = built2['document']
result2['manifest'].update(inputHash=packet2['inputHash']); result2['manifest']['v6']['order'] = built2['order']
r = client.put(base2 + '/result', json=json.loads(json.dumps(result2))); assert r.status_code == 200, r.text
with SessionLocal() as db:
    assert db.get(RootControl, ('test', 'demo')).revision == packet2['revision']
    assert all(s['source_id'] != 'S2' for s in db.get(RootGeneration, only['id']).result['document'].get('sources', []))
print('PASS the notes-only result is published while the jokbo stays registered')
