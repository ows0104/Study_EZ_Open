"""review-relations/2 through the /4 generator with a synthetic model (docs/changes/2026-11-14-map-relation-guard).

B, C and D are the rules of a review-relations/2 ledger; a new run is review-relations/3 (test_serve_placement).

A: a map goal with no content relation of its own goes to the brief fix, and the run stops if it stays so.
B: a question its item review ties to no goal is placed by the relations its coverage evidence names.
C: one still off the map goes to the supplement once more after the review.
D: an ok question still off the map is reported (readiness, manifest, admin report); the run goes on."""
import copy
import json

import pytest

from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots.automation import validate_result as consume
from tests.quizbank.test_root_generation_v4 import Model, NoRelationModel, run, tasks

NO_REVIEW_RELATION = {'Q1': [('R1', 'whole')], 'Q2': [], 'Q003': [('R2', 'whole')]}
LATE = ('v4-supplement-late', 'v4-supplement-normalize-late')


class LateModel(NoRelationModel):
    """Neither Q2's review nor its D1 coverage row names a relation: only the late supplement can place it."""

    def __init__(self, keep_off=False):
        super().__init__(relations=NO_REVIEW_RELATION)
        self.keep_off = keep_off   # D: the new goal's coverage judgment does not find Q2 there either

    def __call__(self, stage, ctx, material, model):
        if stage in LATE:
            self.inputs[stage] = copy.deepcopy(ctx)
            self.calls.append(stage)
            value, info = super().__call__(stage[:-len('-late')], ctx, material, model)
            self.calls.pop()
            return value, info
        value, info = super().__call__(stage, ctx, material, model)
        if self.keep_off and stage == 'v4-coverage-supplement-late':
            for row in value['rows']:
                row.update(evidence=[], status='missing')
        return value, info


class HierarchyModel(Model):
    """normalize writes R2 as a hierarchy edge, so D2 has no content relation; the brief fix restores it or not."""

    def __init__(self, repair=True):
        super().__init__()
        self.repair = repair

    def __call__(self, stage, ctx, material, model):
        value, info = super().__call__(stage, ctx, material, model) if stage != 'v4-brief-fix' else (None, {})
        if stage == 'normalize':
            next(r for r in value['relations'] if r['relation_id'] == 'R2')['kind'] = 'classification'
        if stage == 'v4-brief-fix':
            self.calls.append(stage)
            self.inputs[stage] = ctx
            fixed = copy.deepcopy(ctx['brief'])
            fixed['provenance']['independent_points'] = 'derived'
            if self.repair:
                next(r for r in fixed['relations'] if r['relation_id'] == 'R2')['kind'] = 'association'
            else:
                fixed['provenance']['notes'] = 'Synthetic: relations left as they were'
            return {'brief': fixed, 'map_change_reason': 'Synthetic map fix'}, {}
        return value, info


def test_a_new_run_names_review_relations_2():
    assert v4.REVIEW_PLACEMENT2 == 'review-relations/2' and 'review-coverage' in v4.PLACEMENTS


def test_b_a_question_its_review_ties_to_nothing_is_placed_by_its_coverage_evidence(tmp_path):
    p, model, result = run(tmp_path, Model(relations=NO_REVIEW_RELATION), policy=v4.REVIEW_PLACEMENT2)
    assert consume(result, p) == result['document']
    assert result['manifest']['placement'] == {'policy': v4.REVIEW_PLACEMENT2}
    assert dict(tasks(result))['Q2'] == 'D1'
    assert result['manifest']['coverageFallback'] == [{'question_id': 'Q2', 'direction_id': 'D1'}]
    assert result['manifest']['unplacedQuestions'] == [] and not any(c in model.calls for c in LATE)


def test_c_a_question_off_the_map_after_the_review_gets_a_late_supplement_goal(tmp_path):
    p, model, result = run(tmp_path, LateModel(), policy=v4.REVIEW_PLACEMENT2)
    assert consume(result, p) == result['document']
    assert 'v4-supplement' not in model.calls and [c for c in model.calls if c in LATE] == list(LATE)
    assert [(d['question_id'], d['decision']) for d in result['manifest']['supplement']] == [('Q2', 'point')]
    placed = dict(tasks(result))
    assert placed['Q2'].startswith('DQ')
    assert result['manifest']['coverageFallback'] == [{'question_id': 'Q2', 'direction_id': placed['Q2']}]
    assert result['manifest']['unplacedQuestions'] == []


def test_c_the_late_supplement_sees_no_existing_point(tmp_path):
    """2026-11-15 (unplaced-replace): a question no goal took after its review cannot be placed as a duplicate of an
    existing point, so the late round is not offered one."""
    p, model, result = run(tmp_path, LateModel(), policy=v4.REVIEW_PLACEMENT2)
    assert model.inputs['v4-supplement-late']['points'] == []
    assert [q['question_id'] for q in model.inputs['v4-supplement-late']['questions']] == ['Q2']


class DuplicateLateModel(LateModel):
    def __call__(self, stage, ctx, material, model):
        if stage == 'v4-supplement-late':
            self.calls.append(stage)
            return {'rows': [{'question_id': q['question_id'], 'decision': 'duplicate_of', 'duplicate_of': 'P1', 'point': None,
                              'reason': 'Same as P1'} for q in ctx['questions']]}, {}
        return super().__call__(stage, ctx, material, model)


def test_c_a_late_duplicate_of_answer_is_refused(tmp_path):
    with pytest.raises(ValueError, match='late supplement: input.points is empty'):
        run(tmp_path, DuplicateLateModel(), policy=v4.REVIEW_PLACEMENT2)


class OutOfScopeLateModel(LateModel):
    def __call__(self, stage, ctx, material, model):
        if stage == 'v4-supplement-late':
            self.calls.append(stage)
            return {'rows': [{'question_id': q['question_id'], 'decision': 'out_of_scope', 'point': None, 'duplicate_of': None,
                              'reason': 'Past exam only'} for q in ctx['questions']]}, {}
        return super().__call__(stage, ctx, material, model)


def test_c_a_question_the_late_round_puts_out_of_scope_leaves_the_coverage_rows_too(tmp_path):
    """261125_06 (암면역) Q064: the D1 coverage row named the question as evidence without a relation, the late
    supplement put it out of scope, and the assembly stopped on "coverage names a missing question"."""
    p, model, result = run(tmp_path, OutOfScopeLateModel(), policy=v4.REVIEW_PLACEMENT2)
    assert consume(result, p) == result['document']
    assert 'v4-supplement-late' in model.calls and 'medical-0' in model.calls
    assert [r['question_id'] for r in result['manifest']['offGoalQuestions']] == ['Q2']
    assert 'Q2' not in {q['question_id'] for q in result['document']['bank_snapshot']['questions']}
    assert 'Q2' not in dict(tasks(result))


def test_d_an_ok_question_left_off_the_map_is_reported_and_the_run_goes_on(tmp_path):
    """사용자 결정 2026-11-14 「멈추지 말고 보고」: the run is published; the question is listed with its reason."""
    p, model, result = run(tmp_path, LateModel(keep_off=True), policy=v4.REVIEW_PLACEMENT2)
    assert consume(result, p) == result['document']
    assert 'medical-0' in model.calls and 'Q2' not in dict(tasks(result))
    assert [u['question_id'] for u in result['manifest']['unplacedQuestions']] == ['Q2']
    ready = json.loads((tmp_path / 'out' / 'readiness.json').read_text(encoding='utf-8'))
    assert [u['question_id'] for u in ready['unplacedQuestions']] == ['Q2']


def test_a_a_goal_without_a_content_relation_goes_to_the_brief_fix(tmp_path):
    p, model, result = run(tmp_path, HierarchyModel())
    assert consume(result, p) == result['document']
    assert any(e.startswith('D2: 계층(classification) 관계만 있다') for e in model.inputs['v4-brief-fix']['errors'])
    assert v4.relation_findings(result['brief']) == []


def test_a_a_map_still_without_content_relations_stops_before_the_coverage_judgment(tmp_path):
    model = HierarchyModel(repair=False)
    with pytest.raises(ValueError, match='지도 관계 검사'):
        run(tmp_path, model)
    assert 'v4-brief-fix' in model.calls and not any(c.startswith('v4-coverage') for c in model.calls)
