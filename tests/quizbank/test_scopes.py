"""goal-scope/1 and add-scope/1 through the /4 generator (docs/changes/2026-11-29-points-never-dropped R3, R4).

An existence or a reverse goal is made only where a question that is Important or higher stands on it. The add stage
runs once and keeps a new question only when its own basis makes it Important or higher, or it was written for an
existence goal, a reverse goal or a marked page."""
import copy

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
