"""goal-scope/1 and add-scope/1 through the /4 generator (docs/changes/2026-11-29-points-never-dropped R3, R4).

An existence or a reverse goal is made only where a question that is Important or higher stands on it. The add stage
runs once and keeps a new question only when its own basis makes it Important or higher, or it was written for an
existence goal, a reverse goal or a marked page.

added-tier/1 (사용자 결정 2026-11-30, measure.md 11-2): a clinical or a structural reason lets an added question into the
bank and does not raise its tier.

exam-floor/1 (사용자 결정 2026-11-30, measure.md 11-5): an added question on a point that cites this year's professor's
exam enters the bank and is at least Important."""
import copy

import pytest

from studyez_contracts.bank import importance as imp
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots import presuppose as pre
from studyez_contracts.roots.automation import validate_result as consume
from tests.quizbank.test_presuppose import Presupposing
from tests.quizbank.test_root_generation_v4 import Model, basis, run

REF = [{'source_id': 'S1', 'pages': [], 'locator': 'synthetic paragraph'}]
LINK = {'a': 'A', 'b': 'C', 'link': 'A에게 C가 있다', 'recalled_by': [],
        'point': {'point': 'A가 가진 C', 'source_refs': REF}, 'reason': '발문이 A의 C를 전제로 준다'}
PROFILE = {'legend': '', 'emphasis_style': 'slide', 'reason': 'Synthetic'}


def test_an_existence_goal_is_made_only_for_a_wanted_question():
    bank = {'questions': [{'question_id': 'Q1'}, {'question_id': 'Q2'}]}
    judged = [{'rows': [{'question_id': 'Q1', 'presupposes': []}, {'question_id': 'Q2', 'presupposes': [copy.deepcopy(LINK)]}]}]
    doc = {'points': [{'point_id': 'P1'}]}
    _, records, made = pre.records(judged, bank, doc)
    assert [p['origin_question_id'] for p in made] == ['Q2'] and records[0]['point_id'] == 'P002'
    grown, records, made = pre.records(judged, bank, doc, wanted=lambda qid: qid == 'Q1')
    assert made == [] and grown == doc and records == [{'question_id': 'Q2', 'a': 'A', 'b': 'C', 'link': 'A에게 C가 있다',
                                                         'recalled_by': [], 'point_id': None}]


def test_the_link_an_optional_question_presupposes_gets_no_existence_goal(tmp_path):
    # Q2 has no importance basis (Optional); it gives A→C as known.
    p, model, result = run(tmp_path, Model(presupposes={'Q2': [copy.deepcopy(LINK)]}))
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['goalScope'] == {'policy': v4.GOAL_SCOPE}
    assert 'v4-supplement-normalize-presuppose' not in model.calls
    assert [(r['question_id'], r['point_id']) for r in meta['presuppositions']] == [('Q2', None)]


def test_the_link_a_raised_trunk_presupposes_gets_an_existence_goal(tmp_path):
    # Q2 has no basis of its own, but Q1 (Essential) gives as known the link Q2 asks: Q2 is raised to Q1's tier, and
    # the link Q2's own stem gives as known is one the same learners need.
    stands = {'a': 'A', 'b': 'B', 'link': 'A는 B다', 'recalled_by': ['Q2'], 'point': None, 'reason': 'Q2가 답으로 묻는다'}
    p, model, result = run(tmp_path, Presupposing(links={'Q1': [stands], 'Q2': [copy.deepcopy(LINK)]}))
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert 'v4-supplement-normalize-presuppose' in model.calls
    assert [(r['question_id'], bool(r['point_id'])) for r in meta['presuppositions']] == [('Q1', False), ('Q2', True)]


def test_what_an_add_stage_keeps():
    question = lambda qid, points: {'question_id': qid, 'point_ids': points, 'question': qid + '?', 'concept_id': 'C' + qid}   # noqa: E731
    value = {'questions': [question('Q010', ['P1']), question('Q011', ['P2']), question('Q012', ['P9'])],
             'question_importance': [{'question_id': 'Q010', 'importance_basis': basis('exam_forecast', '꼭 나온다')},
                                     {'question_id': 'Q011', 'importance_basis': []},
                                     {'question_id': 'Q012', 'importance_basis': []}],
             'concepts': [{'concept_id': 'CQ010'}, {'concept_id': 'CQ011'}], 'retrieval_plan': [{'concept_id': 'CQ010'}, {'concept_id': 'CQ011'}],
             'visual_stimuli': [{'question_id': 'Q011'}], 'source_conflicts': [], 'clinical_conflicts': []}
    keep, left = v4.added_to_keep(value, PROFILE, special_points={'P9'})
    assert keep == ['Q010', 'Q012']                      # its own basis; written for an existence/reverse/marked point
    assert [(r['question_id'], r['point_ids']) for r in left] == [('Q011', ['P2'])]
    part = v4.added_part(value, keep)
    assert [q['question_id'] for q in part['questions']] == ['Q010', 'Q012'] and part['visual_stimuli'] == []
    assert [c['concept_id'] for c in part['concepts']] == ['CQ010'] and [r['concept_id'] for r in part['retrieval_plan']] == ['CQ010']
    assert [r['question_id'] for r in part['question_importance']] == ['Q010', 'Q012']


class NoBasisAdd(Model):
    def __call__(self, stage, ctx, material, model):
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-add'):
            for row in value['question_importance']:
                row['importance_basis'] = []
        return value, info


def test_an_added_question_without_a_basis_does_not_enter_the_bank_and_the_add_stage_runs_once(tmp_path):
    p, model, result = run(tmp_path, NoBasisAdd())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['addScope'] == {'policy': v4.ADD_SCOPE} and meta['addRounds'] == 1
    assert [c for c in model.calls if c.startswith('v4-add')] == ['v4-add-0']
    (left,) = meta['skippedAdditions']
    assert left['stage'] == 'v4-add-0' and left['question_id'] == 'Q003'
    assert 'Q003' not in {q['question_id'] for q in result['document']['bank_snapshot']['questions']}


def test_an_added_question_with_a_basis_is_kept_and_no_second_round_runs(tmp_path):
    p, model, result = run(tmp_path)
    assert consume(result, p) == result['document']
    assert 'Q003' in {q['question_id'] for q in result['document']['bank_snapshot']['questions']}
    assert result['manifest']['skippedAdditions'] == [] and 'v4-add-1' not in model.calls


def tiers(table):
    return {q: r['tier'] for q, r in table['questions'].items()}


def test_a_reason_row_of_an_added_question_is_kept_and_does_not_weigh():
    found = {'Q1': basis('clinical'), 'Q2': basis('clinical'), 'Q3': basis('structural') + basis('slide_emphasis'), 'Q4': []}
    plain = imp.question_table(found, PROFILE, None, {}, {})
    assert plain['policy'] == imp.POLICY3 and 'reasonsOnly' not in plain
    assert tiers(plain) == {'Q1': 'Important', 'Q2': 'Important', 'Q3': 'Core', 'Q4': 'Optional'}
    table = imp.question_table(found, PROFILE, None, {}, {}, ['Q2', 'Q3', 'Q4'])
    assert table['policy'] == imp.POLICY4 and table['reasonsOnly'] == ['Q2', 'Q3', 'Q4']
    assert tiers(table) == {'Q1': 'Important', 'Q2': 'Optional', 'Q3': 'Important', 'Q4': 'Optional'}   # Q1 is not an added one
    assert table['questions']['Q2']['basis'] == found['Q2'] and table['questions']['Q2']['reasonKindsNotCounted'] == ['clinical']
    assert table['questions']['Q3']['reasonKindsNotCounted'] == ['structural']
    assert all('reasonKindsNotCounted' not in table['questions'][q] for q in ('Q1', 'Q4'))
    # the questions standing on it and a marked page raise it as they raise any question
    assert tiers(imp.question_table(found, PROFILE, None, {'Q2': ['Q3']}, None, ['Q2']))['Q2'] == 'Core'
    assert tiers(imp.question_table(found, PROFILE, ['Q2'], None, None, ['Q2']))['Q2'] == 'Core'
    with pytest.raises(imp.ImportanceError, match='reason-only'):
        imp.question_table(found, PROFILE, None, None, None, ['Q9'])


class ClinicalAdd(Model):
    def __call__(self, stage, ctx, material, model):
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-add'):
            for row in value['question_importance']:
                row['importance_basis'] = basis('clinical')
        return value, info


def test_an_added_question_with_only_a_clinical_reason_enters_the_bank_as_optional(tmp_path):
    p, model, result = run(tmp_path, ClinicalAdd())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['addedTier'] == {'policy': v4.ADDED_TIER} and meta['addedQuestions'] == ['Q003'] and meta['skippedAdditions'] == []
    (added,) = [q for q in result['document']['bank_snapshot']['questions'] if q['question_id'] == 'Q003']
    assert added['tier'] == 'Optional'
    table = meta['importanceProjection']['table']
    assert table['policy'] == imp.POLICY5 and table['reasonsOnly'] == ['Q003'] and table['examFloor'] == []
    assert table['questions']['Q003']['reasonKindsNotCounted'] == ['clinical']
    assert [r['kind'] for r in meta['questionImportance']['Q003']] == ['clinical']        # the reason is kept as written
    # the consumer assembles by the recorded list, and the list cannot name a question of the intake bank
    wrong = copy.deepcopy(result)
    wrong['manifest']['addedQuestions'] = []
    with pytest.raises(ValueError):
        consume(wrong, p)
    wrong['manifest']['addedQuestions'] = ['Q003', 'Q1']
    with pytest.raises(ValueError, match='intake question'):
        consume(wrong, p)


def test_an_added_question_keeps_the_tier_its_other_evidence_gives(tmp_path):
    p, model, result = run(tmp_path)                                        # the add stage cites a learning objective
    (added,) = [q for q in result['document']['bank_snapshot']['questions'] if q['question_id'] == 'Q003']
    assert added['tier'] == 'Core' and result['manifest']['addedQuestions'] == ['Q003']


def test_a_ledger_made_before_added_tier_counts_the_reason(tmp_path, monkeypatch):
    from quizbank import connection_generate_v4 as gen
    stages = gen.Stages

    class Before(stages):
        def __init__(self, *a, fresh=None, **kw):
            super().__init__(*a, fresh={k: v for k, v in (fresh or {}).items() if k != 'addedTier'}, **kw)
    monkeypatch.setattr(gen, 'Stages', Before)
    p, model, result = run(tmp_path, ClinicalAdd())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert 'addedTier' not in meta and 'addedQuestions' not in meta and meta['importanceProjection']['table']['policy'] == imp.POLICY3
    (added,) = [q for q in result['document']['bank_snapshot']['questions'] if q['question_id'] == 'Q003']
    assert added['tier'] == 'Important'


EXAM_TEXT = """## S2 physical PDF page 1
감염과 면역 | 류마티스 관절염
2025 | 이은봉 | 28번
같은 교수 기출 우선 | 원본 p.127
정답: 원본 표기 기준 | 우선순위: 올해 시간표 기준
RF에 대해 옳은 것은?

## S2 physical PDF page 2
감염과 면역 | 류마티스 관절염
2025 | 이은봉 | 28번
같은 교수 기출 우선 | 원본 p.127 | 계속

## S2 physical PDF page 3
감염과 면역 | 류마티스 관절염
2020 | 송영욱 | 10번
참고 기출 | 원본 p.132

## S2 physical PDF page 4
감염과 면역 | 류마티스 관절염
원본 정답표
"""


def test_the_exam_pages_of_this_years_professor_are_read_from_the_page_heads(tmp_path):
    assert v4.own_exam_pages(EXAM_TEXT) == [1, 2]                           # not the 참고 기출 page, not the answer sheet
    assert v4.own_exam_pages(EXAM_TEXT.replace('같은 교수 기출 우선', '참고 기출')) == []      # another professor's exam only
    # an exam PDF that is not in the common format: no page says whose it is, so all of them count
    assert v4.own_exam_pages('## S2 physical PDF page 1\n1. 옳은 것은?\n\n## S2 physical PDF page 2\n2. 틀린 것은?\n') == [1, 2]
    from quizbank import connection_generate_v4 as gen
    (tmp_path / 'S2.md').write_text(EXAM_TEXT, encoding='utf-8')
    (tmp_path / 'S1.md').write_text(EXAM_TEXT.replace('S2', 'S1'), encoding='utf-8')
    sources = [{'source_id': 'S1', 'kind': 'notes', 'page_count': 4}, {'source_id': 'S2', 'kind': 'exam', 'page_count': 4},
               {'source_id': 'S3', 'kind': 'exam', 'page_count': None}]
    assert gen.exam_pages(sources, tmp_path) == [{'source_id': 'S2', 'pages': [1, 2]}]


def test_points_that_cite_this_years_exam():
    point = lambda pid, *evidence: {'point_id': pid, 'evidence': [{'source_id': s, 'pages': pages, 'locator': loc} for s, pages, loc in evidence]}   # noqa: E731
    brief = {'sources': [{'source_id': 'S1', 'kind': 'notes'}, {'source_id': 'S2', 'kind': 'exam'}],
             'points': [point('P1', ('S1', [1], 'PDF 1쪽')),                                      # the notes' page 1, not the exam's
                        point('P2', ('S1', [4], 'PDF 4쪽'), ('S2', [2], '2025 이은봉 28번')),
                        point('P3', ('S2', [3], '강은하 2023년 15번')),                           # a 참고 page, whatever the words say
                        point('P4', ('S2', [1, 3], '이은봉 2025 28번; 송영욱 2020 10번(참고 기출)')),
                        point('P5', ('S2', [], '커피를 요산 증가 식품이 아닌 것으로 선택'))]}       # no page: not known to be this year's
    rows = [{'source_id': 'S2', 'pages': [1, 2]}]
    pages = v4.check_exam_pages(rows, brief)
    assert v4.exam_points(brief, pages) == ['P2', 'P4']
    bank = {'questions': [{'question_id': 'Q1', 'point_ids': ['P2']}, {'question_id': 'Q2', 'point_ids': ['P3', 'P4']},
                          {'question_id': 'Q3', 'point_ids': ['P1']}, {'question_id': 'Q4', 'point_ids': ['P3']}]}
    assert v4.exam_floor_questions(brief, bank, ['Q4', 'Q3', 'Q2'], pages) == ['Q2']              # Q1 is not an added one
    assert v4.exam_floor_questions(brief, bank, ['Q1', 'Q2'], {}) == []
    for wrong in ([{'source_id': 'S1', 'pages': [1]}], [{'source_id': 'S2', 'pages': [2, 1]}], [{'source_id': 'S2', 'pages': [0]}],
                  [{'source_id': 'S2', 'pages': [1]}, {'source_id': 'S2', 'pages': [2]}], [{'source_id': 'S2'}], None):
        with pytest.raises(ValueError, match='exam-floor'):
            v4.check_exam_pages(wrong, brief)


def test_an_added_question_on_an_exam_point_is_at_least_important():
    found = {'Q1': [], 'Q2': [], 'Q3': basis('clinical'), 'Q4': basis('slide_emphasis') + basis('learning_objective'),
             'Q5': basis('exam_exclusion', '안 낸다')}
    table = imp.question_table(found, PROFILE, None, {}, {}, ['Q2', 'Q3', 'Q4', 'Q5'], ['Q2', 'Q3', 'Q4', 'Q5'])
    assert table['policy'] == imp.POLICY5 and table['examFloor'] == ['Q2', 'Q3', 'Q4', 'Q5']
    assert tiers(table) == {'Q1': 'Optional', 'Q2': 'Important', 'Q3': 'Important', 'Q4': 'Core', 'Q5': 'Optional'}
    rows = table['questions']
    assert [rows[q]['rule'] for q in ('Q2', 'Q3', 'Q4', 'Q5')] == ['exam_point', 'exam_point', 'sum', 'exclusion']
    assert rows['Q2']['score'] == 0 and rows['Q3']['reasonKindsNotCounted'] == ['clinical']      # the citation adds no score
    # the question standing on it still raises it, and it raises the question it stands on
    assert tiers(imp.question_table(found, PROFILE, None, {'Q2': ['Q4']}, None, ['Q2'], ['Q2']))['Q2'] == 'Core'
    assert tiers(imp.question_table(found, PROFILE, None, {'Q1': ['Q2']}, None, ['Q2'], ['Q2']))['Q1'] == 'Important'
    assert imp.question_table(found, PROFILE, None, None, None, ['Q2'], [])['policy'] == imp.POLICY5
    for wrong in (['Q1'], ['Q2', 'Q2']):
        with pytest.raises(imp.ImportanceError, match='exam-floor'):
            imp.question_table(found, PROFILE, None, None, None, ['Q2'], wrong)
    with pytest.raises(imp.ImportanceError, match='exam-floor'):
        imp.question_table(found, PROFILE, None, {}, None, None, [])


def test_an_added_question_without_a_basis_on_an_exam_point_enters_the_bank_as_important(tmp_path, monkeypatch):
    monkeypatch.setattr(v4, 'exam_points', lambda brief, pages: ['P1'])   # the lecture's only point cites this year's exam
    p, model, result = run(tmp_path, NoBasisAdd())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['examFloor'] == {'policy': v4.EXAM_FLOOR, 'pages': []}      # the synthetic lecture has no exam PDF
    assert meta['skippedAdditions'] == [] and meta['addedQuestions'] == ['Q003']
    (added,) = [q for q in result['document']['bank_snapshot']['questions'] if q['question_id'] == 'Q003']
    assert added['point_ids'] == ['P1'] and added['tier'] == 'Important' and meta['questionImportance']['Q003'] == []
    table = meta['importanceProjection']['table']
    assert table['policy'] == imp.POLICY5 and table['examFloor'] == ['Q003'] and table['questions']['Q003']['rule'] == 'exam_point'
    assert meta['importanceWarnings']['examPointFloor'] == ['Q003']
    assert tiers(table)['Q2'] == 'Optional'                             # an intake question without a basis is not raised
    # the consumer assembles by the recorded policy
    wrong = copy.deepcopy(result)
    del wrong['manifest']['examFloor']
    with pytest.raises(ValueError):
        consume(wrong, p)
    for value in ({'policy': 'exam-floor/9', 'pages': []}, {'policy': v4.EXAM_FLOOR},
                  {'policy': v4.EXAM_FLOOR, 'pages': [{'source_id': 'S1', 'pages': [1]}]}):    # S1 is the notes
        wrong['manifest']['examFloor'] = value
        with pytest.raises(ValueError, match='exam-floor'):
            consume(wrong, p)


def test_a_ledger_made_before_the_exam_floor_leaves_the_question_out(tmp_path, monkeypatch):
    from quizbank import connection_generate_v4 as gen
    stages = gen.Stages

    class Before(stages):
        def __init__(self, *a, fresh=None, **kw):
            super().__init__(*a, fresh={k: v for k, v in (fresh or {}).items() if k != 'examFloor'}, **kw)
    monkeypatch.setattr(gen, 'Stages', Before)
    monkeypatch.setattr(v4, 'exam_points', lambda brief, pages: ['P1'])
    p, model, result = run(tmp_path, NoBasisAdd())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert 'examFloor' not in meta and meta['importanceProjection']['table']['policy'] == imp.POLICY4
    assert [r['question_id'] for r in meta['skippedAdditions']] == ['Q003']


def test_a_prerequisite_that_would_be_merged_away_is_moved_to_the_question_kept_for_it():
    """R6-3: Q2 repeats Q1 (a duplicate group on D1) and Q3 waits for Q2: Q3 now waits for Q1, the one kept."""
    bank = {'questions': [{'question_id': 'Q1', 'importance': 4, 'prerequisites': []},
                          {'question_id': 'Q2', 'importance': 3, 'prerequisites': []},
                          {'question_id': 'Q3', 'importance': 3, 'prerequisites': ['Q2']}]}
    rows = [{'direction_id': 'D1', 'status': 'covered', 'duplicates': [{'question_ids': ['Q1', 'Q2'], 'reason': 'Same recall'}]}]
    moves = v4.prerequisite_moves(bank, rows)
    assert moves == [{'from': 'Q2', 'to': 'Q1'}]
    moved = v4.move_prerequisites(bank, moves)
    assert [q['prerequisites'] for q in moved['questions']] == [[], [], ['Q1']] and bank['questions'][2]['prerequisites'] == ['Q2']
    # a move that would make a question wait for itself is left out: Q1 (the kept one) already waits for Q3
    bank['questions'][0]['prerequisites'] = ['Q3']
    assert v4.prerequisite_moves(bank, rows) == []
    # nobody waits for the duplicate: nothing to move
    bank['questions'][0]['prerequisites'], bank['questions'][2]['prerequisites'] = [], []
    assert v4.prerequisite_moves(bank, rows) == []


def test_a_new_run_records_its_prerequisite_moves(tmp_path):
    p, model, result = run(tmp_path)
    assert consume(result, p) == result['document'] and result['manifest']['prerequisiteMoves'] == []
