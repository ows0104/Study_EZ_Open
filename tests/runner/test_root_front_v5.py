"""map-tree/4: the map-tree/3 front whose bank job also reads the exam index, and whose packet names root-generation/5
(docs/changes/2026-11-30-main-quiz-v5). Synthetic PDFs and a fake Codex call."""
import hashlib
import json
import sys
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'contracts'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'quizbank'))
from runner import root_front as rf
from runner import root_native_json as native
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots import generation_v5 as v5
from studyez_contracts.roots import map_tree
from studyez_contracts.roots.automation import packet_hash
import test_root_front_v3 as t


def front(tmp_path, pipeline, call):
    p = t.server_packet(tmp_path)
    p.update(pipeline=pipeline, sourceAssessmentFormat=map_tree.FORMATS[pipeline])
    p['inputHash'] = packet_hash(p)
    out = tmp_path / 'runs' / '_root-generation' / 'gid' / 'front'
    out.mkdir(parents=True)
    value = rf.Front(p, out, invoke=call)
    value.prepare()
    return value, out


def bank_writer(seen):
    def call(task, *, cwd, label, **rest):
        work = Path(cwd)
        seen.update(task=task, files=sorted(p.name for p in work.iterdir() if p.is_file()),
                    index=json.loads((work / rf.EXAM_ITEMS).read_text(encoding='utf-8')) if (work / rf.EXAM_ITEMS).exists() else None)
        value = t.bank_value()
        value['question_importance'] = [{'question_id': q['question_id'], 'importance_basis': []} for q in value['bank']['questions']]
        path = work / 'bank.json'
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        return {'text': json.dumps({'path': 'bank.json', 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}),
                'session_id': 'session-bank', 'duration_ms': 3, 'usage': {'input_tokens': 1}}
    return call


def test_the_map_tree_4_bank_job_reads_the_exam_index_and_the_v5_task(tmp_path):
    seen = {}
    f, out = front(tmp_path, map_tree.PIPELINE4, bank_writer(seen))
    f.bank()
    assert rf.EXAM_ITEMS in seen['files']
    assert seen['index'] == v5.exam_index_of({'S2': rf.text_of(out / 'material' / 'S2.md')})
    assert [s['source_id'] for s in seen['index']['sources']] == ['S2']       # the exam source only, never the notes
    assert 'exam-items.json' in seen['task'] and '대비 쌍' in seen['task'] and '사슬' in seen['task']
    assert f.bank_templates == rf.BANK_TEMPLATES5 and f.v4 and f.v5
    state = rf.read(out / 'bank' / 'state.json')
    assert rf.EXAM_ITEMS in state['inputHashes']                              # frozen with the stage's other inputs


def test_a_map_tree_3_bank_job_is_unchanged(tmp_path):
    seen = {}
    f, out = front(tmp_path, map_tree.PIPELINE3, bank_writer(seen))
    f.bank()
    assert seen['index'] is None and rf.EXAM_ITEMS not in seen['files']
    assert 'exam-items.json' not in seen['task'] and f.bank_templates == rf.BANK_TEMPLATES4 and f.v4 and not f.v5


@pytest.mark.parametrize('stage,prompt', [('v5-coverage-0-0', 'v4/coverage.md'), ('v5-map-check-0', 'v4/map-check.md'),
                                          ('v5-review-0-0', 'v4/item-review.md'), ('v5-context-0', 'v3/context.md'),
                                          ('v5-brief-fix', 'v3/brief-fix.md')])
def test_a_v5_stage_reads_the_v4_prompt_schema_and_check(stage, prompt):
    kind = native.v3_kind(stage)
    folders = native.prompt_folders(stage)
    assert folders == ('v5', 'v4', 'v3')
    found = next(f for f in folders if (rf.PROMPTS / f / native.V3_PROMPTS[kind]).is_file())
    assert f'{found}/{native.V3_PROMPTS[kind]}' == prompt
    assert native.task_for(stage).startswith((rf.PROMPTS / prompt).read_text(encoding='utf-8'))
    assert native.is_v4(stage) and stage.startswith(native.STAGED)
    if kind == 'review':
        assert native.v3_schema(stage, {'map_relations': []}) == v4.review_schema({'map_relations': []})
    if kind == 'coverage':
        assert native.v3_schema(stage) == v4.OUTPUTS['coverage']


def test_a_v5_run_normalizes_with_the_v4_prompt():
    task = native.task_for('normalize', {'_pipeline_version': v5.POLICY})
    assert task.startswith((rf.PROMPTS / 'v4' / 'normalize.md').read_text(encoding='utf-8'))
    assert native.task_for('normalize', {'_pipeline_version': v5.POLICY}) == native.task_for('normalize', {'_pipeline_version': v4.POLICY})


def test_the_bank_job_sees_the_administrators_marked_pages_with_its_tier_and_scope(tmp_path):
    p = t.server_packet(tmp_path)
    row = {'quote': '핑크별이 있는 페이지에서만 출제하신다', 'year': 2026, 'marker': '분홍 별', 'pages': [{'source_id': 'S1', 'pages': [2]}],
           'tier': 'Essential', 'exclusive': True, 'approval': '사용자 발언', 'at': '2026-11-30T23:00:00+09:00'}
    runs = tmp_path / 'runs'
    runs.mkdir()
    (runs / 'marked-pages.json').write_text(json.dumps({'version': 1, 'lectures': {f"{p['subject']}/{p['runId']}": row}},
                                                       ensure_ascii=False), encoding='utf-8')
    seen = {}
    inner = bank_writer(seen)

    def call(task, *, cwd, label, **rest):
        seen['input'] = json.loads((Path(cwd) / 'input.json').read_text(encoding='utf-8'))
        return inner(task, cwd=cwd, label=label, **rest)
    f, out = front(tmp_path, map_tree.PIPELINE4, call)
    f.bank()
    marked = seen['input']['marked_pages']
    assert marked['tier'] == 'Essential' and marked['exclusive'] is True and marked['instruction']['source'] == 'admin'
    assert 'marked_pages.exclusive' in seen['task'] and '짚은 쪽에서만 내는 교수' in seen['task']


def test_a_question_the_intake_would_leave_out_goes_back_to_the_author(tmp_path):
    """261130_02: five questions of a marked page named a concept as their prerequisite and were left out at intake."""
    def bad_writer(task, *, cwd, label, **rest):
        work = Path(cwd)
        value = t.bank_value()
        value['bank']['questions'][0]['prerequisites'] = ['mass']
        value['question_importance'] = [{'question_id': q['question_id'], 'importance_basis': []} for q in value['bank']['questions']]
        path = work / 'bank.json'
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        return {'text': json.dumps({'path': 'bank.json', 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}),
                'session_id': 'session-bank', 'duration_ms': 3, 'usage': {'input_tokens': 1}}
    f, out = front(tmp_path, map_tree.PIPELINE4, bad_writer)
    with pytest.raises(Exception, match='left out of the bank at intake'):
        f.bank()
    # map-tree/3 keeps its behaviour: the question is left out at intake and recorded there
    (tmp_path / 'three').mkdir()
    f3, _ = front(tmp_path / 'three', map_tree.PIPELINE3, bad_writer)
    f3.bank()
