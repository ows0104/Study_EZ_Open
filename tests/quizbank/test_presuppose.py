"""presuppose/1 (docs/changes/2026-11-15-tree-edge-goals): a link a stem gives as known becomes an existence goal
that is studied first.

Q2's stem gives 「A has C」 and no question asks it. The run makes point P002 → goal TQ001 (relation RQP001 A→C),
the add stage asks it (Q004), and the document orders TQ001 before T1 with a reviewed prerequisite.
"""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_root_generation_v4 as t4
from studyez_contracts.roots import presuppose as pre
from studyez_contracts.roots.automation import validate_result as consume

REF = [{'source_id': 'S1', 'pages': [], 'locator': 'synthetic paragraph'}]
LINK = {'a': 'A', 'b': 'C', 'link': 'A에게 C가 있다', 'recalled_by': [],
        'point': {'point': 'A가 가진 C', 'source_refs': REF}, 'reason': 'Q2의 발문이 A의 C를 전제로 준다'}

# These are the rules of a ledger made before goal-scope/1 and add-scope/1 (tests/quizbank/test_scopes.py has the new ones).
pytestmark = pytest.mark.usefixtures('before_scopes')


class Presupposing(t4.Model):
    """t4.Model, plus: Q2 presupposes A→C; the existence goal DQ001 is asked by the question written for it."""

    def __init__(self, links=None, **kw):
        relations = {'Q1': [('R1', 'whole')], 'Q2': [('R1', 'whole')], 'Q003': [('R2', 'whole')], 'Q004': [('RQP001', 'whole')]}
        super().__init__(presupposes={'Q2': [copy.deepcopy(LINK)]} if links is None else links, relations=relations, **kw)

    def __call__(self, stage, ctx, material, model):
        clean = {k: v for k, v in ctx.items() if k != '_check'}
        if stage == 'v4-supplement-normalize-presuppose':
            self.calls.append(stage)
            self.inputs[stage] = clean
            point = clean['points'][0]
            tid, did = clean['allowed']['target_ids'][0], clean['allowed']['direction_ids'][0]
            rid = clean['allowed_relation_ids'][0]
            target = {'target_id': tid, 'title': 'A가 가진 C는?', 'concept_ids': ['A', 'C'], 'relation_ids': [rid], 'role': 'leaf',
                      'reason': 'existence', 'evidence': [{'source_id': 'S1', 'locator': 'synthetic paragraph', 'pages': []}],
                      'importance': {axis: {'status': 'unreviewed', 'reason': 'x', 'evidence': []} for axis in ('structural', 'exam', 'clinical')},
                      'directions': [{'direction_id': did, 'cue': 'A가 가진 C는?', 'answer_scope': 'C', 'requirement': 'required',
                                      'relation_ids': [rid], 'components': [{'component_id': 'member', 'text': 'C'}], 'requires_visual': False}]}
            relation = {'relation_id': rid, 'from_id': 'A', 'to_id': 'C', 'kind': 'association', 'condition': 'A는 C를 가진다',
                        'evidence': [{'source_id': 'S1', 'locator': 'synthetic paragraph', 'pages': []}],
                        'review_status': 'unreviewed', 'reason': 'existence'}
            brief_point = {'point_id': point['point_id'], 'text': point['point'],
                           'evidence': [{'source_id': 'S1', 'locator': 'synthetic paragraph', 'pages': []}],
                           'target_ids': [tid], 'scope_status': 'included', 'reason': 'existence'}
            return {'targets': [target], 'points': [brief_point], 'relations': [relation]}, {}
        if stage.startswith('v4-coverage') and any(gl['direction_id'] == 'DQ001' for gl in clean['goals']):
            self.calls.append(stage)
            self.inputs[stage] = clean
            rows = []
            for gl in clean['goals']:
                if gl['direction_id'] != 'DQ001':
                    rows += super().__call__(stage + '-base', {**clean, 'goals': [gl]}, material, model)[0]['rows']
                    self.calls.pop()
                    continue
                ev = [{'question_id': q['question_id'], 'tested_relation_ids': ['RQP001'],
                       'components': [{'component_id': 'member', 'location': 'answer', 'answer_unit_indices': [0], 'reason': 'x'}],
                       'visual_verdict': 'not_applicable', 'reason': 'Synthetic'}
                      for q in clean['questions'] if q['question'] == 'Existence question']
                rows.append({'direction_id': 'DQ001', 'status': 'covered' if ev else 'missing', 'evidence': ev, 'duplicates': [], 'reason': 'x'})
            return {'rows': rows}, {}
        if stage.startswith('v4-add') and any(gl['direction_id'] == 'DQ001' for gl in clean['goals']):
            self.calls.append(stage)
            self.inputs[stage] = clean
            qs = []
            for qid, gl in zip(clean['allowed_question_ids'], clean['goals']):
                q = t4.authored(t4.f.old.bank()['questions'][0])
                q.update(question_id=qid, point_ids=gl['point_ids'],
                         question='Existence question' if gl['direction_id'] == 'DQ001' else 'Synthetic added question')
                qs.append(q)
            return {'questions': qs, 'concepts': [], 'retrieval_plan': [], 'source_conflicts': [], 'visual_stimuli': [], 'clinical_conflicts': [],
                    'question_importance': [{'question_id': q['question_id'], 'importance_basis': t4.basis('learning_objective')} for q in qs]}, {}
        return super().__call__(stage, ctx, material, model)


def test_a_presupposed_link_nobody_asks_becomes_an_existence_goal_studied_first(tmp_path):
    packet, model, result = t4.run(tmp_path, Presupposing())
    consume(result, packet)
    meta, doc, brief = result['manifest'], result['document'], result['brief']
    assert meta['presuppositions'] == [{'question_id': 'Q2', 'a': 'A', 'b': 'C', 'link': 'A에게 C가 있다', 'recalled_by': [], 'point_id': 'P002'}]
    assert [p['point_id'] for p in meta['supplementPoints']['points'] if p.get('origin') == pre.ORIGIN] == ['P002']
    assert 'TQ001' in {t['target_id'] for t in brief['targets']} and 'RQP001' in {r['relation_id'] for r in brief['relations']}
    assert model.calls.index('v4-presuppose-0') < model.calls.index('v4-supplement-normalize-presuppose') < model.calls.index('v4-add-0')
    # The add stage is told which goal is an existence goal and which stems presuppose it.
    goals = {gl['direction_id']: gl for gl in model.inputs['v4-add-0']['goals']}
    assert goals['DQ001']['existence'] == {'presupposed_by': [{'question_id': 'Q2', 'question': goals['DQ001']['existence']['presupposed_by'][0]['question']}]}
    assert 'existence' not in goals.get('D2', {})
    # The existence goal's question is a task, and its goal comes before the goal of the question that presupposed it.
    owners = {d['direction_id']: t['target_id'] for t in doc['review']['targets'] for d in t['directions']}
    task_of = {t['question_id']: owners[t['direction_id']] for t in doc['tasks']}
    assert task_of['Q004'] == 'TQ001' and task_of['Q2'] == 'T1'
    [edge] = doc['prerequisites']
    assert (edge['before_target'], edge['after_target']) == ('TQ001', 'T1')
    relation = next(r for r in doc['review']['relations'] if r['relation_id'] == edge['relation_id'])
    assert relation['kind'] == 'prerequisite' and relation['review_status'] == 'reviewed' and (relation['from_id'], relation['to_id']) == ('C', 'B')
    order = [t['question_id'] for t in doc['tasks']]
    assert order.index('Q004') < order.index('Q2')
    counts = pre.report(meta['presuppositions'], doc)
    assert (counts['presupposed'], counts['existenceGoal'], counts['open'], counts['prerequisites']) == (1, 1, [], 1)


def test_a_link_another_question_already_asks_orders_that_goal_first_and_makes_no_goal(tmp_path):
    # Q003 (D2, goal T1) recalls the link; Q2 is on T1 too, so there is no new goal and no edge within one goal.
    link = {**copy.deepcopy(LINK), 'recalled_by': ['Q1'], 'point': None}
    packet, model, result = t4.run(tmp_path, t4.Model(presupposes={'Q2': [link]}))
    consume(result, packet)
    assert 'v4-supplement-normalize-presuppose' not in model.calls
    assert result['manifest']['presuppositions'][0]['point_id'] is None and result['document']['prerequisites'] == []
    assert result['manifest']['supplementPoints'] is None


def test_an_older_ledger_runs_without_the_stem_judgment(tmp_path):
    from quizbank import connection_generate_v4 as gen
    from quizbank.connection_generate_v3 import Stages
    real = gen.Stages

    class Legacy(Stages):
        def __init__(self, *a, fresh=None, **kw):
            super().__init__(*a, fresh={k: v for k, v in (fresh or {}).items() if k != 'presuppositions'}, **kw)
    gen.Stages = Legacy
    try:
        packet, model, result = t4.run(tmp_path, t4.Model())
    finally:
        gen.Stages = real
    assert not any(s.startswith('v4-presuppose') for s in model.calls)
    assert 'presuppositions' not in result['manifest']
    consume(result, packet)


def test_stage_output_checks():
    ctx = {'questions': [{'question_id': 'Q2'}], 'all_questions': [{'question_id': 'Q1'}, {'question_id': 'Q2'}], 'page_counts': {'S1': 3}}
    ok = {'rows': [{'question_id': 'Q2', 'presupposes': [copy.deepcopy(LINK)]}]}
    assert pre.check(ok, ctx) == ok
    for broken, message in [
        ({'rows': []}, 'every judged question'),
        ({'rows': [{'question_id': 'Q2', 'presupposes': [{**LINK, 'recalled_by': ['Q2'], 'point': None}]}]}, 'own stem'),
        ({'rows': [{'question_id': 'Q2', 'presupposes': [{**LINK, 'recalled_by': ['Q9'], 'point': None}]}]}, 'unknown'),
        ({'rows': [{'question_id': 'Q2', 'presupposes': [{**LINK, 'recalled_by': ['Q1']}]}]}, 'carries no point'),
        ({'rows': [{'question_id': 'Q2', 'presupposes': [{**LINK, 'point': None}]}]}, 'needs its point'),
        ({'rows': [{'question_id': 'Q2', 'presupposes': [{**LINK, 'point': {'point': 'x', 'source_refs': [
            {'source_id': 'S1', 'pages': [9], 'locator': None}]}}]}]}, 'outside the sources')]:
        with pytest.raises(ValueError, match=message):
            pre.check(broken, ctx)


def _brief(*targets):
    return {'targets': [{'target_id': tid, 'concept_ids': cids, 'evidence': [{'source_id': 'S1', 'pages': [1]}],
                         'directions': [{'direction_id': 'D' + tid}]} for tid, cids in targets],
            'points': [{'point_id': 'P9', 'target_ids': ['TE']}]}


def test_order_edges_skip_cycles_self_relations_and_goals_without_tasks():
    brief = _brief(('TE', ['A', 'C']), ('T1', ['A', 'B']), ('T2', ['A']))
    tasks = [{'question_id': 'QE', 'direction_id': 'DTE'}, {'question_id': 'Q1', 'direction_id': 'DT1'},
             {'question_id': 'Q2', 'direction_id': 'DT2'}]
    rec = lambda qid, point=None, by=(): {'question_id': qid, 'a': 'A', 'b': 'C', 'link': 'x', 'recalled_by': list(by), 'point_id': point}
    relations, edges = pre.order_edges(brief, tasks, [rec('Q1', 'P9'), rec('Q1', 'P9')], [], [])
    assert [(e['before_target'], e['after_target']) for e in edges] == [('TE', 'T1')]       # one edge per goal pair
    assert relations[0]['from_id'] == 'C' and relations[0]['to_id'] == 'B'
    # T2's concepts are all in TE: the edge still stands, its relation joins two of their concepts (R6, 2차 시범).
    assert [(e['before_target'], e['after_target']) for e in pre.order_edges(brief, tasks, [rec('Q2', 'P9')], [], [])[1]] == [('TE', 'T2')]
    # One concept on both sides: a relation would join it to itself, so no edge.
    one = _brief(('TE', ['A']), ('T1', ['A', 'B']), ('T2', ['A']))
    assert pre.order_edges(one, tasks, [rec('Q2', 'P9')], [], [])[1] == []
    # An edge back against an existing one would close a cycle.
    existing = [{'before_target': 'T1', 'after_target': 'TE', 'relation_id': 'R'}]
    assert pre.order_edges(brief, tasks, [rec('Q1', 'P9')], [], existing)[1] == []
    # A goal without tasks takes no part.
    assert pre.order_edges(brief, tasks[1:], [rec('Q1', 'P9')], [], [])[1] == []
    # Recalled by a question of another goal: that goal comes first.
    assert [(e['before_target'], e['after_target']) for e in pre.order_edges(brief, tasks, [rec('Q1', by=['QE'])], [], [])[1]] == [('TE', 'T1')]


def test_normalize_may_add_only_new_content_relations_between_existing_concepts():
    brief = t4.f.brief([{'source_id': 'S1'}])
    ctx = {'concepts': [{'concept_id': c['concept_id']} for c in brief['concepts']], 'allowed_relation_ids': ['RQP001'],
           'relations': [{'relation_id': r['relation_id']} for r in brief['relations']]}
    rel = {'relation_id': 'RQP001', 'from_id': 'A', 'to_id': 'C', 'kind': 'association', 'condition': 'x',
           'evidence': [{'source_id': 'S1', 'locator': 'p', 'pages': []}], 'review_status': 'unreviewed', 'reason': 'x'}
    pre._relations({'relations': [rel]}, ctx)
    for broken, message in [({**rel, 'relation_id': 'R1'}, 'outside the allowed'), ({**rel, 'to_id': 'Z'}, 'existing concepts'),
                            ({**rel, 'kind': 'classification'}, 'association'), ({**rel, 'review_status': 'reviewed'}, 'association')]:
        with pytest.raises(ValueError, match=message):
            pre._relations({'relations': [broken]}, ctx)


def test_runner_maps_the_new_stages():
    from runner import root_native_json as native
    assert native.v3_kind('v4-presuppose-0') == 'presuppose'
    assert native.v3_kind('v4-supplement-normalize-presuppose') == 'presuppose-normalize'
    assert native.v3_kind('v4-supplement-normalize-late') == 'supplement-normalize'
    assert native.v3_schema('v4-presuppose-0') is pre.OUTPUT
    assert native.v3_schema('v4-supplement-normalize-presuppose') is pre.NORMALIZE_OUTPUT
    assert 'presuppose/1' in native.task_for('v4-presuppose-0') and 'presuppose/1' in native.task_for('v4-supplement-normalize-presuppose')


def test_report_counts_records_or_falls_back_to_the_baseline(tmp_path, capsys):
    from quizbank import presuppose_report as rep
    packet, _, result = t4.run(tmp_path / 'new', Presupposing())
    row = rep.report(result)
    assert (row['policy'], row['presupposed'], row['existenceGoal'], row['prerequisites'], row['existencePoints']) == (pre.PRESUPPOSE, 1, 1, 1, ['P002'])
    old = copy.deepcopy(result)
    del old['manifest']['presuppositions']
    assert rep.report(old)['policy'] is None and 'neverAnswered' in rep.report(old)['baseline']
    assert rep.main([str(tmp_path / 'new' / 'out')]) == 0 and '존재 목표 1' in capsys.readouterr().out


def test_links_with_the_same_point_text_make_one_existence_point():
    bank = {'questions': [{'question_id': q} for q in ('Q1', 'Q2', 'Q3')]}
    points = {'points': [{'point_id': 'P1'}]}
    same = {'point': 'A의 보조 인자: C, D', 'source_refs': REF}
    out = [{'rows': [
        {'question_id': 'Q1', 'presupposes': [{**LINK, 'b': 'C', 'point': same}, {**LINK, 'b': 'D', 'point': {**same, 'point': ' A의 보조  인자: C, D'}}]},
        {'question_id': 'Q2', 'presupposes': [{**LINK, 'b': 'C', 'point': {'point': '다른 말로 쓴 A의 C', 'source_refs': REF}}]},
        {'question_id': 'Q3', 'presupposes': [{**LINK, 'b': 'E', 'point': {'point': 'A의 E', 'source_refs': REF}}]}]}]
    doc, recs, made = pre.records(out, bank, points)
    assert [p['point_id'] for p in made] == ['P002', 'P003'] and [p['origin_question_id'] for p in made] == ['Q1', 'Q3']
    assert [r['point_id'] for r in recs] == ['P002', 'P002', 'P002', 'P003']   # same text, same (A, B), a new one
    assert [p['point_id'] for p in doc['points']] == ['P1', 'P002', 'P003']


def test_a_question_that_asks_an_existence_goal_whole_is_placed_there_first(tmp_path):
    # The review names the older goal's relation whole and the existence relation only in part (2차 실측, C. jejuni).
    model = Presupposing()
    model.relations = {**model.relations, 'Q004': [('R1', 'whole'), ('RQP001', 'partial')]}
    packet, _, result = t4.run(tmp_path, model)
    consume(result, packet)
    owners = {d['direction_id']: t['target_id'] for t in result['document']['review']['targets'] for d in t['directions']}
    assert {t['question_id']: owners[t['direction_id']] for t in result['document']['tasks']}['Q004'] == 'TQ001'


def test_existence_gaps_ask_the_whole_category_until_one_question_does():
    brief = {'targets': [{'target_id': 'TQ', 'directions': [{'direction_id': 'DQ', 'components': [{'component_id': 'a'}, {'component_id': 'b'}]}]},
                         {'target_id': 'T1', 'directions': [{'direction_id': 'D1', 'components': [{'component_id': 'x'}]}]}],
             'points': [{'point_id': 'P9', 'target_ids': ['TQ']}, {'point_id': 'P1', 'target_ids': ['T1']}]}
    recs = [{'question_id': 'Q2', 'a': 'A', 'b': 'B', 'link': 'x', 'recalled_by': [], 'point_id': 'P9'}]
    ev = lambda q, *ans: {'question_id': q, 'components': [{'component_id': c, 'location': 'answer'} for c in ans]}
    split = {'DQ': {'direction_id': 'DQ', 'evidence': [ev('Q5', 'a'), ev('Q6', 'b')]}, 'D1': {'direction_id': 'D1', 'evidence': []}}
    assert pre.existence_directions(brief, recs) == ['DQ']
    assert pre.existence_gaps(split, brief, recs) == {'DQ': ['a', 'b']}          # covered only by the union: still a gap
    assert pre.whole_answers(list(split.values()), brief, recs) == set()
    whole = {**split, 'DQ': {'direction_id': 'DQ', 'evidence': [ev('Q5', 'a'), ev('Q7', 'a', 'b')]}}
    assert pre.existence_gaps(whole, brief, recs) == {}
    assert pre.whole_answers(list(whole.values()), brief, recs) == {('Q7', 'DQ')}


def test_order_edges_stand_when_the_existence_goal_names_only_concepts_of_the_detail_goal():
    """2026-11-16 job 635: 「콜레라독소의 소단위」 named {콜레라독소, AB5} and its detail goal had both plus A1·Gsα;
    the edge was dropped as 「shares every concept」 and Q233·Q234 preceded nothing
    (docs/changes/2026-11-16-existence-question-shape R6)."""
    brief = _brief(('TE', ['A', 'B']), ('T1', ['A', 'B', 'C']))
    tasks = [{'question_id': 'QE', 'direction_id': 'DTE'}, {'question_id': 'Q1', 'direction_id': 'DT1'}]
    rec = {'question_id': 'Q1', 'a': 'A', 'b': 'B', 'link': 'x', 'recalled_by': [], 'point_id': 'P9'}
    relations, edges = pre.order_edges(brief, tasks, [rec], [], [])
    assert [(e['before_target'], e['after_target']) for e in edges] == [('TE', 'T1')]
    assert (relations[0]['from_id'], relations[0]['to_id']) == ('A', 'C')
    # The same concepts on both sides (2차 시범: TQ017 = T109) still make the edge.
    brief = _brief(('TE', ['A', 'B']), ('T1', ['A', 'B']))
    assert [(e['before_target'], e['after_target']) for e in pre.order_edges(brief, tasks, [rec], [], [])[1]] == [('TE', 'T1')]


def test_review_and_fix_inputs_mark_existence_questions_with_their_goal_and_the_stems_that_presuppose_it():
    """2026-11-16 job 635: the review asked an existence question to 「ask by a condition」 (Q231), the fix put the
    next layer into the stem, and the review named only older relations (Q243 went to an older goal). Their inputs now
    say which questions are existence questions (docs/changes/2026-11-16-existence-question-shape R4)."""
    brief = {'targets': [{'target_id': 'TQ1', 'directions': [{'direction_id': 'DQ1', 'cue': 'A의 효소는?', 'relation_ids': ['RQP001'],
                                                              'components': [{'component_id': 'DQ1C1', 'text': 'B1'},
                                                                             {'component_id': 'DQ1C2', 'text': 'B2'}]}]}],
             'points': [{'point_id': 'P9', 'target_ids': ['TQ1']}, {'point_id': 'P1', 'target_ids': ['T1']}]}
    bank = {'questions': [{'question_id': 'Q1', 'question': 'A의 B1이 분해하는 것은?', 'point_ids': ['P1']},
                          {'question_id': 'Q2', 'question': 'A의 B2가 일으키는 손상은?', 'point_ids': ['P1']},
                          {'question_id': 'Q5', 'question': 'A의 효소는?', 'point_ids': ['P9']}]}
    recs = [{'question_id': 'Q1', 'a': 'A', 'b': 'B1', 'link': 'x', 'recalled_by': [], 'point_id': 'P9'},
            {'question_id': 'Q2', 'a': 'A', 'b': 'B2', 'link': 'x', 'recalled_by': [], 'point_id': 'P9'},
            {'question_id': 'Q2', 'a': 'A', 'b': 'D', 'link': 'x', 'recalled_by': ['Q1'], 'point_id': None}]
    ctx = pre.mark_review({'questions': copy.deepcopy(bank['questions'])}, brief, recs, bank)
    assert ctx['existence'] == [{'question_id': 'Q5',
                                 'goals': [{'cue': 'A의 효소는?', 'components': ['B1', 'B2'], 'relation_ids': ['RQP001']}],
                                 'presupposed_by': [{'question_id': 'Q1', 'question': 'A의 B1이 분해하는 것은?'},
                                                    {'question_id': 'Q2', 'question': 'A의 B2가 일으키는 손상은?'}]}]
    # A batch without existence questions, or a run without presuppositions, gets no key.
    assert 'existence' not in pre.mark_review({'questions': copy.deepcopy(bank['questions'][:2])}, brief, recs, bank)
    assert 'existence' not in pre.mark_review({'questions': copy.deepcopy(bank['questions'])}, brief, None, bank)


def test_an_existence_goal_a_question_was_written_for_is_not_asked_again():
    """2026-11-16 trial: the second add round wrote the first round's existence question again (Q244 = Q253, both
    tasks). A goal whose point a question already carries is out of the next round's gaps (R7)."""
    brief = {'targets': [{'target_id': 'TQ1', 'directions': [{'direction_id': 'DQ1'}]},
                         {'target_id': 'TQ2', 'directions': [{'direction_id': 'DQ2'}]}],
             'points': [{'point_id': 'P8', 'target_ids': ['TQ1']}, {'point_id': 'P9', 'target_ids': ['TQ2']}]}
    recs = [{'question_id': 'Q1', 'point_id': 'P8'}, {'question_id': 'Q2', 'point_id': 'P9'}, {'question_id': 'Q2', 'point_id': None}]
    bank = {'questions': [{'question_id': 'Q1', 'point_ids': ['P1']}, {'question_id': 'Q5', 'point_ids': ['P8']}]}
    assert pre.written_for(bank, brief, recs) == {'DQ1'}
    assert pre.written_for(bank, brief, None) == set()


class PresupposingProvidedOnly(Presupposing):
    """범위 점검이 **기존 문항**을 그 존재 목표의 근거로 적는다 — 원소를 답하지는 않고 발문이 줄 뿐이다.

    261116_06에서 실제로 난 모양이다: 그 문항에 포인트가 붙어 목표가 「이미 쓴 것」으로 읽히고,
    「Cryptococcus의 주요 임상상은?」은 문항 없이 남았다(그 연결을 전제로 주는 과제 11개).
    """

    def __call__(self, stage, ctx, material, model):
        value, rest = super().__call__(stage, ctx, material, model)
        if stage.startswith('v4-coverage'):
            for row in value.get('rows', []):
                if row['direction_id'] != 'DQ001' or row['evidence']:
                    continue
                row['evidence'] = [{'question_id': 'Q2', 'tested_relation_ids': ['RQP001'],
                                    'components': [{'component_id': 'member', 'location': 'provided',
                                                    'answer_unit_indices': [], 'reason': 'x'}],
                                    'visual_verdict': 'not_applicable', 'reason': 'Synthetic'}]
        return value, rest


def test_a_goal_the_bank_only_provides_is_still_written_for(tmp_path):
    packet, model, result = t4.run(tmp_path, PresupposingProvidedOnly())
    consume(result, packet)
    # 그 목표가 출제 단계에 들어가고 문항이 쓰인다
    goals = {gl['direction_id'] for gl in model.inputs['v4-add-0']['goals']}
    assert 'DQ001' in goals
    bank = {q['question_id']: q for q in result['document']['bank_snapshot']['questions']}
    written = [q for q in bank.values() if 'P002' in (q.get('point_ids') or []) and q['question_id'] != 'Q2']
    assert written, '존재 목표에 문항이 쓰이지 않았다'
    assert {t['question_id'] for t in result['document']['tasks']} >= {w['question_id'] for w in written}


def test_a_question_from_before_the_run_or_one_that_presupposed_the_link_is_not_its_existence_question():
    """2026-11-16: 43 questions got the existence label and 41 were rewritten into existence shape, so the detail
    they asked was lost (261116_02 Q057 「Vero cell의 항바이러스 반응」 → 「일본뇌염 백신의 제조 기질은?」, nothing
    left answering the IFN deficiency). `_join_points` gives a goal's points to every question the coverage judgment
    lists as evidence — a question that merely provides the link included — and mark_review read that as authorship.
    docs/changes/2026-11-17-existence-review-label."""
    brief = {'targets': [{'target_id': 'TQ1', 'directions': [{'direction_id': 'DQ1', 'cue': 'A의 효소는?',
                                                              'relation_ids': ['RQP001'],
                                                              'components': [{'component_id': 'C1', 'text': 'B1'}]}]}],
             'points': [{'point_id': 'P9', 'target_ids': ['TQ1']}]}
    # Q1's stem presupposes A→B1 and asks the next layer; coverage gave it the goal's point anyway. Q5 is this run's.
    bank = {'questions': [{'question_id': 'Q1', 'question': 'A의 B1이 분해하는 것은?', 'point_ids': ['P9']},
                          {'question_id': 'Q5', 'question': 'A의 효소는?', 'point_ids': ['P9']}]}
    recs = [{'question_id': 'Q1', 'a': 'A', 'b': 'B1', 'link': 'x', 'recalled_by': [], 'point_id': 'P9'}]
    # Its own stem presupposed the link, so the label never reaches it — with no exclude passed at all.
    ctx = pre.mark_review({'questions': copy.deepcopy(bank['questions'])}, brief, recs, bank)
    assert [r['question_id'] for r in ctx['existence']] == ['Q5']
    # `exclude`: the questions already in the bank before this run wrote any never carry it, however the point arrived.
    assert 'existence' not in pre.mark_review({'questions': copy.deepcopy(bank['questions'])}, brief, recs, bank,
                                              exclude=['Q1', 'Q5'])
    # The question this run wrote still carries it.
    ctx = pre.mark_review({'questions': copy.deepcopy(bank['questions'])}, brief, recs, bank, exclude=['Q1'])
    assert [r['question_id'] for r in ctx['existence']] == ['Q5']


def test_order_edges_do_not_cross_a_question_prerequisite():
    """2026-11-17 job 670 / 261112_03: published Q071 (T064) has the question prerequisite Q068 (T062); the existence
    edge T064 → T062 made each wait for the other and the assembly stopped (combined target/question cycle)."""
    brief = _brief(('TE', ['A', 'C']), ('T1', ['A', 'B']), ('T2', ['B', 'D']))
    tasks = [{'question_id': 'QE', 'direction_id': 'DTE'}, {'question_id': 'Q1', 'direction_id': 'DT1'},
             {'question_id': 'Q2', 'direction_id': 'DT2'}]
    rec = {'question_id': 'Q1', 'a': 'A', 'b': 'C', 'link': 'x', 'recalled_by': [], 'point_id': 'P9'}
    edges = lambda deps, existing=(): [(e['before_target'], e['after_target'])
                                       for e in pre.order_edges(brief, tasks, [rec], [], list(existing), deps)[1]]
    assert edges(None) == edges({}) == edges({'QE': [], 'Q1': [], 'Q2': []}) == [('TE', 'T1')]
    # the existence question itself waits for the question that presupposes it: no edge the other way
    assert edges({'QE': ['Q1']}) == []
    # ... also through another goal: QE waits for Q2, and T2 comes after T1 by a map edge
    assert edges({'QE': ['Q2']}, [{'before_target': 'T1', 'after_target': 'T2', 'relation_id': 'R'}]) == []
    assert edges({'QE': ['Q2']}) == [('TE', 'T1')]
    # a prerequisite in the same direction as the edge is no cycle
    assert edges({'Q1': ['QE']}) == [('TE', 'T1')]
