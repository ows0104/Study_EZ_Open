"""Main-Quiz v6 (`map-tree/6`): 형식 검사·등급·순서·조립·결과 대조. 합성 문항만 쓴다(모델·DB·그림 처리 없음)."""
import copy

import pytest

from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots import mcq, order as order_contract
from studyez_contracts.roots.validate import validate_document

SHA = {'S1': 'a' * 64, 'S2': 'b' * 64}
SOURCES = [{'source_id': 'S1', 'label': 'notes.pdf', 'sha256': SHA['S1'], 'kind': 'notes', 'page_count': 30},
           {'source_id': 'S2', 'label': 'jokbo.pdf', 'sha256': SHA['S2'], 'kind': 'exam', 'page_count': 5}]
ITEMS = {'S2:2025-가-1': {'item_id': 'S2:2025-가-1', 'source_id': 'S2', 'year': '2025', 'professor': '가', 'number': '1', 'pages': [1, 2], 'own': True},
         'S2:2024-가-3': {'item_id': 'S2:2024-가-3', 'source_id': 'S2', 'year': '2024', 'professor': '가', 'number': '3', 'pages': [3], 'own': True},
         'S2:2020-나-7': {'item_id': 'S2:2020-나-7', 'source_id': 'S2', 'year': '2020', 'professor': '나', 'number': '7', 'pages': [4], 'own': False}}


def q(i, form='basic', question=None, answers=('답',), page=5, pre=(), exam=(), forecast='', emphasis=(), options=(), explanation=''):
    return {'id': f'Q{i:03d}', 'format': form, 'question': question or f'문항 {i}의 발문은?', 'answers': list(answers), 'options': list(options),
            'explanation': explanation, 'learning_page': page, 'prerequisites': [f'Q{p:03d}' for p in pre], 'exam': list(exam), 'forecast': forecast,
            'emphasis': [{'kind': k, 'page': p} for k, p in emphasis], 'image': None}


def questions():
    return [
        q(1, page=20),                                                        # 뿌리. 쪽은 뒤(20)인데 2·3이 딛는다
        q(2, 'list', answers=('가', '나'), page=3, pre=(1,), exam=('S2:2025-가-1', 'S2:2024-가-3')),   # 올해 교수 두 해 → Must-Know
        q(3, 'cloze', question='세포는 {핵}과 {세포질}로 나뉜다', answers=(), page=4, pre=(1,)),
        q(4, 'ox', answers=('X',), page=6, explanation='이유는 이렇다.', forecast='시험에 냅니다'),
        q(5, 'sequence', answers=('하나', '둘', '셋'), page=7, pre=(6,)),       # 5 ↔ 6 돌고 도는 선행
        q(6, 'mcq', answers=('2',), page=8, pre=(5,), options=({'id': '1', 'text': '오답'}, {'id': '2', 'text': '정답'})),
        q(7, page=None, exam=('S2:2020-나-7',)),                               # 족보에만 있는 문항
        q(8, page=9, emphasis=(('professor_remark', 9),)),
    ]


def build(qs=None, marked=None, stimuli=None):
    return v6.assemble(subject='과목', run_id='260101_01', title='합성 강의', revision='auto-' + '0' * 32, sources=SOURCES, scope='S1은 필기다.',
                       questions=qs or questions(), items=ITEMS, stimuli=stimuli, marked=marked)


def test_a_case_question_takes_the_tier_of_the_question_it_stands_on():
    rule, case, plain = q(1, page=3, forecast='이건 꼭 냅니다'), {**q(2, page=3, pre=(1,)), 'case': True}, q(3, page=3, pre=(1,))
    rows = v6.tiers([rule, case, plain], ITEMS)
    assert rows['Q001']['tier'] == 'Essential' and (rows['Q002']['tier'], rows['Q002']['rule']) == ('Essential', 'case')
    assert rows['Q003']['tier'] == 'Optional'                                             # 증례가 아니면 위에서 내려받지 않는다
    assert not v6.question_errors([rule, case, plain], set(ITEMS), {'S1': 20})
    assert v6.question_errors([{**plain, 'case': 'yes'}], set(ITEMS), {'S1': 20})
    marked = {'pages': [{'source_id': 'S1', 'pages': [9]}], 'instruction': {'quote': '별표만'}}
    off = v6.tiers([q(1, page=9), {**q(2, page=3, pre=(1,)), 'case': True}], ITEMS, marked)
    assert off['Q001']['tier'] == 'Core' and off['Q002']['tier'] == 'Optional'            # 족집게형 강의의 짚지 않은 쪽은 오르지 않는다


def test_assembled_document_is_a_valid_roots_document_without_a_concept_map():
    result = build()
    doc = result['document']
    assert validate_document(doc) == doc
    assert doc['concept_map'] == 'none' and doc['generation_policy'] == 'root-generation/4'
    assert len(doc['tasks']) == 8 and len(doc['review']['targets']) == 8          # 문항을 빼지 않는다
    assert v6.bank_errors(doc) == []                                              # 선행이 뒤쪽 쪽에 있는 줄은 오류가 아니다
    forms = {x['question_id']: x['format'] for x in doc['bank_snapshot']['questions']}
    assert forms['Q005'] == 'list' and forms['Q006'] == 'mcq' and forms['Q003'] == 'cloze'
    by = {x['question_id']: x for x in doc['bank_snapshot']['questions']}
    assert by['Q003']['answer_units'] == ['핵', '세포질'] and by['Q003']['question'].count('{') == 2
    assert by['Q002']['source_refs'] == [{'source_id': 'S1', 'locator': 'p.3'}, {'source_id': 'S2', 'locator': 'p.1'},
                                         {'source_id': 'S2', 'locator': 'p.2'}, {'source_id': 'S2', 'locator': 'p.3'}]
    assert by['Q007']['source_refs'] == [{'source_id': 'S2', 'locator': 'p.4'}] and 'learning_page' not in by['Q007']


def test_order_pulls_a_later_page_prerequisite_forward_and_skips_only_the_cyclic_line():
    ids, skipped = v6.order(questions())
    assert ids.index('Q001') < ids.index('Q002') < ids.index('Q003')              # 20쪽의 Q001이 3쪽 문항 앞으로 온다
    assert skipped == [('Q006', 'Q005')] and ids.index('Q006') < ids.index('Q005')  # 쪽이 낮은 Q005부터 놓고 그 한 줄만 건너뛴다
    assert ids[-1] == 'Q007' and sorted(ids) == sorted(x['id'] for x in questions())
    doc = build()['document']
    assert [t['question_id'] for t in doc['tasks']] == ids
    kept = {x['question_id']: x['prerequisites'] for x in doc['bank_snapshot']['questions']}
    assert kept['Q005'] == ['Q006'] and kept['Q006'] == []


def test_tiers_use_fact_basis_decay_carry_and_marked_pages():
    rows = v6.tiers(questions(), ITEMS)
    assert rows['Q002']['tier'] == 'Essential' and rows['Q004']['tier'] == 'Essential'   # 올해 교수 두 해 / 교수의 예고
    assert rows['Q001']['tier'] == 'Core' and rows['Q001']['rule'] == 'carries'          # Must-Know가 딛고 선 문항은 한 단 아래
    assert rows['Q007']['tier'] == 'Optional' and rows['Q008']['tier'] == 'Important'    # 다른 교수 족보 0.5 / 교수 설명 1.0
    assert v6.tiers(questions(), ITEMS, carry=False)['Q001']['tier'] == 'Optional'       # 보통 강의의 Optional은 그대로 둔다
    only_other = {'S2:2020-나-7': ITEMS['S2:2020-나-7']}
    lone = [q(7, page=None, exam=('S2:2020-나-7',)), q(8, page=9)]
    assert v6.tiers(lone, only_other)['Q007']['tier'] == 'Core'                          # 올해 교수 문항이 없으면 올해 것처럼
    marked = {'exclusive': True, 'pages': [{'source_id': 'S1', 'pages': [9]}]}
    with_mark = v6.tiers(lone, only_other, marked)
    assert with_mark['Q007']['tier'] == 'Optional' and with_mark['Q008']['tier'] == 'Core' and with_mark['Q008']['rule'] == 'marked_page'
    # 족집게형 강의의 짚지 않은 쪽: Optional이 기본이다. 강조 표시로는 오르지 않고, 교수의 말·올해 족보·짚은 쪽이 딛고 선 문항만 오른다.
    off = [q(1, page=3, emphasis=(('learning_objective', 3), ('professor_remark', 3), ('writer_stamp', 3))),   # 강조가 셋이어도
           q(2, page=4, forecast='이건 꼭 냅니다'), q(3, page=5, exam=('S2:2025-가-1',)),
           q(4, page=6), q(5, page=9, pre=(4,)), q(6, page=7, exam=('S2:2020-나-7',))]
    got = v6.tiers(off, ITEMS, marked)
    assert (got['Q001']['tier'], got['Q001']['rule']) == ('Optional', 'off_marked')
    assert got['Q002']['tier'] == 'Essential' and got['Q003']['tier'] == 'Core'           # 교수의 말 / 올해 담당 교수의 족보
    assert got['Q005']['tier'] == 'Core' and (got['Q004']['tier'], got['Q004']['rule']) == ('Important', 'carries')   # 짚은 쪽이 딛고 선 문항
    assert got['Q006']['tier'] == 'Optional'                                              # 다른 교수의 족보는 참고로만
    assert v6.marked_record({'marked_pages': {**marked, 'exclusive': False}}) is None and v6.marked_pages(marked) == [9]


def test_slide_emphasis_is_ignored_when_most_questions_carry_it():
    few = [q(1, emphasis=(('slide_emphasis', 5),)), q(2), q(3), q(4)]
    many = [q(i, emphasis=(('slide_emphasis', 5),)) for i in range(1, 5)]
    assert v6.tiers(few, {})['Q001']['tier'] == 'Important' and v6.tiers(many, {})['Q001']['tier'] == 'Optional'
    assert v6.tiers([q(1, emphasis=(('learning_objective', 5),))], {})['Q001']['tier'] == 'Important'   # 학습목표는 1.0점


@pytest.mark.parametrize('change,word', [
    (lambda x: x[0].update(answers=['가', '나']), 'basic'),
    (lambda x: x[1].update(answers=['가, 나']), 'list'),
    (lambda x: x[2].update(question='빈칸이 없다'), 'cloze'),
    (lambda x: x[3].update(answers=['거짓']), 'ox'),
    (lambda x: x[5].update(answers=['정답']), 'mcq'),
    (lambda x: x[0].update(prerequisites=['Q099']), 'prerequisites'),
    (lambda x: x[1].update(exam=['S2:없는-문항']), 'exam'),
    (lambda x: x[0].update(learning_page=31), 'learning_page'),
    (lambda x: x[7].update(learning_page=None), 'learning_page'),
    (lambda x: x[0].update(image={'source_id': 'S1', 'page': 2, 'crop': [0.5, 0.1, 0.4, 0.9]}), 'image'),
    (lambda x: x[0].pop('forecast'), '형식'),
])
def test_format_check_names_the_question_and_never_drops_it(change, word):
    qs = questions()
    change(qs)
    found = v6.question_errors(qs, set(ITEMS), {'S1': 30, 'S2': 5})
    assert len(found) == 1 and word in ' '.join(next(iter(found.values())))
    with pytest.raises(ValueError):
        build(qs)


def test_normalize_fills_nulls_without_changing_meaning():
    one = q(1)
    one.update(forecast=None, emphasis=None, question=' 문항? ')
    assert sorted(v6.normalize(one)) == ['emphasis', 'forecast', 'question'] and one['forecast'] == '' and one['question'] == '문항?'
    assert v6.question_errors([one], set(), {'S1': 30}) == {}


def test_ids_that_differ_only_in_digits_are_padded_with_their_references():
    # 2026-12-01 시험: 채우기가 Q65~Q84로 써서 강의 전체가 형식 검사에서 멈췄다.
    qs = [q(1), q(2), q(3)]
    qs[1]['id'], qs[2]['id'] = 'Q2', 'Q03'
    qs[2]['prerequisites'] = ['Q2', 'Q001']
    assert v6.pad_ids(qs) == {'Q2': 'Q002', 'Q03': 'Q003'}
    assert [x['id'] for x in qs] == ['Q001', 'Q002', 'Q003'] and qs[2]['prerequisites'] == ['Q002', 'Q001']
    assert v6.question_errors(qs, set(), {'S1': 30}) == {} and v6.pad_ids(qs) == {}
    clash = [q(1), q(2)]
    clash[1]['id'] = 'Q1'                              # 맞추면 Q001과 겹친다: 건드리지 않고 형식 오류로 남긴다
    assert v6.pad_ids(clash) == {} and 'Q1' in v6.question_errors(clash, set(), {'S1': 30})


def result_of(built, qs):
    return {'brief': {}, 'document': built['document'], 'sourceAudit': {}, 'medical': v6.medical([], set()), 'validation': {},
            'manifest': {'pipelineVersion': v6.POLICY, 'v6': {'questions': qs, 'examItems': ITEMS, 'marked': None}}}


PACKET = {'revision': 'auto-' + '0' * 32, 'subject': '과목', 'runId': '260101_01',
          'sources': [{'id': 'S1', 'sha256': SHA['S1']}, {'id': 'S2', 'sha256': SHA['S2']}]}


def test_server_reassembles_the_document_from_the_submitted_questions():
    qs = questions()
    result = result_of(build(qs), qs)
    assert v6.validate_result(result, PACKET) is result['document']
    raised = copy.deepcopy(result)                      # 러너가 등급만 올려 보낸 문서는 받지 않는다
    next(x for x in raised['document']['bank_snapshot']['questions'] if x['question_id'] == 'Q008').update(tier='Essential', importance=5)
    with pytest.raises(ValueError):
        v6.validate_result(raised, PACKET)
    added = copy.deepcopy(result)                       # 보낸 문항과 문서의 문항이 다르면 받지 않는다
    added['manifest']['v6']['questions'] = added['manifest']['v6']['questions'] + [q(9)]
    with pytest.raises(ValueError):
        v6.validate_result(added, PACKET)
    with pytest.raises(ValueError):
        v6.validate_result(result, {**PACKET, 'sources': [{'id': 'S1', 'sha256': 'c' * 64}]})
    with pytest.raises(ValueError):
        v6.validate_result({**result, 'manifest': {**result['manifest'], 'pipelineVersion': 'root-generation/5'}}, PACKET)


COVER = {'exam': [{'item_id': 'S2:2025-가-1', 'link': '정답의 연결', 'asked_by': ['Q002'], 'outside': '',
                   'twists': [{'option': '③ 꺾은 선지', 'link': '바로 세운 연결', 'asked_by': ['Q001', 'Q2', 'Q099']},
                              {'option': '④ 또 꺾은 선지', 'link': '같은 문항', 'asked_by': ['Q001']}]},
                  {'item_id': 'S2:없는-문항', 'twists': [{'option': '①', 'link': '', 'asked_by': ['Q003']}]}, '모양이 다른 줄'],
         'others': [{'item_ids': ['S2:2020-나-7', 'S2:없는-해'], 'link': '다른 교수의 정답', 'asked_by': ['Q006', 'Q007'], 'outside': '',
                     'twists': [{'option': '② 다른 해의 꺾은 선지', 'link': '', 'asked_by': ['Q003', 'Q005']}]}],
         'marks': [{'id': 'M01', 'what': '도장이 붙은 내용', 'asked_by': ['Q005', 'Q008']}, {'id': 'M02', 'what': '', 'asked_by': ['Q006']},
                   {'id': 'M09', 'what': '자리를 모르는 도장', 'asked_by': ['Q006']}],
         'remarks': [{'quote': '이건 기억하세요', 'page': 9, 'asked_by': ['Q004', 'Q006', 'Q008']}]}
MARKS = [{'id': 'M01', 'stamp': 'B', 'label': '중요!', 'page': 7, 'box': [0, 0, 0.1, 0.1]}, {'id': 'M02', 'stamp': 'A', 'label': '족보!', 'page': 8, 'box': [0, 0, 0.1, 0.1]}]


def test_cover_links_count_as_basis_only_when_the_cover_is_given():
    """cover-basis/1 (docs/changes/2026-12-02-v6-cover-basis): 채우기가 적은 꺾은 선지·도장·교수의 말이 등급 근거가 된다."""
    qs = questions()
    before, after = v6.tiers(qs, ITEMS, carry=False), v6.tiers(qs, ITEMS, carry=False, cover=COVER, marks=MARKS)
    assert before == v6.tiers(qs, ITEMS, carry=False, cover=None)                      # cover가 없으면 앞선 계산 그대로
    kinds = lambda row: sorted(b['kind'] for b in row['basis'])                         # noqa: E731
    # 올해 교수가 꺾은 선지: 1점 → Important. 같은 족보 문항의 선지 둘이 걸려도 한 번만 센다.
    assert (before['Q001']['tier'], after['Q001']['tier'], after['Q001']['score']) == ('Optional', 'Important', 1.0)
    assert kinds(after['Q001']) == ['exam_twist'] and after['Q001']['basis'][0]['quote'] == '③ 꺾은 선지'
    # 그 족보 문항을 이미 적은 문항(Q002, cover에는 Q2)은 정답으로도 꺾은 선지로도 또 세지 않는다. 없는 문항·없는 족보 문항은 건너뛴다.
    assert after['Q002'] == before['Q002'] and 'Q099' not in after
    # 정답이 말한 연결을 묻는 문항: exam에 적지 않았어도 그 족보 문항을 적은 것으로 센다(올해 교수 2점, 다른 교수 0.5점).
    own_answer = v6.tiers(qs, ITEMS, carry=False, cover={'exam': [{'item_id': 'S2:2025-가-1', 'asked_by': ['Q001'], 'twists': []}]})['Q001']
    assert (own_answer['tier'], own_answer['score'], own_answer['basis'][0]['year']) == ('Core', 2.0, 2025)
    assert after['Q007'] == before['Q007'] and 'other_exam' in kinds(after['Q006'])     # Q007은 그 문항을 exam에 이미 적었다
    # 다른 교수의 꺾은 선지: 0.5점. 혼자서는 Optional, 도장(0.5)과 합치면 Important.
    assert (after['Q003']['tier'], after['Q003']['score'], kinds(after['Q003'])) == ('Optional', 0.5, ['other_exam_twist'])
    assert (after['Q005']['tier'], after['Q005']['score'], kinds(after['Q005'])) == ('Important', 1.0, ['other_exam_twist', 'writer_stamp'])
    assert after['Q005']['basis'][1]['refs'] == [{'source_id': 'S1', 'pages': [7]}]     # 도장의 쪽은 marks.json에서 읽는다
    # 교수의 말: 예고가 있는 문항(Q004)과 이미 그 강조를 적은 문항(Q008)에는 더하지 않는다. 내용 없는 도장·자리 모르는 도장도.
    assert after['Q004'] == before['Q004'] and kinds(after['Q006']) == ['other_exam', 'professor_remark']
    assert kinds(after['Q008']) == ['professor_remark', 'writer_stamp'] and after['Q008']['tier'] == 'Core'
    # few-own/1: 올해 교수가 낸 해가 한 해뿐인 편에서는 그 교수의 족보를 1.5배로 세고, 「족보」 도장이 0.5점을 더 받는다(도장 0.5 + 0.5).
    links = {'exam': [{'item_id': 'S2:2025-가-1', 'asked_by': ['Q005'], 'twists': [{'option': '③', 'link': '', 'asked_by': ['Q006']}]}],
             'others': [{'item_ids': ['S2:2020-나-7'], 'asked_by': [], 'twists': [{'option': '②', 'link': '', 'asked_by': ['Q003']}]}],
             'marks': [{'id': 'M02', 'what': '족보 도장이 붙은 내용', 'asked_by': ['Q001']}, {'id': 'M01', 'what': '중요 도장이 붙은 내용', 'asked_by': ['Q003']}]}
    one_year = {k: v for k, v in ITEMS.items() if k != 'S2:2024-가-3'}                 # 올해 교수는 2025 한 해만
    few, many = (v6.tiers(qs, one_year, carry=False, cover=links, marks=MARKS), v6.tiers(qs, ITEMS, carry=False, cover=links, marks=MARKS))
    assert (few['Q005']['score'], many['Q005']['score']) == (3.0, 2.0)                   # 정답으로 낸 연결: 3점
    assert (few['Q006']['score'], few['Q006']['tier'], many['Q006']['score']) == (1.5, 'Core', 1.0)   # 꺾은 선지: 1.5점
    assert (few['Q002']['score'], many['Q002']['score']) == (3.0, 4.0)                   # 문항이 exam에 적은 것도 같은 값(한 해 3점 / 두 해 4점)
    # 올해 교수의 족보는 두 해까지만 센다: 세 해를 내도 4점에서 멈춘다. cover 없이 조립하면 앞선 계산(해마다 2점) 그대로.
    three = {**ITEMS, 'S2:2023-가-9': {**ITEMS['S2:2024-가-3'], 'item_id': 'S2:2023-가-9', 'year': '2023'}}
    cited = [q(1, exam=('S2:2025-가-1', 'S2:2024-가-3', 'S2:2023-가-9'))]
    assert (v6.tiers(cited, three, cover={})['Q001']['score'], v6.tiers(cited, three)['Q001']['score']) == (4.0, 6.0)
    assert (few['Q001']['tier'], few['Q001']['score'], kinds(few['Q001'])) == ('Important', 1.0, ['exam_stamp', 'writer_stamp'])
    assert (many['Q001']['tier'], many['Q001']['score']) == ('Optional', 0.5)           # 두 해 이상 낸 교수의 편에서는 도장에 더하지 않는다
    assert (few['Q003']['score'], few['Q007']['score']) == (1.0, 0.5)                   # 다른 교수의 꺾은 선지(0.5)+「중요!」 도장(0.5), 다른 교수의 정답 0.5 그대로
    assert v6.tiers(qs, one_year, carry=False)['Q002']['score'] == 2.0                   # cover 없이 조립하면 앞선 계산 그대로
    on_marked = {'pages': [{'source_id': 'S1', 'pages': [20]}], 'instruction': {'quote': '별표만'}}
    marked_few = v6.tiers(qs, one_year, on_marked, carry=False, cover=links, marks=MARKS)
    assert marked_few['Q005']['score'] == 3.0 and 'exam_stamp' in kinds(marked_few['Q001']) and marked_few['Q001']['score'] == 0.5   # 족집게형: 족보는 올리고 도장은 그대로
    # 족집게형 강의의 짚지 않은 쪽은 꺾은 선지로 오르지 않는다.
    marked = {'pages': [{'source_id': 'S1', 'pages': [9]}], 'instruction': {'quote': '별표만'}}
    assert v6.tiers(qs, ITEMS, marked, carry=False, cover=COVER, marks=MARKS)['Q001']['tier'] == 'Optional'
    # no-own/2: 올해 교수 문항이 하나도 없으면 가장 최근 해만 올해 것처럼(정답 2·꺾은 선지 1), 그 앞의 해들은 정답 1·꺾은 선지 0.5.
    none_own = {'S2:2025-나-1': {**ITEMS['S2:2020-나-7'], 'item_id': 'S2:2025-나-1', 'year': '2025'}, 'S2:2020-나-7': ITEMS['S2:2020-나-7'],
                'S2:2019-나-2': {**ITEMS['S2:2020-나-7'], 'item_id': 'S2:2019-나-2', 'year': '2019'}}
    asked = [q(1, exam=('S2:2025-나-1',)), q(2, exam=('S2:2020-나-7', 'S2:2019-나-2')), q(3), q(4), q(5, exam=('S2:2025-나-1', 'S2:2020-나-7'))]
    twists = {'others': [{'item_ids': ['S2:2025-나-1'], 'asked_by': [], 'twists': [{'option': '①', 'link': '', 'asked_by': ['Q003']}]},
                         {'item_ids': ['S2:2020-나-7', 'S2:2019-나-2'], 'asked_by': [], 'twists': [{'option': '②', 'link': '', 'asked_by': ['Q004']}]}]}
    got = v6.tiers(asked, none_own, carry=False, cover=twists)
    assert [got[f'Q00{n}']['score'] for n in (1, 2, 3, 4, 5)] == [2.0, 1.0, 1.0, 0.5, 3.0]   # 앞의 해들은 몇 해여도 한 번만 센다
    assert [x['score'] for x in v6.tiers(asked, none_own, carry=False).values()] == [2.0, 4.0, 0.0, 0.0, 4.0]   # cover 없이는 앞선 계산(전부 올해 것처럼)


def test_a_lecture_without_this_years_professor_counts_emphasis_more():
    """no-own-emphasis/1 (docs/changes/2026-12-08-v6-no-jokbo-emphasis): 올해 교수 족보 문항이 없는 편에서만
    교수의 말 1.5·슬라이드 강조 1.5·「중요」 도장 1점(도장 0.5 + 0.5)."""
    other = {'S2:2020-나-7': ITEMS['S2:2020-나-7']}                                     # 다른 교수 족보뿐
    qs = [q(1, page=5, emphasis=(('professor_remark', 5),)), q(2, page=6, emphasis=(('slide_emphasis', 6),)),
          q(3, page=7), q(4, page=8), q(5, page=9), q(6, page=10), q(7, page=11)]
    marks = [{'id': 'M01', 'stamp': 'A', 'label': '중     요', 'page': 7, 'box': [0, 0, 0.1, 0.1]},
             {'id': 'M02', 'stamp': 'B', 'label': '족보!', 'page': 8, 'box': [0, 0, 0.1, 0.1]}]
    cover = {'marks': [{'id': 'M01', 'what': '중요 도장이 붙은 내용', 'asked_by': ['Q003']},
                       {'id': 'M02', 'what': '족보 도장이 붙은 내용', 'asked_by': ['Q004']}]}
    before = v6.tiers(qs, other, carry=False, cover=cover, marks=marks)
    after = v6.tiers(qs, other, carry=False, cover=cover, marks=marks, no_own=True)
    assert [before[f'Q00{n}']['score'] for n in (1, 2, 3, 4)] == [1.0, 1.0, 0.5, 0.5]
    assert [after[f'Q00{n}']['score'] for n in (1, 2, 3, 4)] == [1.5, 1.5, 1.0, 0.5]   # 「족보」 도장은 그대로
    assert [after[f'Q00{n}']['tier'] for n in (1, 2, 3)] == ['Core', 'Core', 'Important']
    assert sorted(b['kind'] for b in after['Q003']['basis']) == ['important_stamp', 'writer_stamp']
    assert v6.tiers(qs, {}, carry=False, cover=cover, marks=marks, no_own=True) == after   # 족보가 아예 없는 편도 같다
    # 올해 교수 문항이 있는 편·족집게형 강의·cover 없이 조립한 결과는 앞선 계산 그대로다.
    assert v6.tiers(qs, ITEMS, carry=False, cover=cover, marks=marks, no_own=True) == v6.tiers(qs, ITEMS, carry=False, cover=cover, marks=marks)
    marked = {'pages': [{'source_id': 'S1', 'pages': [5, 6, 7]}], 'instruction': {'quote': '별표만'}}
    assert v6.tiers(qs, other, marked, carry=False, cover=cover, marks=marks, no_own=True) == v6.tiers(qs, other, marked, carry=False, cover=cover, marks=marks)
    assert v6.tiers(qs, other, carry=False, no_own=True) == v6.tiers(qs, other, carry=False)
    # 슬라이드 강조가 흔한 편(30% 넘게)은 0점 그대로다.
    common = [q(n, page=n, emphasis=(('slide_emphasis', n),)) for n in range(1, 4)] + [q(4, page=4)]
    assert v6.tiers(common, other, carry=False, cover={}, no_own=True)['Q001']['score'] == 0.0
    # 서버는 결과의 emphasisBasis가 있을 때만 이렇게 다시 조립해 대조한다.
    built = v6.assemble(subject='과목', run_id='260101_01', title='합성 강의', revision='auto-' + '0' * 32, sources=SOURCES, scope='S1은 필기다.',
                        questions=qs, items=other, cover=cover, marks=marks, no_own=True)
    result = result_of(built, qs)
    result['manifest']['v6'].update(examItems=other, cover=cover, writerMarks=marks, coverBasis=v6.COVER_BASIS, emphasisBasis=v6.NO_OWN_EMPHASIS)
    assert v6.validate_result(result, PACKET) is result['document']
    for change in ({'emphasisBasis': None}, {'emphasisBasis': 'no-own-emphasis/9'}, {'coverBasis': None}):
        with pytest.raises(ValueError):
            v6.validate_result({**result, 'manifest': {**result['manifest'], 'v6': {**result['manifest']['v6'], **change}}}, PACKET)


def test_server_reassembles_with_the_cover_only_when_the_result_says_so():
    qs = questions()
    plain = result_of(build(qs), qs)
    built = v6.assemble(subject='과목', run_id='260101_01', title='합성 강의', revision='auto-' + '0' * 32, sources=SOURCES, scope='S1은 필기다.',
                        questions=qs, items=ITEMS, cover=COVER, marks=MARKS)
    result = result_of(built, qs)
    result['manifest']['v6'].update(cover=COVER, writerMarks=MARKS, coverBasis=v6.COVER_BASIS)
    doc = v6.validate_result(result, PACKET)
    assert validate_document(doc) == doc and doc != plain['document']
    by = {x['question_id']: x for x in doc['bank_snapshot']['questions']}
    was = {x['question_id']: x for x in plain['document']['bank_snapshot']['questions']}
    assert (was['Q006']['tier'], by['Q006']['tier']) == ('Optional', 'Core')    # 교수의 말(1) + 다른 교수가 정답으로 낸 족보(0.5)
    assert [b['kind'] for b in built['table']['questions']['Q001']['basis']] == ['exam_twist']
    exam = next(x for x in doc['review']['targets'] if x['target_id'] == 'T001')['importance']['exam']   # 목표의 시험 축에 족보 근거로 보인다
    assert exam['status'] == 'supported' and exam['evidence'][0]['kind'] == 'observed_exam' and 'exam_twist' in exam['evidence'][0]['reason']
    unmarked = copy.deepcopy(result)                       # 표시 없이 cover로 올린 등급은 받지 않는다
    del unmarked['manifest']['v6']['coverBasis']
    with pytest.raises(ValueError):
        v6.validate_result(unmarked, PACKET)
    with pytest.raises(ValueError):
        v6.validate_result({**result, 'manifest': {**result['manifest'], 'v6': {**result['manifest']['v6'], 'coverBasis': 'cover-basis/9'}}}, PACKET)
    assert v6.validate_result(plain, PACKET) is plain['document']    # 표시가 없는 앞선 결과는 그대로 통과한다


def test_choices_order_and_review_notes_become_the_existing_assets():
    qs = questions()
    doc = build(qs)['document']
    choices = {'Q001': {'choices': [{'id': 'A', 'text': '답'}, {'id': 'B', 'text': '다른 것'}, {'id': 'C', 'text': '또 다른 것'}], 'correct_ids': ['A'],
                        'wrong': {'B': {'from': 'lecture', 'exam': '', 'why_wrong': '다른 자리의 답이다.'},
                                  'C': {'from': 'made', 'exam': '', 'why_wrong': '이 질문의 답이 아니다.'}}}}
    asset = v6.mcq_asset(doc, choices)
    mcq.validate_v2(asset, doc)
    assert list(asset['questions']) == ['Q001'] and [w['source'] for w in asset['questions']['Q001']['wrong']] == ['lecture', 'made']
    ordered = v6.order_asset(doc, qs)
    order_contract.validate(ordered, doc)
    assert ordered['questions']['Q005']['order'] == [0, 1, 2]
    notes = v6.medical([{'id': 'Q001', 'kind': 'current', 'note': '현재 의학: 다르다.', 'where': 'S1 p.5'}, {'id': 'Q099', 'kind': 'wrong', 'note': 'x'},
                        {'id': 'Q002', 'kind': 'style', 'note': 'x'}], {x['id'] for x in qs})
    assert notes['reviews'] == [{'question_id': 'Q001', 'verdict': 'doubt', 'kind': 'current',
                                 'note': '[현재 의학과 다름] 현재 의학: 다르다. (S1 p.5)', 'suggested_answer': ''}]


def test_writer_lines_named_by_the_fill_count_as_writer_marks():
    """writer-lines/1 (docs/changes/2026-12-02-v6-writer-lines): 코드가 찾은 밑줄·형광펜 쪽을 채우기가 문항에 이으면 writer_mark(바닥 Important)다."""
    qs = questions() + [q(9, page=11, emphasis=(('writer_mark', 11),))]
    lines = [{'id': 'L01', 'page': 20, 'texts': ['밑줄 친 글자']}, {'id': 'L02', 'page': 11, 'texts': ['형광펜']}]
    cover = {'lines': [{'id': 'L01', 'asked_by': ['Q1', 'Q099']}, {'id': 'L02', 'asked_by': ['Q009']}, {'id': 'L09', 'asked_by': ['Q003']}, 'x']}
    before, after = v6.tiers(qs, ITEMS, carry=False, cover={}), v6.tiers(qs, ITEMS, carry=False, cover=cover, lines=lines)
    assert (before['Q001']['tier'], after['Q001']['tier'], after['Q001']['rule']) == ('Optional', 'Important', 'floor')
    assert after['Q001']['basis'] == [{'kind': 'writer_mark', 'refs': [{'source_id': 'S1', 'pages': [20]}], 'quote': '', 'reason': 'writer_mark', 'year': None}]
    assert after['Q009'] == before['Q009']                                   # 문항이 이미 적은 표시는 다시 더하지 않는다
    assert after['Q003'] == before['Q003'] and 'Q099' not in after           # 코드가 찾지 않은 쪽(L09)·없는 문항은 건너뛴다
    assert v6.tiers(qs, ITEMS, carry=False, cover=cover) == before           # 쪽 목록 없이는 더하지 않는다
    # 족집게형 강의의 짚지 않은 쪽은 밑줄·형광펜으로 오르지 않는다.
    marked = {'pages': [{'source_id': 'S1', 'pages': [9]}], 'instruction': {'quote': '별표만'}}
    assert v6.tiers(qs, ITEMS, marked, carry=False, cover=cover, lines=lines)['Q001']['tier'] == 'Optional'
    # 서버는 결과에 실린 쪽 목록(writerLines)으로 다시 조립해 대조한다.
    built = v6.assemble(subject='과목', run_id='260101_01', title='합성 강의', revision='auto-' + '0' * 32, sources=SOURCES, scope='S1은 필기다.',
                        questions=qs, items=ITEMS, cover=cover, lines=lines)
    result = result_of(built, qs)
    result['manifest']['v6'].update(cover=cover, writerLines=lines, coverBasis=v6.COVER_BASIS)
    assert v6.validate_result(result, PACKET) is result['document']
    dropped = copy.deepcopy(result)
    del dropped['manifest']['v6']['writerLines']
    with pytest.raises(ValueError):
        v6.validate_result(dropped, PACKET)


# ── 짚은 쪽에도 있는 연결(marked-links/1, docs/changes/2026-12-22-marked-page-links) ─────────────────
MARKED15 = {'exclusive': True, 'pages': [{'source_id': 'S1', 'pages': [15]}], 'instruction': {'quote': '별표만'}}
EPIBLAST = [q(1, question='두겹배아원반의 두 층 중 배아 본체의 기원이 되는 층은?', answers=('위판(epiblast)',), page=14),
            q(2, 'list', question='창자배형성 때 위판(epiblast)은 배아 본체의 어떤 배엽을 만드는가?', answers=('외배엽', '중배엽', '내배엽'), page=14,
              explanation='외배엽(ectoderm)·중배엽(mesoderm)·내배엽(endoderm)이 모두 위판에서 나온다.'),
            q(3, question='초기 양막공간의 지붕 쪽을 이루는 세포는?', answers=('양막모세포(amnioblast)',), page=16),
            q(4, 'list', question='두겹배아원반을 이루는 두 층은?', answers=('위판', '아래판'), page=15)]
PAGE15 = '1. 발생 2주 배아: 두겹배아원반(bilaminar germ disc) Two germ layers (inner mass, embryoblast): epiblast (위판): 외배엽이 됨 hypoblast (아래판): 내배엽이 됨'


def test_marked_links_find_other_page_questions_whose_link_is_on_a_marked_page():
    # 생성발 1 시험 6번: 발생 1~2주 Q031·Q074는 14쪽 문항이라 Optional이었는데, 같은 연결이 짚은 15쪽에 있었다.
    assert v6.marked_links(EPIBLAST, MARKED15, {15: PAGE15}) == {'Q001': [15], 'Q002': [15]}
    assert v6.marked_links(EPIBLAST, None, {15: PAGE15}) == {}                       # 족집게형 강의가 아니면 없다
    english = {15: 'Gastrulation: the epiblast forms the ectoderm, mesoderm and endoderm'}
    assert v6.marked_links(EPIBLAST, MARKED15, english)['Q002'] == [15]              # 한글 답 ↔ 영어 쪽: 같은 편 문항의 「한글(영어)」 짝
    # 답만 있고 발문의 열쇠말이 없는 쪽은 그 연결이 아니다. 여러 쪽에 흩어진 말을 합쳐 맞추지도 않는다.
    two = {**MARKED15, 'pages': [{'source_id': 'S1', 'pages': [15, 18]}]}
    assert v6.marked_links([EPIBLAST[2]], two, {15: '양막모세포', 18: '양막공간 지붕'}) == {}


def test_marked_links_lift_the_question_to_core_and_add_the_marked_page_to_its_citations():
    links = v6.marked_links(EPIBLAST, MARKED15, {15: PAGE15})
    assert v6.tiers(EPIBLAST, ITEMS, MARKED15)['Q002']['rule'] == 'off_marked'
    rows = v6.tiers(EPIBLAST, ITEMS, MARKED15, links=links)
    assert (rows['Q002']['tier'], rows['Q002']['rule']) == ('Core', 'marked_page') and rows['Q003']['rule'] == 'off_marked'
    built = v6.assemble(subject='과목', run_id='260101_01', title='합성 강의', revision='auto-' + '0' * 32, sources=SOURCES, scope='S1은 필기다.',
                        questions=EPIBLAST, items=ITEMS, marked=MARKED15, links=links)
    by = {x['question_id']: x for x in built['document']['bank_snapshot']['questions']}
    assert by['Q002']['source_refs'][:2] == [{'source_id': 'S1', 'locator': 'p.14'}, {'source_id': 'S1', 'locator': 'p.15'}]
    assert by['Q002']['learning_page'] == 14                                           # 문항의 쪽은 그대로다
    result = result_of(built, EPIBLAST)
    result['manifest']['v6'].update(marked=MARKED15, markedLinks=links)
    assert v6.validate_result(result, PACKET) is result['document']
    dropped = copy.deepcopy(result)                        # 표시 없이 올린 등급은 받지 않는다
    del dropped['manifest']['v6']['markedLinks']
    with pytest.raises(ValueError):
        v6.validate_result(dropped, PACKET)
    for bad in ({'Q002': []}, {'Q002': ['15']}, ['Q002']):
        with pytest.raises(ValueError):
            v6.validate_result({**result, 'manifest': {**result['manifest'], 'v6': {**result['manifest']['v6'], 'markedLinks': bad}}}, PACKET)
