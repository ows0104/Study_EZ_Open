"""root-generation/5 end to end with a synthetic model (docs/changes/2026-11-30-main-quiz-v5): each judgment once over
the first bank, no add, no fix, no supplement, and every question of the first bank a task unless it is a duplicate."""
import pytest

from quizbank import connection_generate as g
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots import generation_v5 as v5
from studyez_contracts.roots.automation import packet_hash, validate_result as consume
from tests.quizbank import test_root_generation_v4 as t4

FORBIDDEN = ('add', 'fix', 'supplement', 'presuppose', 'discriminate', 'split')


class Model(t4.Model):
    """The /4 synthetic model under the /5 stage names (they are the /4 judgments)."""

    def __call__(self, stage, ctx, material, model):
        assert stage in ('normalize', 'medical-0') or stage.startswith('v5-'), stage
        kind = stage[3:].split('-')[0] if stage.startswith('v5-') else stage
        assert kind not in FORBIDDEN, stage
        value = super().__call__('v4-' + stage[3:] if stage.startswith('v5-') else stage, ctx, material, model)
        self.calls[-1] = stage
        self.inputs[stage] = self.inputs.pop('v4-' + stage[3:]) if stage.startswith('v5-') else self.inputs[stage]
        return value


def packet(tmp_path):
    p = t4.packet(tmp_path)
    p['generationPolicy'] = v5.POLICY
    p['inputHash'] = packet_hash(p)
    return p


def run(tmp_path, model=None):
    tmp_path.mkdir(exist_ok=True)
    p = packet(tmp_path)
    model = model or Model()
    return p, model, g.run(p, tmp_path / 'out', invoke=model)


def test_each_judgment_runs_once_and_nothing_is_added_or_fixed(tmp_path):
    p, model, result = run(tmp_path)
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['pipelineVersion'] == 'root-generation/5'
    assert result['document']['generation_policy'] == 'root-generation/4'      # the published document shape is /4's
    assert model.calls == ['normalize', 'v5-coverage-0-0', 'v5-map-check-0', 'v5-review-0-0', 'v5-context-0', 'medical-0']
    assert meta['addRounds'] == 0 and meta['fixes'] == [] and meta['supplement'] == [] and meta['supplementPoints'] is None
    assert meta['placement'] == {'policy': v4.REVIEW_PLACEMENT3} and meta['answerLevel'] == {'policy': v4.ANSWER_LEVEL}
    # the first bank is the bank: D2 has no question, and none is written for it
    assert t4.tasks(result) == [('Q1', 'D1'), ('Q2', 'D1')]
    assert [q['question_id'] for q in result['document']['bank_snapshot']['questions']] == ['Q1', 'Q2']
    assert [r['direction_id'] for r in meta['notReady']] == ['D2']


def test_a_design_remark_is_recorded_and_the_question_is_still_a_task(tmp_path):
    p, model, result = run(tmp_path, Model(design_doubt=('Q1', 'Q2')))
    assert consume(result, p) == result['document']
    assert t4.tasks(result) == [('Q1', 'D1'), ('Q2', 'D1')]
    # the remark is on record (the synthetic brief has no recall units, so the assembly's `flagged` list stays empty)
    assert [r['design'] for r in result['manifest']['itemReviews']] == ['doubt', 'doubt'] and 'flagged' in result['manifest']
    assert not any(c.startswith('v5-fix') for c in model.calls)


def test_a_true_duplicate_is_the_only_question_that_is_not_a_task(tmp_path):
    p, model, result = run(tmp_path, Model(duplicate=True))
    assert consume(result, p) == result['document']
    assert t4.tasks(result) == [('Q1', 'D1')]
    assert [(m['question_id'], m['kept']) for m in result['manifest']['mergedDuplicates']] == [('Q2', 'Q1')]


def test_tiers_come_from_the_basis_the_first_bank_wrote(tmp_path):
    p, model, result = run(tmp_path)
    tiers = {q['question_id']: q['tier'] for q in result['document']['bank_snapshot']['questions']}
    assert tiers == {'Q1': 'Essential', 'Q2': 'Optional'}
    assert result['manifest']['questionImportance'] == t4.INTAKE_BASIS


def test_a_question_the_review_ties_to_nothing_is_still_placed(tmp_path):
    """No relation named by the review: the coverage judgment's goal takes it (the /4 `serve` rule), not a supplement."""
    p, model, result = run(tmp_path, Model(relations={'Q1': [('R1', 'whole')], 'Q2': []}))
    assert consume(result, p) == result['document']
    assert t4.tasks(result) == [('Q1', 'D1'), ('Q2', 'D1')]
    assert not any('supplement' in c for c in model.calls)


def test_a_finished_run_is_taken_again_without_a_model_call(tmp_path):
    p, model, result = run(tmp_path)
    again = Model()
    second = g.run(p, tmp_path / 'out', invoke=again)
    assert again.calls == [] and second['document'] == result['document'] and second['manifest'] == result['manifest']


def test_the_v4_check_refuses_a_v5_result_and_the_other_way(tmp_path):
    p, model, result = run(tmp_path)
    as_v4 = {**p, 'generationPolicy': v4.POLICY}
    with pytest.raises(ValueError):
        v4.validate_result(result, as_v4)
    p4, _, result4 = t4.run(tmp_path / 'four')
    with pytest.raises(ValueError):
        v5.validate_result(result4, {**p4, 'generationPolicy': v5.POLICY})


def test_the_runner_accepts_a_completed_v5_result(tmp_path):
    from runner.connection_generation import completed_result
    p, model, result = run(tmp_path)
    assert completed_result(tmp_path / 'out', p) == result
