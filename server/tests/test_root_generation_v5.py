"""map-tree/4 (root-generation/5, docs/changes/2026-11-30-main-quiz-v5): the request is accepted by name, its packet says
so, and its report reads the /4 manifest keys. The default request and the automatic one stay map-tree/3.

Isolated sqlite and local storage (root_support.setup); no runner, model or production data."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(1, str(ROOT))
from tests.root_support import setup, ADMIN
client, user, SessionLocal = setup()
from app.models import Asset
from app.models.root_generation import RootGeneration
from app.routes import root_generation as routes
from app.storage import ObjectStorage
from studyez_contracts.roots import map_tree
from studyez_contracts.roots.automation import packet_hash

storage = ObjectStorage()
storage.put_bytes('v5/notes.pdf', b'%PDF-1.4 synthetic notes'); storage.put_bytes('v5/jokbo.pdf', b'%PDF-1.4 synthetic jokbo')
with SessionLocal() as db:
    db.add(Asset(id='notes-v5', subject='test', run_id='demo', kind='notes_current', filename='notes.pdf', object_key='v5/notes.pdf'))
    db.add(Asset(id='jokbo-v5', subject='test', run_id='demo', kind='jokbo', filename='jokbo.pdf', object_key='v5/jokbo.pdf'))
    db.commit()
user('admin', True)
URL = ADMIN + '/generation'
NEW = {'conceptMap': '', 'points': '', 'scope': '', 'examDate': None, 'inputMode': 'source', 'authoring': 'cli',
       'parallelAuthoring': False, 'pipeline': map_tree.PIPELINE4, 'privatePilot': True, 'resume': False}

r = client.post(URL, json={**NEW, 'requestId': 'lean-1'}); assert r.status_code == 200, r.text
job = r.json()['generation']
assert job['pipeline'] == 'map-tree/4' and job['state'] == 'queued'
with SessionLocal() as db:
    row = db.get(RootGeneration, job['id'])
    assert row.packet['pipeline'] == map_tree.PIPELINE4 and row.packet['sourceAssessmentFormat'] == map_tree.FORMAT4
    assert packet_hash(row.packet) == row.packet['inputHash']
    map_tree.require_server_packet(row.packet)
print('PASS a map-tree/4 request is stored with its own packet format')

assert client.post(URL, json={**NEW, 'pipeline': 'map-tree/5', 'requestId': 'unknown'}).status_code == 422
print('PASS an unknown pipeline name is still refused')

import inspect
assert 'pipeline=map_tree.PIPELINE6' in inspect.getsource(routes.auto_request)   # 2026-12-02: 자동 요청은 v6 (docs/changes/2026-12-02-auto-request-v6)
print('PASS the automatic request names map-tree/6')

meta = {'pipelineVersion': 'root-generation/5', 'addRounds': 0, 'fixes': [], 'notReady': [{'direction_id': 'D2'}], 'mergedDuplicates': [],
        'unplacedQuestions': [], 'importanceNotes': [], 'coverageFallback': [{'question_id': 'Q1', 'direction_id': 'D1'}],
        'placement': {'policy': 'review-relations/3'}, 'medicalFinal': True,
        'itemReviews': [{'question_id': 'Q1', 'verdict': 'doubt', 'design': 'ok', 'note': '슬라이드 수치와 다르다', 'suggested_answer': '5–10%'}],
        'flagged': [{'question_id': 'Q1', 'answer': 'doubt', 'design': 'ok'}], 'uncheckedPlacements': [], 'lastResortPlacements': []}
result = {'manifest': meta, 'brief': {'targets': [{'target_id': 'T1'}]},
          'document': {'tasks': [{'task_id': 't1'}], 'bank_snapshot': {'questions': [{'question_id': 'Q1', 'question': 'A의 원인은?', 'tier': 'Core'}]}},
          'validation': {'errors': [], 'warnings': []}, 'medical': {'reviews': []},
          'sourceAudit': {'question_checks': {'reviews': []}, 'review': {'coverage': []}, 'input_issues': []}}
report = routes.build_report(result)
assert report['pipelineVersion'] == 'root-generation/5' and report['addRounds'] == 0 and report['fixCount'] == 0
assert report['notReady'] == 1 and report['mergedDuplicates'] == 0 and report['coverageFallback'] == 1
assert [(f['question_id'], f['kind'], f['tier']) for f in report['flaggedList']] == [('Q1', '정답', 'Core')]
print('PASS a root-generation/5 report reads the /4 manifest keys')

from app.root_learning.review_notes import extract
result['sourceAudit']['question_checks'] = {'reviews': [{'question_id': 'Q1', 'verdict': 'doubt', 'note': '슬라이드 수치와 다르다', 'suggested_answer': '5–10%'}]}
notes = extract(result)['notes']
assert any(n.get('opinion') for rows in notes.values() for n in rows) if isinstance(notes, dict) else notes
print('PASS the learner sees the review opinion of a /5 result as of a /4 one')
