"""관리자 「생성·검수 결과」: review-relations/2 판은 지도에 못 붙은 문항을 개수만이 아니라 목록으로 보인다
(docs/changes/2026-11-14-map-relation-guard, D 「멈추지 말고 보고」)."""
from tests.root_support import setup
setup()
from app.routes.root_generation import build_report


def result(extra):
    meta = {'pipelineVersion': 'root-generation/4', 'addRounds': 1, 'fixes': [], 'notReady': [], 'mergedDuplicates': [],
            'unplacedQuestions': [{'question_id': 'Q2', 'reason': 'no-relation: 문항 검토가 이 문항이 묻는 지도 관계를 적지 않았다'}],
            'importanceNotes': [], **extra}
    return {'manifest': meta, 'brief': {'targets': [{'target_id': 'T1'}]},
            'document': {'tasks': [{'task_id': 't1'}], 'bank_snapshot': {'questions': [{'question_id': 'Q2', 'question': 'A의 원인은?'}]}},
            'validation': {'errors': [], 'warnings': []}, 'medical': {'reviews': []},
            'sourceAudit': {'question_checks': {'reviews': []}, 'review': {'coverage': []}}}


report = build_report(result({'coverageFallback': [{'question_id': 'Q1', 'direction_id': 'D1'}]}))
assert report['coverageFallback'] == 1 and report['unplacedQuestions'] == 1
assert report['unplacedList'] == [{'question_id': 'Q2', 'reason': 'no-relation: 문항 검토가 이 문항이 묻는 지도 관계를 적지 않았다',
                                   'question': 'A의 원인은?'}]
print('PASS review-relations/2 report lists the questions left off the map with reason and text')

old = build_report(result({}))
assert 'coverageFallback' not in old and 'unplacedList' not in old and old['unplacedQuestions'] == 1
print('PASS a review-relations/1 report keeps its old fields')

# review-relations/3 (docs/changes/2026-11-29-points-never-dropped): questions served with a review remark are listed,
# and only the remark on the answer reaches the learner.
reviews = [{'question_id': 'Q2', 'verdict': 'ok', 'design': 'doubt', 'note': '두 연결을 한 발문에 묶었다', 'suggested_answer': ''},
           {'question_id': 'Q3', 'verdict': 'doubt', 'design': 'ok', 'note': '슬라이드 수치와 다르다', 'suggested_answer': '5–10%'}]
served = result({'coverageFallback': [], 'placement': {'policy': 'review-relations/3'}, 'itemReviews': reviews, 'medicalFinal': True,
                 'flagged': [{'question_id': 'Q2', 'answer': 'ok', 'design': 'doubt'}, {'question_id': 'Q3', 'answer': 'doubt', 'design': 'ok'}],
                 'uncheckedPlacements': [{'question_id': 'Q2', 'direction_id': 'D1', 'relations': []}]})
served['document']['bank_snapshot']['questions'][0]['tier'] = 'Core'
report = build_report(served)
assert [(f['question_id'], f['kind'], f['tier']) for f in report['flaggedList']] == [('Q2', '모양', 'Core'), ('Q3', '정답', '')]
assert report['flaggedList'][0]['note'] == '두 연결을 한 발문에 묶었다' and report['uncheckedPlacements'] == 1
print('PASS a review-relations/3 report lists the questions served with a remark')

from app.root_learning.review_notes import extract
served['sourceAudit'].update(input_issues=[], question_checks={'reviews': [
    {'question_id': 'Q2', 'verdict': 'doubt', 'note': '; 문항 설계: 두 연결', 'suggested_answer': ''},
    {'question_id': 'Q3', 'verdict': 'doubt', 'note': '슬라이드 수치와 다르다', 'suggested_answer': '5–10%'}]})
notes = extract(served)['notes']
assert notes == [{'source': '원본 대조', 'question_id': 'Q3', 'verdict': 'doubt', 'note': '슬라이드 수치와 다르다',
                  'suggested_answer': '5–10%', 'opinion': True}]
print('PASS only the remark on the answer reaches the learner, as an opinion; a design remark does not')
served['manifest']['placement'] = {'policy': 'review-relations/2'}
assert [n['question_id'] for n in extract(served)['notes']] == ['Q2', 'Q3'] and 'opinion' not in extract(served)['notes'][0]
print('PASS an earlier revision keeps its notes as they were')

# PR-B: what the scoped stages did not do is listed for the admin.
scoped = result({'coverageFallback': [], 'placement': {'policy': 'review-relations/3'}, 'itemReviews': [], 'flagged': [],
                 'splits': [{'question_id': 'Q2', 'parts': ['Q2', 'Q010']}],
                 'skippedAdditions': [{'stage': 'v4-add-0', 'question_id': 'Q011', 'point_ids': ['P1'], 'question': 'B의 세부는?',
                                       'reason': '중요도 근거가 없거나 약해 Optional'}],
                 'fixRefusals': [{'question_id': 'Q2', 'stage': 'v4-fix-0-0', 'reason': '발문만 고칠 문항의 정답·형식이 바뀌었다'}]})
report = build_report(scoped)
assert report['splits'] == [{'question_id': 'Q2', 'parts': ['Q2', 'Q010']}] and report['lastResortPlacements'] == 0
assert report['skippedAdditions'][0]['question'] == 'B의 세부는?' and report['fixRefusals'][0]['question_id'] == 'Q2'
print('PASS a report lists the split questions, the additions left out and the fixes not kept')
assert 'reasonAdditions' not in report

# added-tier/1: added questions that entered the bank on a clinical or a structural reason, which did not raise their tier.
table = {'questions': {'Q2': {'tier': 'Optional', 'reasonKindsNotCounted': ['clinical']}, 'Q9': {'tier': 'Core'}}}
graded = result({'coverageFallback': [], 'addedTier': {'policy': 'added-tier/1'}, 'addedQuestions': ['Q2'],
                 'importanceProjection': {'table': table}})
graded['document']['bank_snapshot']['questions'][0]['tier'] = 'Optional'
assert build_report(graded)['reasonAdditions'] == [{'question_id': 'Q2', 'tier': 'Optional', 'question': 'A의 원인은?'}]
print('PASS a report lists the added questions whose clinical or structural reason was not counted')
assert 'examPointAdditions' not in build_report(graded)

# exam-floor/1: added questions kept at Important because their point cites this year's professor's exam.
table = {'questions': {'Q2': {'tier': 'Important', 'rule': 'exam_point'}, 'Q9': {'tier': 'Core', 'rule': 'sum'}}}
floored = result({'coverageFallback': [], 'addedTier': {'policy': 'added-tier/1'}, 'addedQuestions': ['Q2'],
                  'examFloor': {'policy': 'exam-floor/1'}, 'importanceProjection': {'table': table}})
assert build_report(floored)['examPointAdditions'] == [{'question_id': 'Q2', 'question': 'A의 원인은?'}]
print('PASS a report lists the added questions the exam floor raised')
