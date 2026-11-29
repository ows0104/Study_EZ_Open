"""review-relations/3 through the /4 generator with a synthetic model (docs/changes/2026-11-29-points-never-dropped, PR-A).

A new run serves every question: a remark its item review leaves on the answer or the design is recorded (`flagged`),
not a gate. A question neither its review nor its coverage relations tie to a goal takes the goal its coverage
judgment looked at it for. The late supplement is not run."""
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots.automation import validate_result as consume
from tests.quizbank.test_map_relation_guard import LATE, LateModel
from tests.quizbank.test_root_generation_v4 import Model, run, tasks


class Remarked(Model):
    """Q1's design and Q2's answer stay doubted after every fix. This brief has no recall units, so the design
    judgment is not part of the assessment here; with recall units it is recorded the same way (the stored runs of
    2026-11 re-assembled by this rule: docs/changes/2026-11-29-points-never-dropped/measure.md 8)."""

    def __call__(self, stage, ctx, material, model):
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-review'):
            for r in value['reviews']:
                if r['question_id'] == 'Q1':
                    r.update(design='doubt', note='Two links in one stem', fix='Split')
                if r['question_id'] == 'Q2':
                    r.update(verdict='doubt', note='The slide gives another value', suggested_answer='Another value')
        return value, info


def test_a_new_run_names_review_relations_3():
    assert v4.PLACEMENT_RULE[v4.REVIEW_PLACEMENT3] == 'serve' and 'serve' in v4.REVIEW_RULES and 'serve' in v4.COVERAGE_RULES


def test_a_question_with_a_remark_left_on_it_is_still_a_task_and_is_recorded(tmp_path):
    p, model, result = run(tmp_path, Remarked())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['placement'] == {'policy': v4.REVIEW_PLACEMENT3}
    assert dict(tasks(result)) == {'Q1': 'D1', 'Q2': 'D1', 'Q003': 'D2'}
    assert meta['flagged'] == [{'question_id': 'Q2', 'answer': 'doubt', 'design': 'ok'}]
    assert meta['unplacedQuestions'] == []


def test_the_same_remarks_take_the_questions_off_the_map_under_review_relations_2(tmp_path):
    p, model, result = run(tmp_path, Remarked(), policy=v4.REVIEW_PLACEMENT2)
    assert consume(result, p) == result['document']
    assert dict(tasks(result)) == {'Q1': 'D1', 'Q003': 'D2'} and 'flagged' not in result['manifest']


def test_a_question_no_relation_ties_to_a_goal_takes_the_goal_it_was_judged_for(tmp_path):
    p, model, result = run(tmp_path, LateModel())
    assert consume(result, p) == result['document']
    assert not any(c in model.calls for c in LATE)
    assert dict(tasks(result))['Q2'] == 'D1'
    assert result['manifest']['coverageFallback'] == [{'question_id': 'Q2', 'direction_id': 'D1', 'by': 'goal'}]
    assert result['manifest']['unplacedQuestions'] == [] and result['manifest']['flagged'] == []


def test_a_clean_duplicate_is_kept_before_one_served_with_a_remark():
    bank = {'questions': [{'question_id': 'A', 'importance': 5}, {'question_id': 'B', 'importance': 3}]}
    rows = [{'direction_id': 'D1', 'status': 'covered', 'duplicates': [{'question_ids': ['A', 'B'], 'reason': 'Same recall'}]}]
    served = {'A': 'ok', 'B': 'ok'}
    assert [m['question_id'] for m in v4.merged_duplicates(rows, bank, served)] == ['B']
    assert [m['question_id'] for m in v4.merged_duplicates(rows, bank, served, clean={'B'})] == ['A']


class DoubtedMap(Model):
    """The map check does not support R1, the only relation of D1 (the goal Q1 and Q2 ask)."""

    def __call__(self, stage, ctx, material, model):
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-map-check'):
            for r in value['relation_checks']:
                if r['relation_id'] == 'R1':
                    r.update(status='conflict', reason='The endpoints are right, the condition is not')
        return value, info


def test_a_question_stands_on_a_relation_the_map_check_doubted_and_that_is_recorded(tmp_path):
    # the review is offered supported relations only, so it names none for Q1 and Q2
    p, model, result = run(tmp_path, DoubtedMap(relations={'Q1': [], 'Q2': [], 'Q003': [('R2', 'whole')]}))
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert dict(tasks(result)) == {'Q1': 'D1', 'Q2': 'D1', 'Q003': 'D2'} and meta['unplacedQuestions'] == []
    assert meta['uncheckedPlacements'] == [
        {'question_id': q, 'direction_id': 'D1', 'relations': [{'relation_id': 'R1', 'map_check': 'conflict'}]} for q in ('Q1', 'Q2')]



def test_a_question_judged_for_no_goal_takes_the_goal_of_the_question_before_it():
    """The last resort: nothing ties Q2 to the map, so it follows Q1 (the bank follows the slides). Q1's goal is asked
    whole, so the added mapping changes no goal's coverage."""
    brief = {'targets': [{'target_id': 'T1', 'directions': [{'direction_id': 'D1', 'relation_ids': ['R1']}]}], 'points': []}
    bank = {'questions': [{'question_id': q, 'question': q + '?', 'answer': 'a', 'point_ids': []} for q in ('Q1', 'Q2', 'Q3')]}
    review = {'coverage': [{'confirmed_direction_ids': ['D1'], 'partial_direction_ids': []}],
              'mappings': [{'question_id': 'Q1', 'direction_id': 'D1', 'tested_relation_ids': ['R1']}]}
    audit = {'assessment': {'assessment': {'question_reviews': [{'question_id': q, 'relations': []} for q in ('Q1', 'Q2', 'Q3')]}}}
    new, where, record = v4.last_resort(brief, bank, review, audit, [], {}, {'Q1': 'D1'}, gone={'Q3'})
    assert where == {'Q1': 'D1', 'Q2': 'D1'} and record == [{'question_id': 'Q2', 'direction_id': 'D1', 'by': 'neighbor'}]
    added = new['mappings'][-1]
    assert (added['question_id'], added['tested_relation_ids']) == ('Q2', ['R1']) and 'last resort (neighbor)' in added['reason']
    assert len(review['mappings']) == 1   # the compiled review is not changed in place
