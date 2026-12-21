"""map-tree/6 (Main-Quiz v6, docs/changes/2026-12-01-main-quiz-v6-runner): 러너 단계. 합성 PDF와 가짜 모델만 쓴다."""
import hashlib
import json
import sys
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'contracts'))
from runner import root_v6
from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots import map_tree, mcq
from studyez_contracts.roots.automation import packet_hash, validate_result
from studyez_contracts.roots.validate import validate_document
import test_root_front_v3 as t


def packet(tmp_path):
    p = t.server_packet(tmp_path)
    p.update(pipeline=map_tree.PIPELINE6, sourceAssessmentFormat=map_tree.FORMATS[map_tree.PIPELINE6])
    p['inputHash'] = packet_hash(p)
    return p


def q(i, form='basic', answers=('답',), page=1, pre=(), **more):
    return {'id': f'Q{i:03d}', 'format': form, 'question': f'문항 {i}의 발문은?', 'answers': list(answers), 'options': [], 'explanation': '',
            'learning_page': page, 'prerequisites': [f'Q{p:03d}' for p in pre], 'exam': [], 'forecast': '', 'emphasis': [], 'image': None, **more}


AUTHORED = [q(1, page=2), q(2, 'list', ('가', '나'), pre=(1,)), q(3, 'sequence', ('하나', '둘', '셋')), q(4, 'ox', ('O',), explanation='이유.'),
            q(5, image={'source_id': 'S1', 'page': 1, 'crop': [0.1, 0.1, 0.6, 0.5]})]
FILLED = [q(6, pre=(2,), forecast='알아 두세요')]


class Model:
    """단계 이름으로 답한다. `fail`: {단계: 실패할 횟수}. `answers`: 단계별 답을 바꿔 끼운다."""
    def __init__(self, fail=None, answers=None):
        self.calls, self.fail, self.answers, self.tasks = [], dict(fail or {}), dict(answers or {}), {}

    def __call__(self, task, work, label):
        name = label[3:]
        self.calls.append(name)
        self.tasks[name] = task
        self.files = sorted(p.name for p in Path(work).iterdir())
        if self.fail.get(name, 0) > 0:
            self.fail[name] -= 1
            raise RuntimeError('synthetic transport failure')
        value, filename = self.answer(name, Path(work))
        path = Path(work) / filename
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        return {'text': json.dumps({'path': filename, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}),
                'session_id': 'session-' + name, 'duration_ms': 1, 'usage': {'input_tokens': 1}}

    def answer(self, name, work):
        if name in self.answers:
            return self.answers[name]
        if name == 'author':
            return {'questions': json.loads(json.dumps(AUTHORED))}, 'questions.json'
        if name == 'fill':
            return {'exam': [], 'remarks': [], 'roots': [], 'questions': json.loads(json.dumps(FILLED))}, 'cover.json'
        if name == 'choices':
            targets = json.loads((work / 'targets.json').read_text(encoding='utf-8'))['targets']
            return {'choices': [{'id': i, 'skip': '', 'wrong': [{'text': f'{i} 오답 {n}', 'parts': [], 'from': 'made', 'exam': '', 'why_wrong': f'{i} 오답 {n}은 이 질문의 답이 아니다.'}
                                                                   for n in (1, 2, 3)]} for i in targets if i in ('Q001', 'Q006')]}, 'choices.json'
        if name == 'review':
            return {'reviews': [{'id': 'Q001', 'kind': 'current', 'note': '현재 의학: 다르다.', 'where': 'S1 p.2'}],
                    'choices': [{'id': 'Q006', 'text': 'Q006 오답 1', 'reason': '답으로 볼 수 있다.'}]}, 'reviews.json'
        if name.startswith('repair-'):
            wrong = json.loads((work / 'questions.json').read_text(encoding='utf-8'))['questions']
            for one in wrong:
                one['answers'] = one['answers'][:1]
            return {'questions': wrong}, 'repaired.json'
        raise AssertionError(name)


def run(tmp_path, model, p=None):
    out = tmp_path / 'runs' / '_root-generation' / 'gid'
    out.mkdir(parents=True, exist_ok=True)
    p = p or packet(tmp_path)
    return root_v6.Run(p, out, invoke=model).run(), p, out


def test_all_stages_run_once_and_the_result_passes_the_server_check(tmp_path):
    model = Model()
    result, p, out = run(tmp_path, model)
    assert model.calls == ['author', 'fill', 'choices', 'review']                   # 형식 오류가 없으면 수선을 부르지 않는다
    doc = result['document']
    assert validate_document(doc) == doc and validate_result(result, p) is result['document']  # 서버가 보는 검사 그대로
    assert [x['question_id'] for x in doc['bank_snapshot']['questions']] == ['Q001', 'Q002', 'Q003', 'Q004', 'Q005', 'Q006']   # 있는 문항 + 새 문항
    assert doc['concept_map'] == 'none' and doc['revision'] == p['revision'] and doc['exam_date'] == p.get('examDate')
    manifest = result['manifest']
    assert manifest['pipelineVersion'] == 'root-generation/6' and manifest['v6']['authored'] == 5 and manifest['v6']['filled'] == 1
    assert [s['status'] for s in manifest['stages']] == ['completed'] * 5
    by = {x['question_id']: x for x in doc['bank_snapshot']['questions']}
    assert by['Q003']['format'] == 'list' and by['Q006']['tier'] == 'Essential' and by['Q002']['tier'] == 'Core'   # 예고 → 딛고 선 문항은 한 단 아래
    image = by['Q005']['stimuli'][0]                                                 # 쪽 그림에서 잘라 문항 그림으로
    assert image['page'] == 1 and image['source_sha256'] == p['sources'][0]['sha256'] and image['width'] > 0 and image['png_base64']
    # 선지: 검토가 지목한 오답 하나만 빠진다. 자산은 지금 모양이다.
    asset = json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))
    mcq.validate_v2(asset, doc)
    assert sorted(asset['questions']) == ['Q001', 'Q006'] and len(asset['questions']['Q001']['wrong']) == 3 and len(asset['questions']['Q006']['wrong']) == 2
    assert json.loads((out / 'v6' / 'order.json').read_text(encoding='utf-8'))['questions']['Q003']['order'] == [0, 1, 2]
    assert result['medical']['reviews'][0]['note'].startswith('[현재 의학과 다름]')
    # 채우기 과제문은 출제 지시문의 철학·형식·규칙을 그대로 받는다.
    assert '지식은 정보의 연결이다' in model.tasks['fill'] and 'Q006' in model.tasks['fill'] and '짚은 쪽에서만' not in model.tasks['author']
    assert root_v6.OTHERS_LINE in model.tasks['fill']                               # 보통 강의는 다른 교수의 문항도 같은 방법으로 본다
    # 다시 부르면 저장된 결과를 읽는다.
    again = Model()
    assert root_v6.Run(p, out, invoke=again).run() == result and again.calls == []


def test_the_cover_written_by_the_fill_reaches_the_tiers_and_the_server_check(tmp_path):
    """cover-basis/1: 채우기가 적은 꺾은 선지의 이음이 등급 근거가 되고, 서버 대조도 같은 이음으로 다시 조립한다."""
    p = packet(tmp_path)
    out = tmp_path / 'runs' / '_root-generation' / 'gid'
    out.mkdir(parents=True, exist_ok=True)
    job = root_v6.Run(p, out, invoke=Model())
    job.prepare()
    assert job.items == {}                                  # 합성 packet에는 족보가 없다: 모르는 족보 문항의 줄은 건너뛴다
    cover = {'exam': [{'item_id': 'S2:2025-가-1', 'link': '', 'asked_by': [], 'outside': '', 'twists': [{'option': '③ 꺾은 선지', 'link': '', 'asked_by': ['Q003']}]}],
             'others': [], 'remarks': [{'quote': '기억하세요', 'page': 1, 'asked_by': ['Q004']}], 'roots': [], 'questions': json.loads(json.dumps(FILLED))}
    result, p, out = run(tmp_path, Model(answers={'fill': (cover, 'cover.json')}), p)
    v = result['manifest']['v6']
    assert v['coverBasis'] == v6.COVER_BASIS and v['cover']['exam'] == cover['exam'] and v['cover']['others'] == []
    assert v['emphasisBasis'] == v6.NO_OWN_EMPHASIS
    table = result['manifest']['questionImportance']
    assert table['Q003']['basis'] == [] and [b['kind'] for b in table['Q004']['basis']] == ['professor_remark']
    # no-own-emphasis/1: 족보가 없는 편이라 교수의 말이 1.5점(Core)이다.
    assert (table['Q004']['tier'], table['Q004']['score']) == ('Core', 1.5) and table['Q004']['basis'][0]['quote'] == '기억하세요'
    assert validate_result(result, p) is result['document']


def test_one_retry_then_optional_stages_are_recorded_and_skipped(tmp_path):
    model = Model(fail={'author': 1, 'fill': 2, 'choices': 2, 'review': 2})
    result, p, out = run(tmp_path, model)
    assert model.calls == ['author', 'author', 'fill', 'fill', 'choices', 'choices', 'review', 'review']
    stages = {s['name']: s for s in result['manifest']['stages']}
    assert stages['author']['status'] == 'completed' and stages['author']['attempt'] == 2 and len(stages['author']['failures']) == 1
    assert [stages[n]['status'] for n in ('fill', 'choices', 'review')] == ['failed'] * 3 and 'synthetic' in stages['fill']['error']
    assert len(result['document']['tasks']) == 5 and result['manifest']['v6']['filled'] == 0    # 최초 출제 문항은 하나도 안 빠진다
    assert result['manifest']['v6']['medicalReviewed'] is False and result['medical']['reviews'] == []
    assert json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))['questions'] == {}
    assert (out / 'v6' / 'fill.failed-1').exists() and validate_result(result, p) is result['document']


def test_author_failing_twice_stops_and_a_rerun_tries_again(tmp_path):
    p = packet(tmp_path)
    with pytest.raises(root_v6.StageError):
        run(tmp_path, Model(fail={'author': 2}), p)
    out = tmp_path / 'runs' / '_root-generation' / 'gid'
    assert not (out / 'v6' / 'result.json').exists()
    result, _, _ = run(tmp_path, Model(), p)                # 같은 요청으로 다시 돌리면 처음부터 다시 해 본다
    assert len(result['document']['tasks']) == 6


def test_format_errors_go_back_once_and_no_question_is_dropped(tmp_path):
    broken = json.loads(json.dumps(AUTHORED))
    broken[0]['answers'] = ['답', '덧붙인 말']          # basic에 답 둘
    broken[1]['forecast'] = None                       # 뜻이 같은 것은 코드가 맞춘다
    model = Model(answers={'author': ({'questions': broken}, 'questions.json')})
    result, p, out = run(tmp_path, model)
    assert model.calls == ['author', 'fill', 'repair-1', 'choices', 'review']
    check = next(s for s in result['manifest']['stages'] if s['name'] == 'check')
    assert check['repairs'] == [{'attempt': 1, 'questions': ['Q001'], 'returned': ['Q001']}] and check['normalized'] == {'Q002': ['forecast']}
    assert len(result['document']['tasks']) == 6
    assert sorted(p.name for p in (out / 'v6' / 'repair-1').iterdir() if p.is_file()) == ['author-task.md', 'done.json', 'errors.json', 'questions.json', 'repaired.json', 'task.md']


def test_two_digit_ids_from_the_fill_are_padded_by_code_without_a_repair_call(tmp_path):
    filled = json.loads(json.dumps(FILLED))
    filled[0]['id'] = 'Q6'
    model = Model(answers={'fill': ({'exam': [], 'remarks': [], 'roots': [], 'questions': filled}, 'cover.json')})
    result, p, out = run(tmp_path, model)
    assert model.calls == ['author', 'fill', 'choices', 'review']          # 수선을 부르지 않는다
    assert [x['question_id'] for x in result['document']['bank_snapshot']['questions']][-1] == 'Q006'
    assert next(s for s in result['manifest']['stages'] if s['name'] == 'fill')['paddedIds'] == {'Q6': 'Q006'}


def test_format_errors_left_after_two_repairs_stop_the_run(tmp_path):
    broken = json.loads(json.dumps(AUTHORED))
    broken[3]['answers'] = ['거짓']                     # 가짜 수선은 이 오류를 못 고친다
    model = Model(answers={'author': ({'questions': broken}, 'questions.json')})
    with pytest.raises(root_v6.StageError, match='Q004'):
        run(tmp_path, model)
    assert model.calls == ['author', 'fill', 'repair-1', 'repair-2']


def test_a_marked_lecture_gets_the_paragraph_in_author_and_fill(tmp_path, monkeypatch):
    record = {'instruction': {'quote': '별표 쪽에서만 냅니다', 'refs': [], 'year': 2026, 'source': 'admin'}, 'marker': '별표',
              'pages': [{'source_id': 'S1', 'pages': [2]}], 'tier': 'Essential', 'exclusive': True}
    monkeypatch.setattr(root_v6.Front, 'admin_marked', lambda self: record)
    model = Model()
    result, p, out = run(tmp_path, model)
    for name in ('author', 'fill'):
        assert '이 교수는 짚은 쪽에서만 시험을 낸다' in model.tasks[name] and 'S1의 2쪽' in model.tasks[name] and '별표 쪽에서만 냅니다' in model.tasks[name]
        assert model.tasks[name].index('짚은 쪽에서만') < model.tasks[name].index('# 3. 형식')
    assert '짚은 쪽에서만' not in model.tasks['choices']
    # 족집게형 강의의 채우기는 다른 교수의 족보 문항을 올해 것처럼 훑지 않는다(문단의 「참고로만」).
    assert root_v6.OTHERS_LINE not in model.tasks['fill'] and root_v6.OTHERS_LINE in root_v6.prompt('fill.md')
    by = {x['question_id']: x for x in result['document']['bank_snapshot']['questions']}
    assert by['Q001']['tier'] == 'Core' and result['manifest']['questionImportance']['Q001']['rule'] == 'marked_page'   # 짚은 쪽(2쪽)은 Core 이상
    assert result['manifest']['v6']['marked'] == record and validate_result(result, p) is result['document']


def test_a_marked_lecture_lifts_other_page_questions_whose_link_is_on_a_marked_page(tmp_path, monkeypatch):
    # marked-links/1: 코드가 짚은 쪽의 글을 읽어 판단한다. 모델을 더 부르지 않는다.
    record = {'instruction': {'quote': '별표 쪽에서만 냅니다', 'refs': [], 'year': 2026, 'source': 'admin'}, 'marker': '별표',
              'pages': [{'source_id': 'S1', 'pages': [2]}], 'tier': 'Essential', 'exclusive': True}
    monkeypatch.setattr(root_v6.Front, 'admin_marked', lambda self: record)
    asked = []
    monkeypatch.setattr(root_v6, 'page_texts', lambda pdf, pages: asked.append(list(pages)) or {2: '문항 3의 발문: 하나 → 둘 → 셋'})
    model = Model()
    result, p, out = run(tmp_path, model)
    assert asked == [[2]] and result['manifest']['v6']['markedLinks'] == {'Q003': [2]}
    assert result['manifest']['questionImportance']['Q003']['rule'] == 'marked_page'
    by = {x['question_id']: x for x in result['document']['bank_snapshot']['questions']}
    assert by['Q003']['tier'] == 'Core' and {'source_id': 'S1', 'locator': 'p.2'} in by['Q003']['source_refs'] and by['Q003']['learning_page'] == 1
    assert validate_result(result, p) is result['document']
    assert model.calls.count('author') == 1 and model.calls.count('fill') == 1


def test_an_ordinary_lecture_reads_no_page_text_and_writes_no_links(tmp_path, monkeypatch):
    monkeypatch.setattr(root_v6, 'page_texts', lambda pdf, pages: (_ for _ in ()).throw(AssertionError('read')))
    result, p, out = run(tmp_path, Model())
    assert 'markedLinks' not in result['manifest']['v6']


def test_the_model_changing_an_input_file_fails_the_stage(tmp_path):
    class Tamper(Model):
        def answer(self, name, work):
            if name == 'author':
                (work / 'input.json').write_text('{}', encoding='utf-8')
            return super().answer(name, work)
    with pytest.raises(root_v6.StageError, match='입력 파일'):
        run(tmp_path, Tamper())


def test_page_texts_reads_only_the_asked_pages(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    for n in range(3):
        doc.new_page().insert_text((72, 72), f'page {n + 1} epiblast')
    doc.save(tmp_path / 'S1.pdf')
    got = root_v6.page_texts(tmp_path / 'S1.pdf', [2, 9])
    assert list(got) == [2] and 'page 2 epiblast' in got[2]


def test_writer_marks_finds_repeated_stamps_only(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    for n in range(4):
        page = doc.new_page(width=800, height=400)
        if n < 3:                                         # 같은 도장을 세 쪽에
            page.add_stamp_annot(pymupdf.Rect(400, 100, 480, 180), stamp=0)
        if n == 3:                                        # 한 번만 찍은 다른 도장은 붙여넣은 그림으로 본다
            page.add_stamp_annot(pymupdf.Rect(0, 0, 80, 80), stamp=3)
    path = tmp_path / 'S1.pdf'
    doc.save(str(path))
    marks = root_v6.writer_marks(path)
    assert [(m['id'], m['stamp'], m['page']) for m in marks] == [('M01', 'A', 1), ('M02', 'A', 2), ('M03', 'A', 3)]
    left, top, right, bottom = marks[0]['box']                 # 쪽 그림에서의 비율
    assert 0.49 < left < right < 0.61 and 0.2 < top < bottom < 0.5
    assert root_v6.writer_marks(tmp_path / 'none.pdf') == []


def test_writer_lines_reads_the_text_under_highlights_and_underlines_by_page(tmp_path):
    """writer-lines/1: 밑줄·형광펜이 덮은 글자를 쪽마다 모은다. 네모·글 상자는 읽지 않는다."""
    import pymupdf

    doc = pymupdf.open()
    for n in range(3):
        page = doc.new_page(width=600, height=400)
        page.insert_text((50, 100), 'alpha beta gamma', fontsize=20)
        page.insert_text((50, 200), 'delta epsilon', fontsize=20)
        if n == 0:
            page.add_highlight_annot(page.search_for('beta'))
            page.add_underline_annot(page.search_for('delta epsilon'))
            page.add_highlight_annot(page.search_for('beta'))            # 같은 글자는 한 번만
        if n == 1:
            page.add_rect_annot(pymupdf.Rect(40, 80, 300, 110))          # 네모는 읽지 않는다
            page.add_freetext_annot(pymupdf.Rect(300, 300, 500, 340), 'note')
        if n == 2:
            page.add_underline_annot(page.search_for('gamma'))
    path = tmp_path / 'S1.pdf'
    doc.save(str(path))
    assert root_v6.writer_lines(path) == [{'id': 'L01', 'page': 1, 'texts': ['beta', 'delta epsilon']}, {'id': 'L02', 'page': 3, 'texts': ['gamma']}]
    assert root_v6.writer_lines(tmp_path / 'none.pdf') == []


def test_the_lines_reach_the_fill_and_the_tiers(tmp_path, monkeypatch):
    """writer-lines/1: 쪽 목록은 채우기의 입력(lines.json)과 결과(writerLines)에 실리고, 채우기가 이은 문항이 writer_mark를 받는다."""
    lines = [{'id': 'L01', 'page': 1, 'texts': ['밑줄']}]
    monkeypatch.setattr(root_v6, 'writer_lines', lambda pdf: lines)
    cover = {'exam': [], 'others': [], 'remarks': [], 'roots': [], 'marks': [], 'lines': [{'id': 'L01', 'asked_by': ['Q003']}], 'questions': json.loads(json.dumps(FILLED))}
    model = Model(answers={'fill': (cover, 'cover.json')})
    result, p, out = run(tmp_path, model)
    assert json.loads((out / 'v6' / 'fill' / 'lines.json').read_text(encoding='utf-8')) == lines and 'lines.json' in model.tasks['fill']
    v = result['manifest']['v6']
    assert v['writerLines'] == lines and v['cover']['lines'] == cover['lines']
    table = result['manifest']['questionImportance']
    assert [b['kind'] for b in table['Q003']['basis']] == ['writer_mark'] and table['Q003']['tier'] == 'Important'
    assert next(s for s in result['manifest']['stages'] if s['name'] == 'fill')['lines'] == {'found': 1, 'missing': [], 'asked': 1}
    assert validate_result(result, p) is result['document']


def test_choices_get_other_lectures_of_the_subject_as_block_material(tmp_path):
    """선지 단계는 같은 과목 다른 강의의 짧은 정답(block.json)을 받는다: 게시된 판만, 강의마다 가장 최근 것, 자기 강의는 뺀다."""
    p = packet(tmp_path)
    root = tmp_path / 'runs' / '_root-generation'

    def published(gid, run_id, answer, *, subject=p['subject'], revision='r1', posted='r1', where='v6', status='ready'):
        folder = root / gid
        (folder / where).mkdir(parents=True)
        document = {'revision': revision, 'title': f'{run_id} 강의', 'bank_snapshot': {'questions': [{'answer': answer, 'answer_units': [answer]}]}}
        (folder / 'packet.json').write_text(json.dumps({'subject': subject, 'runId': run_id}), encoding='utf-8')
        (folder / where / 'result.json').write_text(json.dumps({'document': document}, ensure_ascii=False), encoding='utf-8')
        (folder / 'published.json').write_text(json.dumps({'status': status, 'revision': posted}), encoding='utf-8')

    published('a', 'other_01', '와파린')                               # v6 실행
    published('b', 'other_02', '헤파린', where='generation')           # 앞선 길의 실행
    published('c', 'other_03', '안 쓴다', posted='r2')                    # 게시 응답의 판과 결과의 판이 다르다
    published('d', 'other_04', '안 쓴다', subject='다른 과목')
    published('e', p['runId'], '안 쓴다')                                 # 자기 강의의 앞선 판
    published('f', 'other_05', '안 쓴다', status='failed')
    wrong = [{'text': '와파린', 'parts': [], 'from': 'block', 'exam': '', 'why_wrong': '다른 강의의 답이다.'},
             {'text': '다른 것', 'parts': [], 'from': 'made', 'exam': '', 'why_wrong': '이 질문의 답이 아니다.'}]
    model = Model(answers={'choices': ({'choices': [{'id': 'Q001', 'skip': '', 'wrong': wrong}]}, 'choices.json'),
                           'review': ({'reviews': [], 'choices': []}, 'reviews.json')})
    result, p, out = run(tmp_path, model, p)
    block = json.loads((out / 'v6' / 'choices' / 'block.json').read_text(encoding='utf-8'))
    assert sorted(x['facts'][0] for x in block['lectures']) == ['와파린', '헤파린'] and block['subject'] == p['subject']
    assert 'block.json' in model.tasks['choices']
    stage = next(s for s in result['manifest']['stages'] if s['name'] == 'choices')
    assert stage['blockLectures'] == 2
    asset = json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))
    mcq.validate_v2(asset, result['document'])
    assert sorted(w['source'] for w in asset['questions']['Q001']['wrong']) == ['block', 'made']


def test_block_material_carries_every_short_answer_of_the_other_lecture(tmp_path):
    """다른 강의의 짧은 정답은 골라 주지 않고 전부 준다(2026-12-03: 40개만 주던 때 다른 강의 오답이 1%였다)."""
    p = packet(tmp_path)
    folder = tmp_path / 'runs' / '_root-generation' / 'a'
    (folder / 'v6').mkdir(parents=True)
    answers = [f'정답 {n}' for n in range(120)]
    document = {'revision': 'r1', 'title': '다른 강의', 'bank_snapshot': {'questions': [{'answer': a, 'answer_units': [a]} for a in answers]}}
    (folder / 'packet.json').write_text(json.dumps({'subject': p['subject'], 'runId': 'other_01'}), encoding='utf-8')
    (folder / 'v6' / 'result.json').write_text(json.dumps({'document': document}, ensure_ascii=False), encoding='utf-8')
    (folder / 'published.json').write_text(json.dumps({'status': 'ready', 'revision': 'r1'}), encoding='utf-8')
    result, p, out = run(tmp_path, Model(), p)
    block = json.loads((out / 'v6' / 'choices' / 'block.json').read_text(encoding='utf-8'))
    assert block['lectures'][0]['facts'] == answers


def test_wrong_options_that_give_the_answer_away_are_dropped(tmp_path):
    """정답과 한영 표기가 갈리는 오답, 발문이 든 후보에 괄호만 붙인 오답은 코드가 뺀다(사용자 2026-12-03 「한영으로 답에 대한 힌트」)."""
    authored = [q(1, 'list', ('다운증후군', '터너증후군')), q(2, answers=('균형 전좌 보인자',), question='환자와 배우자를 검사했다. 염색체 수가 다른 사람은?')]
    wrong = lambda t: {'group': -1, 'text': t, 'parts': [], 'from': 'lecture', 'exam': '', 'why_wrong': f'{t}은 이 질문의 답이 아니다.'}   # noqa: E731
    answers = {'author': ({'questions': authored}, 'questions.json'),
               'fill': ({'exam': [], 'remarks': [], 'roots': [], 'questions': []}, 'cover.json'),
               'choices': ({'choices': [{'id': 'Q001', 'skip': '', 'wrong': [wrong('Patau syndrome'), wrong('파타우증후군'), wrong('에드워드증후군')]},
                                        {'id': 'Q002', 'skip': '', 'wrong': [wrong('환자(46개)'), wrong('배우자(46개)')]}]}, 'choices.json'),
               'review': ({'reviews': [], 'choices': []}, 'reviews.json')}
    result, p, out = run(tmp_path, Model(answers=answers))
    stage = next(s for s in result['manifest']['stages'] if s['name'] == 'choices')
    assert ['Q001', 'Patau syndrome', '표기 언어가 정답과 다름'] in stage['dropped']
    assert ['Q002', '환자(46개)', '발문에 그대로 있다'] in stage['dropped'] and 'Q002' in stage['skipped']      # 괄호로 덧붙인 말은 떼고 본다
    asset = json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))
    assert sorted(w['text'] for w in asset['questions']['Q001']['wrong']) == ['에드워드증후군', '파타우증후군'] and 'Q002' not in asset['questions']


def test_a_stem_that_lists_its_candidates_takes_only_those_as_options(tmp_path):
    """「A, B, C 중 …은?」: 발문 밖의 오답은 정답을 드러내므로 뺀다. 후보가 둘뿐이면 오답 하나로 선지가 된다. 정답에만 수치가 붙었으면 쓰지 않는다."""
    authored = [q(1, answers=('Synaptic pruning',), question='Migration, Myelination, Synaptic pruning 중 가장 늦게 끝나는 것은?'),
                q(2, answers=('고열',), question='고열과 저온 중 기형유발 요인으로 다루는 것은?'),
                q(3, answers=('약물(<1%)',), question='염색체 이상, 산모질환, 약물 중 선천성기형의 원인으로 가장 드문 것은?'),
                q(4, answers=('양막(amnion)',), question='태아를 바로 둘러싸는 막은 양막, 융모막(chorion), 탈락막 중 무엇인가?')]
    wrong = lambda t: {'group': -1, 'text': t, 'parts': [], 'from': 'lecture', 'exam': '', 'why_wrong': f'{t}은 이 질문의 답이 아니다.'}   # noqa: E731
    answers = {'author': ({'questions': authored}, 'questions.json'),
               'fill': ({'exam': [], 'remarks': [], 'roots': [], 'questions': []}, 'cover.json'),
               'choices': ({'choices': [{'id': 'Q001', 'skip': '', 'wrong': [wrong('Migration'), wrong('Myelination'), wrong('Neurulation')]},
                                        {'id': 'Q002', 'skip': '', 'wrong': [wrong('저온'), wrong('방사선')]},
                                        {'id': 'Q003', 'skip': '', 'wrong': [wrong('염색체 이상(5%)'), wrong('산모질환(4%)')]},
                                        {'id': 'Q004', 'skip': '', 'wrong': [wrong('융모막(chorion)'), wrong('탈락막')]}]}, 'choices.json'),
               'review': ({'reviews': [], 'choices': []}, 'reviews.json')}
    result, p, out = run(tmp_path, Model(answers=answers))
    stage = next(s for s in result['manifest']['stages'] if s['name'] == 'choices')
    assert ['Q001', 'Neurulation', '발문이 든 후보가 아니다'] in stage['dropped'] and ['Q002', '방사선', '발문이 든 후보가 아니다'] in stage['dropped']
    assert sorted(stage['skipped']) == ['Q003'] and '수치' in stage['skipped']['Q003']
    asset = json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))
    mcq.validate_v2(asset, result['document'])
    assert sorted(w['text'] for w in asset['questions']['Q001']['wrong']) == ['Migration', 'Myelination']
    assert [w['text'] for w in asset['questions']['Q002']['wrong']] == ['저온']                              # 후보가 둘: 선지 둘
    assert sorted(w['text'] for w in asset['questions']['Q004']['wrong']) == ['융모막(chorion)', '탈락막']      # 정답의 병기는 수치가 아니다


def test_choices_prompt_keeps_the_sentences_the_user_restored():
    """사용자 2026-12-02: 앞선 선지 지시문의 문장을 되살리고 「억제·감소·없음만 붙인 것은 억지」는 뺀다."""
    text = root_v6.prompt('choices.md')
    for kept in ('강의 밖의 일반 의학 지식', '선을 넘지 않는 한 써도 된다', '학생이 실제로 헷갈리는 값일 때만', '증가/감소',
                 '「정답이 될 수도 있다」며 버리지 않는다', '「다른 답도 있을 수 있다」만으로 건너뛰지 않는다', '정말 하나도 만들 수 없을 때만', 'block.json'):
        assert kept in text, kept
    assert '억제·감소·없음만' not in text


def test_choices_can_be_limited_to_the_questions_without_options(tmp_path):
    """게시된 판에 선지를 채울 때: 과제는 고른 문항만, 다른 문항은 재료(questions.json)로 남는다."""
    model = Model()
    result, p, out = run(tmp_path, model)
    r = root_v6.Run(p, out, invoke=model)
    r.prepare()
    r.work = tmp_path / 'refill'
    r.work.mkdir()
    questions = result['manifest']['v6']['questions']
    chosen = r.choices(questions, only={'Q006'})
    work = r.work / 'choices'
    assert json.loads((work / 'targets.json').read_text(encoding='utf-8')) == {'targets': ['Q006']}
    assert len(json.loads((work / 'questions.json').read_text(encoding='utf-8'))['questions']) == len(questions)
    assert list(chosen) == ['Q006'] and r.stages['choices']['targets'] == 1


def test_copied_why_counts_questions_whose_wrong_options_share_one_reason():
    """묶음마다 센다. 순서 문항과 오답이 하나뿐인 묶음은 세지 않는다."""
    w = lambda why, g=-1: {'group': g, 'text': why, 'why_wrong': why}   # noqa: E731
    rows = [{'id': 'Q001', 'wrong': [w('같다'), w('같다'), w('다르다')]},
            {'id': 'Q002', 'wrong': [w('하나'), w('둘')]},
            {'id': 'Q003', 'wrong': [w('같다'), w('같다')]},                    # 순서 문항
            {'id': 'Q004', 'wrong': [w('같다', 0), w('같다', 1), w('셋', 1)]},   # 묶음이 다르면 같아도 된다
            {'id': 'Q005', 'wrong': [w('하나')]}]
    formats = {'Q001': 'basic', 'Q002': 'list', 'Q003': 'sequence', 'Q004': 'cloze', 'Q005': 'basic'}
    assert root_v6.copied_why(rows, formats) == (1, 3)


def test_choices_stage_is_called_again_when_reasons_were_copied(tmp_path):
    """일꾼이 문항당 이유 한 문장을 오답마다 펼치면(사용자 2026-12-08) 선지 단계를 다시 부른다."""
    class Copying(Model):
        def answer(self, name, work):
            value, filename = super().answer(name, work)
            if name == 'choices' and self.calls.count('choices') == 1:
                for row in value['choices']:
                    for w in row['wrong']:
                        w['why_wrong'] = '각각 다른 단계의 목적이다.'
            return value, filename
    model = Copying()
    result, p, out = run(tmp_path, model)
    assert model.calls.count('choices') == 2
    stage = next(s for s in result['manifest']['stages'] if s['name'] == 'choices')
    assert stage['attempt'] == 2 and '복사했다: 2/2문항' in stage['failures'][0]
    whys = {w['why_wrong'] for c in result['manifest']['v6']['choices'].values() for w in c['wrong'].values()}
    assert '각각 다른 단계의 목적이다.' not in whys


def test_questions_that_ask_several_things_get_options_per_group(tmp_path):
    """나눠 묻는 문항(빈칸이 여럿인 cloze, 「이름: 값」 나열): 묶음마다 오답을 받고 선지 자산에 묶음 번호가 실린다."""
    authored = [q(1, 'cloze', (), question='접합자는 {완전한 염색체 세트}를 갖춘 {단일 세포}이다.'),
                q(2, 'list', ('A: 오디배', 'B: 주머니배')), q(3)]
    wrong = lambda g, t: {'group': g, 'text': t, 'parts': [], 'from': 'made', 'exam': '', 'why_wrong': f'{t}은 이 묶음의 답이 아니다.'}   # noqa: E731
    answers = {'author': ({'questions': authored}, 'questions.json'),
               'fill': ({'exam': [], 'remarks': [], 'roots': [], 'questions': []}, 'cover.json'),
               'choices': ({'choices': [
                   {'id': 'Q001', 'skip': '', 'wrong': [wrong(0, '절반의 염색체 세트'), wrong(0, '두 벌의 핵'), wrong(1, '세포 덩이'), wrong(1, '단일 세포'), wrong(1, '두 세포'), wrong(1, '세 세포')]},
                   {'id': 'Q002', 'skip': '', 'wrong': [wrong(0, '주머니배'), wrong(0, '접합자'), wrong(1, '오디배')]},      # B 묶음은 오답이 하나뿐
                   {'id': 'Q003', 'skip': '', 'wrong': [{**wrong(-1, '다른 것'), 'why_wrong': '답이 아니다.'}, wrong(-1, '또 다른 것')]}]}, 'choices.json'),
               'review': ({'reviews': [], 'choices': [{'id': 'Q001', 'group': 1, 'text': '세포 덩이', 'reason': '답으로 볼 수 있다.'}]}, 'reviews.json')}
    model = Model(answers=answers)
    result, p, out = run(tmp_path, model)
    groups = json.loads((out / 'v6' / 'choices' / 'groups.json').read_text(encoding='utf-8'))['groups']
    assert [g['correct'] for g in groups['Q001']] == ['완전한 염색체 세트', '단일 세포'] and [g['label'] for g in groups['Q002']] == ['A', 'B']
    stage = next(s for s in result['manifest']['stages'] if s['name'] == 'choices')
    assert stage['grouped'] == 2 and stage['groupedAttached'] == 1 and 'B' in stage['skipped']['Q002']
    assert ['Q001', '단일 세포', '정답과 같다'] in stage['dropped']
    asset = json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))
    mcq.validate_v2(asset, result['document'])
    assert sorted(asset['questions']) == ['Q001', 'Q003']
    assert sorted((w['group'], w['text']) for w in asset['questions']['Q001']['wrong']) == [(0, '두 벌의 핵'), (0, '절반의 염색체 세트'), (1, '두 세포'), (1, '세 세포')]
    assert 'group' not in asset['questions']['Q003']['wrong'][0]
    review = next(s for s in result['manifest']['stages'] if s['name'] == 'review')
    assert review['removedChoices'][0][:2] == ['Q001', '세포 덩이'] and review['lostChoices'] == []          # 검토가 뺀 것은 그 묶음의 그 오답뿐


def test_list_questions_that_ask_each_target_get_slot_names(tmp_path):
    """순서대로 고르기(2026-12-10 ordered-pick): 선지 단계가 쓴 자리 이름이 정답과 맞으면 순서 자산에 실린다. 안 맞으면 모두 고르기로 남는다."""
    authored = [q(1, 'list', ('신약에 대한 risk-benefit 증거 확보', '기존 약제에 대한 추가 증거 확보'),
                  question='시판 전 임상시험과 시판후 연구의 연구 목적은 각각 무엇인가?'),
                q(2, 'list', ('오디배', '주머니배'), question='수정 뒤 첫 주에 차례로 생기는 두 구조는?'), q(3)]
    wrong = lambda t: {'group': -1, 'text': t, 'parts': [], 'from': 'made', 'exam': '', 'why_wrong': f'{t}은 답이 아니다.'}   # noqa: E731
    answers = {'author': ({'questions': authored}, 'questions.json'),
               'fill': ({'exam': [], 'remarks': [], 'roots': [], 'questions': []}, 'cover.json'),
               'choices': ({'choices': [
                   {'id': 'Q001', 'skip': '', 'slots': ['시판 전 임상시험', '시판후 연구'], 'wrong': [wrong('동물에서 독성자료 확보'), wrong('후보물질 최적화'), wrong('기초 약리작용 규명')]},
                   {'id': 'Q002', 'skip': '', 'slots': ['첫 구조'], 'wrong': [wrong('접합자'), wrong('배아덩이')]},          # 이름이 정답 수와 다르다
                   {'id': 'Q003', 'skip': '', 'slots': [], 'wrong': [wrong('다른 것'), wrong('또 다른 것')]}]}, 'choices.json'),
               'review': ({'reviews': [], 'choices': []}, 'reviews.json')}
    result, p, out = run(tmp_path, Model(answers=answers))
    stage = next(s for s in result['manifest']['stages'] if s['name'] == 'choices')
    assert stage['slotted'] == 1 and ['Q002', '첫 구조', '자리 이름이 정답과 맞지 않는다'] in stage['dropped']
    chosen = result['manifest']['v6']['choices']
    assert chosen['Q001']['slots'] == ['시판 전 임상시험', '시판후 연구'] and 'slots' not in chosen['Q002'] and 'slots' not in chosen['Q003']
    from studyez_contracts.roots import order
    asset = json.loads((out / 'v6' / 'order.json').read_text(encoding='utf-8'))
    order.validate(asset, result['document'])
    assert list(asset['questions']) == ['Q001'] and order.slot_names(asset['questions']['Q001']) == ['시판 전 임상시험', '시판후 연구']
    assert 'Q001' in json.loads((out / 'v6' / 'mcq.json').read_text(encoding='utf-8'))['questions']        # 섞을 오답은 선지 자산에 있다
