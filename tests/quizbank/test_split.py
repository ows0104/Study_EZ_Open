"""split/1 through the /4 generator with a synthetic model (docs/changes/2026-11-29-points-never-dropped R6-2).

A question whose design remark asks for a split does not go to the fix stage (which can only replace it under its own
id); after the review batches its own stage splits it into questions that together ask exactly its answer units."""
import copy

import pytest

from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots.automation import validate_result as consume
from tests.quizbank.test_root_generation_v4 import Model, authored, run, tasks


def halves(question, new_id, units=None):
    """Two questions that share the original's answer units (the first keeps the id)."""
    first, second = authored(question), authored(question)
    whole = list(question['answer_units'])
    left, right = units or (whole[:1], whole[1:])
    first.update(question=question['question'] + ' (첫 연결)', answer_units=left, answer='; '.join(map(str, left)))
    second.update(question_id=new_id, question=question['question'] + ' (둘째 연결)', answer_units=right,
                  answer='; '.join(map(str, right)))
    return [first, second]


class Splitting(Model):
    """Q1's design remark asks for a split; the split stage answers with `parts(question, new_id)`."""
    fix_kinds = {'Q1': 'split'}

    def __init__(self, parts=halves, **kw):
        super().__init__(**kw)
        self.parts = parts

    def __call__(self, stage, ctx, material, model):
        if stage.startswith('v4-split'):
            self.calls.append(stage)
            self.inputs[stage] = copy.deepcopy(ctx)
            ids = list(ctx['allowed_question_ids'])
            return {'splits': [{'question_id': q['question_id'], 'questions': self.parts(q, ids.pop(0)), 'reason': 'Synthetic split'}
                               for q in ctx['questions']]}, {}
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-review'):
            for r in value['reviews']:
                if r['question_id'] == 'Q1' and stage.endswith('-0'):
                    r.update(design='doubt', note='Two links in one stem', fix='Split', fix_kind='split')
        return value, info


@pytest.fixture
def two_units(monkeypatch):
    """Q1 of the fixture bank with two answer units, so that there is something to split."""
    from tests.quizbank import test_root_generation_v4 as t4
    original = t4.packet

    def packet(path):
        p = original(path)
        q = next(q for q in p['intakeBank']['bank']['questions'] if q['question_id'] == 'Q1')
        q.update(format='list', answer_units=['alpha', 'beta'], answer='alpha; beta')
        p['inputHash'] = t4.packet_hash(p)
        return p
    monkeypatch.setattr(t4, 'packet', packet)


def test_the_split_output_must_carry_exactly_the_original_answer_units():
    q = {'question_id': 'Q1', 'format': 'list', 'answer_units': ['alpha', 'beta'], 'question': 'x'}
    part = lambda units, **kw: {**q, 'answer_units': units, **kw}   # noqa: E731
    assert v4.split_problem(q, [part(['alpha']), part(['beta'])]) is None
    assert '답 단위' in v4.split_problem(q, [part(['alpha']), part(['gamma'])])
    assert '답 단위' in v4.split_problem(q, [part(['alpha'])])
    assert '고르기' in v4.split_problem(q, [part(['alpha'], format='mcq'), part(['beta'])])


def test_check_split_wants_one_row_per_target_the_original_id_first_and_allowed_new_ids():
    q = {'question_id': 'Q1', 'format': 'list', 'answer_units': ['alpha', 'beta'], 'question': 'x', 'answer': 'alpha; beta'}
    ctx = {'questions': [q], 'allowed_question_ids': ['Q010']}
    row = lambda parts: {'splits': [{'question_id': 'Q1', 'questions': parts, 'reason': 'r'}]}   # noqa: E731
    good = [{**q, 'answer_units': ['alpha']}, {**q, 'question_id': 'Q010', 'answer_units': ['beta']}]
    for bad, message in ((row([good[1], good[0]]), 'first under the original id'),
                         (row([good[0], {**good[1], 'question_id': 'Q999'}]), 'new id that is not allowed'),
                         ({'splits': []}, 'one row per target')):
        with pytest.raises(ValueError, match=message):
            _shape_free(bad, ctx)


def _shape_free(value, ctx):
    """check_split without the JSON-schema shape of a full authored question (these rows are minimal)."""
    from unittest import mock
    with mock.patch.object(v4, 'validate_shape', lambda *a, **k: None):
        return v4.check_split(value, ctx)


def test_a_new_run_asks_the_review_for_the_kind_of_change_and_fixes_as_before_when_none_is_a_split(tmp_path):
    p, model, result = run(tmp_path)
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['fixKind'] == {'policy': v4.FIX_KIND} and meta['split'] == {'policy': v4.SPLIT} and meta['splits'] == []
    assert model.inputs['v4-review-0-0']['fix_kinds'] is True
    assert 'v4-fix-0-0' in model.calls and not any(c.startswith('v4-split') for c in model.calls)
    assert all('fix_kind' in r for r in meta['itemReviews'])


def test_a_question_asked_to_be_split_becomes_questions_that_share_its_answer_units(tmp_path, two_units):
    p, model, result = run(tmp_path, Splitting())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert 'v4-split-0' in model.calls and 'v4-review-split-1' in model.calls
    assert [q['question_id'] for q in model.inputs['v4-split-0']['questions']] == ['Q1']
    assert 'Q1' not in [q['question_id'] for q in model.inputs.get('v4-fix-0-0', {}).get('questions', [])]
    (split,) = meta['splits']
    new = split['parts'][1]
    assert split == {'question_id': 'Q1', 'parts': ['Q1', new]}
    bank = {q['question_id']: q for q in result['document']['bank_snapshot']['questions']}
    assert bank['Q1']['answer_units'] == ['alpha'] and bank[new]['answer_units'] == ['beta']
    assert bank[new]['prerequisites'] == ['Q1'] and bank[new]['point_ids'] == bank['Q1']['point_ids']
    order = [q['question_id'] for q in result['document']['bank_snapshot']['questions']]
    assert order.index(new) == order.index('Q1') + 1                       # the part follows the original in the bank
    assert meta['questionImportance'][new] == meta['questionImportance']['Q1']
    placed = dict(tasks(result))
    assert 'Q1' in placed and new in placed
    assert {'question_id': 'Q1', 'attempt': 1, 'stage': 'v4-split-0', 'reverted': False} in meta['fixes']


def test_a_split_that_loses_an_answer_unit_is_refused(tmp_path, two_units):
    lossy = lambda q, new_id: halves(q, new_id, units=(['alpha'], ['gamma']))   # noqa: E731
    with pytest.raises(ValueError, match='답 단위'):
        run(tmp_path, Splitting(parts=lossy))
