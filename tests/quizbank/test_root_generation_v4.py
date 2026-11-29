"""root-generation/4 end to end with a synthetic model (docs/changes/2026-11-10-importance-at-authoring/spec.md)."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'contracts'))
import generation_v2_fixture as f
from quizbank import connection_generate as g
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots.automation import packet_hash, validate_result as consume


def basis(kind, quote=''):
    return [{'kind': kind, 'refs': [{'source_id': 'S1', 'pages': [1]}], 'quote': quote, 'reason': 'Synthetic', 'year': None}]


POINTS = {'schema_version': 'exam-point-extract/4', 'title': 'Synthetic lecture', 'notes': [],
          'notebook_profile': {'legend': '', 'emphasis_style': 'slide', 'reason': 'Synthetic'},
          'points': [{'point_id': 'P1', 'point': 'Synthetic A/B point', 'source_refs': [{'source_id': 'S1', 'pages': [], 'locator': 'synthetic paragraph'}]}]}
INTAKE_BASIS = {'Q1': basis('exam_forecast', '꼭 나온다'), 'Q2': []}


def packet(tmp_path):
    p = f.old.packet(tmp_path / 'synthetic.txt')
    bank = f.old.bank()
    for q in bank['questions']:
        q.pop('stimuli', None)
        q['point_ids'] = []
    p.update(points=json.dumps(POINTS, ensure_ascii=False), generationPolicy=v4.POLICY,
             intakeBank={'bank': bank, 'visual_stimuli': [], 'clinical_conflicts': [],
                         'question_importance': [{'question_id': k, 'importance_basis': v} for k, v in INTAKE_BASIS.items()]})
    p['inputHash'] = packet_hash(p)
    return p


def authored(q):
    return {k: copy.deepcopy(v) for k, v in q.items() if k != 'stimuli'}


class Model:
    """D1 is asked by both Q1 and Q2 (one asks it whole, one too); D2 has no question until an add stage writes Q003.
    `duplicate`: the coverage judgment calls Q1 and Q2 the same recall in other words."""

    def __init__(self, duplicate=False, design_doubt=('Q1',), relations=None, presupposes=None):
        self.calls, self.inputs = [], {}
        self.duplicate, self.design_doubt = duplicate, set(design_doubt)
        self.relations = relations  # review-relations/1: question -> [(relation_id, part)] the item review names
        self.presupposes = presupposes or {}  # presuppose/1: question -> links its stem gives (none by default)

    def __call__(self, stage, ctx, material, model):
        self.calls.append(stage)
        ctx = {k: v for k, v in ctx.items() if k != '_check'}
        self.inputs[stage] = ctx
        if stage == 'normalize':
            b = f.brief(ctx['sources'])
            b['lecture_id'] = ctx['lecture_id']
            b['points'][0]['point_id'] = 'P1'
            return b, {}
        assert not stage.startswith('v3-'), stage
        if stage.startswith('v4-coverage'):
            qids = {q['question_id'] for q in ctx['questions']}
            asks = {'D1': [('Q1', 'R1'), ('Q2', 'R1')], 'D2': [('Q003', 'R2')]}
            rows = []
            for goal in ctx['goals']:
                ev = [{'question_id': q, 'tested_relation_ids': [rid],
                       'components': [{'component_id': c['component_id'], 'location': 'answer', 'answer_unit_indices': [0], 'reason': 'x'}
                                      for c in goal['components']], 'visual_verdict': 'not_applicable', 'reason': 'Synthetic'}
                      for q, rid in asks.get(goal['direction_id'], []) if q in qids]
                dup = ([{'question_ids': ['Q1', 'Q2'], 'reason': 'Same recall'}]
                       if self.duplicate and goal['direction_id'] == 'D1' and {'Q1', 'Q2'} <= {e['question_id'] for e in ev} else [])
                rows.append({'direction_id': goal['direction_id'], 'status': 'covered' if ev else 'missing', 'evidence': ev,
                             'duplicates': dup, 'reason': 'Synthetic'})
            return {'rows': rows}, {}
        if stage.startswith('v4-discriminate'):
            # discriminate/1: no goal is worth reversing by default — test_discriminate.Discriminating is the
            # suite's exception.
            return {'rows': [{'direction_id': g['direction_id'], 'reversible': False, 'cue': '', 'answer': '',
                              'competitors': [], 'asked_by': [], 'forward_by': [], 'point': None,
                              'reason': 'Synthetic: no competing candidate'} for g in ctx['goals']]}, {}
        if stage.startswith('v4-presuppose'):
            return {'rows': [{'question_id': q['question_id'], 'presupposes': copy.deepcopy(self.presupposes.get(q['question_id'], []))}
                             for q in ctx['questions']]}, {}
        if stage.startswith('v4-map-check'):
            assert all('importance_basis' not in t for t in ctx['targets'])
            return {'relation_checks': [{'relation_id': r['relation_id'], 'status': 'supported', 'reason': 'x'} for r in ctx['relations']],
                    'target_checks': [{'target_id': t['target_id'], 'status': 'consistent', 'reason': 'x'} for t in ctx['targets']],
                    'direction_checks': [{'direction_id': gl['direction_id'], 'scope_status': 'consistent', 'reason': 'x'}
                                         for t in ctx['targets'] for gl in t['goals']], 'issues': []}, {}
        if stage.startswith('v4-add'):
            assert all(g_['missing_component_ids'] for g_ in ctx['goals'])
            q = authored(f.old.bank()['questions'][0])
            q.update(question_id=ctx['allowed_question_ids'][0], question='Synthetic added question', point_ids=ctx['goals'][0]['point_ids'])
            return {'questions': [q], 'concepts': [], 'retrieval_plan': [], 'source_conflicts': [], 'visual_stimuli': [], 'clinical_conflicts': [],
                    'question_importance': [{'question_id': q['question_id'], 'importance_basis': basis('learning_objective')}]}, {}
        if stage.startswith('v4-review'):
            first = stage.endswith('-0')
            assert {r['question_id'] for r in ctx['question_importance']} == {q['question_id'] for q in ctx['questions']}
            reviews = [{'question_id': q['question_id'], 'verdict': 'ok',
                        'design': 'doubt' if first and q['question_id'] in self.design_doubt else 'ok',
                        'note': '', 'suggested_answer': '', 'fix': '', 'importance_note': '',
                        'prerequisite_checks': [{'prerequisite_id': p, 'status': 'supported', 'reason': 'x'}
                                                for p in q.get('prerequisites', [])]}
                       for q in ctx['questions']]
            if ctx.get('exam_level'):
                # answer-level/1: the years a question is off the level of (none unless the test names them)
                for r in reviews:
                    r['off_level_exam_years'] = list(getattr(self, 'off_level', {}).get(r['question_id'], []))
            if ctx.get('fix_kinds'):
                # fix-kind/1: what a design remark asks for (a stem fix unless the test says otherwise)
                for r in reviews:
                    r['fix_kind'] = getattr(self, 'fix_kinds', {}).get(r['question_id'], 'stem') if r['design'] != 'ok' else 'none'
            if 'map_relations' in ctx:
                # review-relations/1: the same relations the coverage judgment names (Q1/Q2 recall R1, Q003 R2).
                recalls = self.relations or {'Q1': [('R1', 'whole')], 'Q2': [('R1', 'whole')], 'Q003': [('R2', 'whole')]}
                for r in reviews:
                    r['relations'] = [{'relation_id': rid, 'part': part, 'reason': 'Synthetic'} for rid, part in recalls.get(r['question_id'], [])]
            return {'reviews': reviews}, {}
        if stage.startswith('v4-fix'):
            qs = []
            for q in ctx['questions']:
                fixed = authored(q)
                fixed['explanation'] = 'Synthetic clearer explanation'
                qs.append(fixed)
            return {'questions': qs, 'source_conflicts': [], 'visual_stimuli': [], 'clinical_conflicts': [],
                    'question_importance': copy.deepcopy(ctx['question_importance'])}, {}
        if stage.startswith('v4-context'):
            return {'conflicts': [{'conflict_id': c['conflict_id'], 'status': 'consistent', 'reason': 'Synthetic'} for c in ctx['conflicts']],
                    'questions': [], 'unrecorded': []}, {}
        if stage.startswith('medical-'):
            return f.old.checks(ctx['bank']), {}
        raise AssertionError(stage)


def run(tmp_path, model=None, placement='review', policy=None):
    """`placement=None` runs as a ledger made before review-relations/1 (no placement key: the evidence rule).
    `policy` runs as a ledger made under that placement policy (an earlier review-relations rule)."""
    tmp_path.mkdir(exist_ok=True)
    p = packet(tmp_path)
    model = model or Model()
    if policy is not None:
        from quizbank import connection_generate_v4 as gen
        from quizbank.connection_generate_v3 import Stages
        current = gen.Stages

        class Earlier(Stages):
            def __init__(self, *a, fresh=None, **kw):
                super().__init__(*a, fresh={**(fresh or {}), 'placement': {'policy': policy}}, **kw)
        gen.Stages = Earlier
        try:
            return p, model, g.run(p, tmp_path / 'out', invoke=model)
        finally:
            gen.Stages = current
    if placement is None:
        from quizbank import connection_generate_v4 as gen
        from quizbank.connection_generate_v3 import Stages
        fresh_stages = gen.Stages

        class Legacy(Stages):
            def __init__(self, *a, fresh=None, **kw):
                super().__init__(*a, fresh={k: v for k, v in (fresh or {}).items() if k != 'placement'}, **kw)
        gen.Stages = Legacy
        try:
            return p, model, g.run(p, tmp_path / 'out', invoke=model)
        finally:
            gen.Stages = fresh_stages
    return p, model, g.run(p, tmp_path / 'out', invoke=model)


def tasks(result):
    return sorted((t['question_id'], t['direction_id']) for t in result['document']['tasks'])


def test_every_ok_question_is_a_task_and_one_goal_takes_several(tmp_path):
    p, model, result = run(tmp_path)
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['pipelineVersion'] == 'root-generation/4' and result['document']['generation_policy'] == 'root-generation/4'
    assert tasks(result) == [('Q003', 'D2'), ('Q1', 'D1'), ('Q2', 'D1')]
    assert meta['addRounds'] == 1 and meta['mergedDuplicates'] == [] and meta['unplacedQuestions'] == []
    assert model.calls[0] == 'normalize' and model.calls[-1] == 'medical-0' and all(c in ('normalize', 'medical-0') or c.startswith('v4-')
                                                                                      for c in model.calls)
    assert [x['question_id'] for x in meta['fixes']] == ['Q1']


def test_tiers_come_from_each_question_basis(tmp_path):
    p, model, result = run(tmp_path)
    tiers = {q['question_id']: q['tier'] for q in result['document']['bank_snapshot']['questions']}
    assert tiers == {'Q1': 'Essential', 'Q2': 'Optional', 'Q003': 'Core'}
    assert result['manifest']['questionImportance']['Q003'][0]['kind'] == 'learning_objective'
    # The fix copied Q1's basis; it is kept.
    assert result['manifest']['questionImportance']['Q1'] == INTAKE_BASIS['Q1']


def test_true_duplicates_merge_into_one_task(tmp_path):
    p, model, result = run(tmp_path, Model(duplicate=True))
    assert consume(result, p) == result['document']
    assert tasks(result) == [('Q003', 'D2'), ('Q1', 'D1')]
    assert [(m['question_id'], m['kept']) for m in result['manifest']['mergedDuplicates']] == [('Q2', 'Q1')]


def test_an_authoring_output_without_basis_stops_that_stage(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    p = packet(tmp_path)
    p['intakeBank']['question_importance'] = p['intakeBank']['question_importance'][:1]
    p['inputHash'] = packet_hash(p)
    with pytest.raises(ValueError, match='missing for Q2'):
        g.run(p, tmp_path / 'out', invoke=Model())


def test_the_runner_accepts_a_completed_v4_result(tmp_path):
    """A finished /4 run has add rounds, not repair rounds (review 2026-11-11: every /4 result was refused)."""
    from runner.connection_generation import completed_result
    p, model, result = run(tmp_path)
    assert completed_result(tmp_path / 'out', p) == result


def test_an_unfixed_intake_basis_cannot_be_swapped(tmp_path):
    p, model, result = run(tmp_path)
    result['manifest']['questionImportance']['Q2'] = basis('clinical')
    with pytest.raises(ValueError, match='Q2 importance basis differs from the intake bank|projections differ'):
        consume(result, p)


class NoRelationModel(Model):
    """Q2 is reviewed for D1 but its row names no tested relation (261102_02 trial): it goes to the supplement,
    gets a new point and goal (DQ001) and is placed there."""

    def __call__(self, stage, ctx, material, model):
        if stage == 'v4-supplement':
            self.calls.append(stage)
            return {'rows': [{'question_id': q['question_id'], 'decision': 'point', 'duplicate_of': None, 'reason': 'Missed',
                              'point': {'point': 'Synthetic missed point',
                                        'source_refs': [{'source_id': 'S1', 'pages': [], 'locator': 'synthetic paragraph'}]}}
                             for q in ctx['questions']]}, {}
        if stage == 'v4-supplement-normalize':
            self.calls.append(stage)
            b = f.brief()
            t = copy.deepcopy(b['targets'][0])
            t.update(target_id=ctx['allowed']['target_ids'][0], relation_ids=['R2'])
            t['directions'] = [{**copy.deepcopy(t['directions'][1]), 'direction_id': ctx['allowed']['direction_ids'][0], 'relation_ids': ['R2']}]
            p = {**copy.deepcopy(b['points'][0]), 'point_id': ctx['points'][0]['point_id'], 'target_ids': [t['target_id']]}
            return {'targets': [t], 'points': [p]}, {}
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-coverage'):
            for row in value['rows']:
                for e in row['evidence']:
                    if row['direction_id'] == 'D1' and e['question_id'] == 'Q2':
                        e['tested_relation_ids'] = []
                if row['direction_id'].startswith('DQ'):
                    ids = {q['question_id'] for q in ctx['questions']}
                    if 'Q2' in ids and not row['evidence']:
                        goal = next(g for g in ctx['goals'] if g['direction_id'] == row['direction_id'])
                        row['evidence'] = [{'question_id': 'Q2', 'tested_relation_ids': ['R2'], 'visual_verdict': 'not_applicable', 'reason': 'x',
                                            'components': [{'component_id': c_['component_id'], 'location': 'answer', 'answer_unit_indices': [0], 'reason': 'x'}
                                                           for c_ in goal['components']]}]
                        row['status'] = 'covered'
        return value, info


def test_a_question_reviewed_without_a_relation_gets_a_supplement_goal(tmp_path):
    """The evidence rule (results and ledgers made before review-relations/1): the supplement takes a question judged
    without a relation. A ledger without the placement key keeps that rule."""
    p, model, result = run(tmp_path, NoRelationModel(), placement=None)
    assert consume(result, p) == result['document']
    assert 'v4-supplement' in model.calls and [d['decision'] for d in result['manifest']['supplement']] == ['point']
    placed = {t['question_id']: t['direction_id'] for t in result['document']['tasks']}
    assert placed['Q2'].startswith('DQ') and result['manifest']['unplacedQuestions'] == []


def exclude(tmp_path, *qids):
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / 'operator-exclusions.json').write_text(json.dumps({
        'version': 1, 'questions': list(qids), 'reason': 'Synthetic: the provider refused to write the fix',
        'approval': 'Synthetic approval', 'at': '2026-11-15T16:00:00+09:00'}, ensure_ascii=False), encoding='utf-8')


def test_an_excluded_question_gets_no_fix_and_leaves_the_bank(tmp_path):
    """operator-exclusions/1 (docs/changes/2026-11-15-operator-exclusions)."""
    exclude(tmp_path, 'Q1')
    p, model, result = run(tmp_path)
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert not any(c.startswith('v4-fix') for c in model.calls) and meta['fixes'] == []
    assert 'Q1' not in {q['question_id'] for q in result['document']['bank_snapshot']['questions']}
    assert 'Q1' not in {t['question_id'] for t in result['document']['tasks']}
    off = {r['question_id']: r['reason'] for r in meta['offGoalQuestions']}
    assert off['Q1'].startswith('operator-exclusion: Synthetic')
    assert meta['operatorExclusions']['questions'] == ['Q1']
    assert all(e['question_id'] != 'Q1' for r in meta['coverage'] for e in r['evidence'])


def test_an_invalid_exclusion_file_stops_the_run(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / 'operator-exclusions.json').write_text('{"version": 1, "questions": []}', encoding='utf-8')
    with pytest.raises(ValueError, match='operator-exclusions.json'):
        run(tmp_path)


class Failing(Model):
    def __init__(self, stage, **kw):
        super().__init__(**kw)
        self.fail = stage

    def __call__(self, stage, ctx, material, model):
        if stage == self.fail:
            self.calls.append(stage)
            from studyez_llm import codex
            raise codex.SessionError(stage + ': synthetic refusal')
        return super().__call__(stage, ctx, material, model)


def test_a_resumed_run_drops_the_question_whose_fix_failed(tmp_path):
    """The 261109_02 case: the fix stage of a listed question failed; the resumed run skips it and removes the question."""
    from studyez_llm import codex
    tmp_path.mkdir(exist_ok=True)
    p = packet(tmp_path)
    with pytest.raises(codex.SessionError):
        g.run(p, tmp_path / 'out', invoke=Failing('v4-fix-0-0'))
    exclude(tmp_path, 'Q1')
    again = Model()
    result = g.run(p, tmp_path / 'out', invoke=again, resume='synthetic: drop the question the provider would not fix')
    assert consume(result, p) == result['document']
    assert not any(c.startswith('v4-fix') for c in again.calls)
    assert 'Q1' in {r['question_id'] for r in result['manifest']['offGoalQuestions']}


def test_a_completed_fix_round_replays_with_its_recorded_targets(tmp_path):
    from studyez_llm import codex
    tmp_path.mkdir(exist_ok=True)
    p = packet(tmp_path)
    with pytest.raises(codex.SessionError):
        g.run(p, tmp_path / 'out', invoke=Failing('medical-0'))
    exclude(tmp_path, 'Q1')
    again = Model()
    result = g.run(p, tmp_path / 'out', invoke=again, resume='synthetic: exclude after the fix ran')
    assert consume(result, p) == result['document']
    assert not any(c.startswith('v4-fix') or c.startswith('v4-review') for c in again.calls)
    assert [x['question_id'] for x in result['manifest']['fixes']] == ['Q1']
    assert 'Q1' not in {q['question_id'] for q in result['document']['bank_snapshot']['questions']}


# ---------------------------------------------------------------- answer-level/1 (docs/changes/2026-11-26-answer-holds-the-link)
def test_a_new_run_raises_the_question_a_must_know_question_stands_on(tmp_path):
    """Q1 (Must-Know by the forecast) gives in its stem a link that Q2 (Optional) asks: Q2 is carried to Must-Know,
    the manifest names the policy and the consumer rebuilds the same document."""
    link = {'a': 'A', 'b': 'B', 'link': 'A에 B가 있다.', 'recalled_by': ['Q2'], 'point': None, 'reason': 'Synthetic'}
    p, model, result = run(tmp_path, Model(presupposes={'Q1': [link]}))
    meta = result['manifest']
    assert meta['answerLevel'] == {'policy': v4.ANSWER_LEVEL}
    reviews = [ctx for stage, ctx in model.inputs.items() if stage.startswith('v4-review')]
    assert reviews and all(ctx['exam_level'] is True for ctx in reviews)
    assert all(r['off_level_exam_years'] == [] for r in meta['itemReviews'])
    tiers = {q['question_id']: q['tier'] for q in result['document']['bank_snapshot']['questions']}
    assert tiers == {'Q1': 'Essential', 'Q2': 'Essential', 'Q003': 'Core'}
    proof = meta['importanceProjection']
    assert proof['policy'] == 'importance-basis/3' and proof['table']['carries'] == {'Q2': ['Q1']}
    assert meta['importanceWarnings']['carriedFloor'] == ['Q2']
    assert meta['importanceWarnings']['carriedUnplaced'] == []          # Q2 has its task
    assert consume(result, p) == result['document']


def test_intake_keeps_an_integration_question_only_under_the_answer_level_policy(tmp_path):
    """The intake bank never names prerequisites, so the old check dropped every integration question of it."""
    from quizbank import connection_generate_v4 as gen
    p = packet(tmp_path)
    p['intakeBank']['bank']['questions'][0]['retrieval_direction'] = 'integration'
    kept = gen._intake(p, tmp_path / 'a', keep_integration=True)
    dropped = gen._intake(p, tmp_path / 'b')
    assert [q['question_id'] for q in kept[0]['questions']] == ['Q1', 'Q2'] and kept[3] == []
    assert [q['question_id'] for q in dropped[0]['questions']] == ['Q2']
    assert dropped[3][0]['error'].endswith(gen.INTEGRATION_WITHOUT_BASE)


def test_a_supplement_goal_is_written_with_the_question_it_comes_from():
    from quizbank import connection_generate_v4 as gen
    bank = f.old.bank()
    got = gen._origin_questions(bank, [{'point_id': 'P9', 'origin_question_id': 'Q2'}])
    assert [q['question_id'] for q in got] == ['Q2'] and 'answer' in got[0] and 'question' in got[0]
