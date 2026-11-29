"""provisional-tier/1 and fix-scope/1 through the /4 generator (docs/changes/2026-11-29-points-never-dropped R1, R6).

The fix stage takes one round, questions that are Important or higher, and remarks it can act on. A fix is kept only
when it leaves what its kind may not touch: a stem fix the answer, a layout fix the words of the answer."""
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots.automation import validate_result as consume
from tests.quizbank.test_root_generation_v4 import Model, authored, run


def test_what_a_fix_may_change_follows_from_the_review():
    review = lambda **kw: {'verdict': 'ok', 'design': 'ok', 'fix_kind': 'none', **kw}   # noqa: E731
    assert v4.fix_kind_of(review()) is None
    assert v4.fix_kind_of(review(design='doubt', fix_kind='stem')) == 'stem'
    assert v4.fix_kind_of(review(design='doubt', fix_kind='layout')) == 'layout'
    assert v4.fix_kind_of(review(design='doubt', fix_kind='split')) is None      # the split stage's
    assert v4.fix_kind_of(review(design='doubt', fix_kind='none')) is None       # nothing the fix stage can act on
    assert v4.fix_kind_of(review(verdict='doubt', design='doubt', fix_kind='stem')) == 'answer'
    assert v4.fix_kind_of(review(), has_code_findings=True) == 'code'


def test_a_fix_is_kept_only_when_it_leaves_what_its_kind_may_not_touch():
    q = {'question_id': 'Q1', 'format': 'list', 'question': 'x', 'answer_units': ['alpha beta', 'gamma']}
    same = {**q, 'question': 'a shorter stem'}
    assert v4.fix_problem('stem', q, same) is None
    assert '정답' in v4.fix_problem('stem', q, {**q, 'answer_units': ['alpha beta']})
    assert '정답' in v4.fix_problem('stem', q, {**q, 'format': 'cloze'})
    regrouped = {**q, 'format': 'cloze', 'answer_units': ['alpha', 'beta', 'gamma']}
    assert v4.fix_problem('layout', q, regrouped) is None
    assert '답 내용' in v4.fix_problem('layout', q, {**q, 'answer_units': ['alpha', 'gamma']})
    assert '고르기' in v4.fix_problem('layout', q, {**q, 'format': 'mcq'})
    assert '고르기' in v4.fix_problem('answer', q, {**q, 'format': 'ox'})
    assert v4.fix_problem('answer', q, {**q, 'answer_units': ['delta']}) is None   # the answer is what it fixes
    assert v4.fix_problem('code', q, {**q, 'format': 'mcq'}) is None


def test_an_optional_question_is_served_with_its_remark_and_not_fixed(tmp_path):
    # Q2 has no importance basis (Optional); Q1 has an exam forecast (Essential) and no remark here.
    p, model, result = run(tmp_path, Model(design_doubt=('Q2',)))
    assert consume(result, p) == result['document']
    meta = result['manifest']
    assert meta['provisionalTier'] == {'policy': v4.PROVISIONAL_TIER} and meta['fixScope'] == {'policy': v4.FIX_SCOPE}
    assert not any(c.startswith('v4-fix') for c in model.calls) and meta['fixes'] == []
    assert 'Q2' in {t['question_id'] for t in result['document']['tasks']}


class StaysDoubted(Model):
    def __call__(self, stage, ctx, material, model):
        value, info = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-review'):
            for r in value['reviews']:
                if r['question_id'] == 'Q1':
                    r.update(design='doubt', note='Still two links', fix='Trim the stem', fix_kind='stem')
        return value, info


def test_the_fix_stage_takes_one_round(tmp_path):
    p, model, result = run(tmp_path, StaysDoubted())
    assert consume(result, p) == result['document']
    assert [c for c in model.calls if c.startswith('v4-fix')] == ['v4-fix-0-0']
    assert [(f['question_id'], f['attempt']) for f in result['manifest']['fixes']] == [('Q1', 1)]


class ChangesTheAnswer(Model):
    """The design remark asks for a stem fix; the fix rewrites the answer as well."""

    def __call__(self, stage, ctx, material, model):
        if stage.startswith('v4-fix'):
            self.calls.append(stage)
            qs = []
            for q in ctx['questions']:
                fixed = authored(q)
                fixed.update(answer='Another answer', answer_units=['Another answer'])
                qs.append(fixed)
            return {'questions': qs, 'source_conflicts': [], 'visual_stimuli': [], 'clinical_conflicts': [],
                    'question_importance': [dict(r) for r in ctx['question_importance']]}, {}
        return super().__call__(stage, ctx, material, model)


def test_a_stem_fix_that_changes_the_answer_is_not_kept(tmp_path):
    p, model, result = run(tmp_path, ChangesTheAnswer())
    assert consume(result, p) == result['document']
    meta = result['manifest']
    (refusal,) = meta['fixRefusals']
    assert (refusal['question_id'], refusal['stage']) == ('Q1', 'v4-fix-0-0') and '정답' in refusal['reason']
    assert meta['fixes'] == [{'question_id': 'Q1', 'attempt': 1, 'stage': 'v4-fix-0-0', 'reverted': True}]
    before = next(q for q in meta['initialBank']['questions'] if q['question_id'] == 'Q1')
    after = next(q for q in result['document']['bank_snapshot']['questions'] if q['question_id'] == 'Q1')
    assert after['answer'] == before['answer'] and after['answer_units'] == before['answer_units']
    assert 'v4-review-0-1' not in model.calls   # nothing changed, so nothing is reviewed again
