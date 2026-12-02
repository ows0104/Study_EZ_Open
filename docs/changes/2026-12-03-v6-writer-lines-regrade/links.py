"""공개된 v6 편마다: 필기 PDF의 밑줄·형광펜 쪽(writer_lines)을 읽고, 그 내용을 답 자리에서 묻는 문항을 모델에게 한 번 묻는다.

운영에 쓰지 않는다(로컬 파일만). 문항은 고치지도 더 쓰지도 않는다 — 채우기를 다시 돌리면 새 문항이 생기므로 이음만 받는다.
과제문의 문장은 fill.md의 다섯째 줄과 lines 칸 설명(사용자 2026-12-02 「이대로」)을 그대로 쓴다.

    python links.py <runId> ...        (PYTHONPATH=배포본 worktree, STUDYEZ_PWSH 필요)

결과: <WORK>/<runId>/links/{lines.json, questions.json, task.md, links.json, done.json}
"""
import hashlib
import json
import sys
import time
from pathlib import Path

from runner import root_v6
from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
from studyez_contracts.roots import generation_v6 as v6
from studyez_llm import codex

RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
WORK = RUNS / '_development' / '2026-12-03-v6-writer-lines-regrade'
TASK = '''# 1. 미션

「$title」의 복습 문항(questions.json)이 이미 있다. 문항은 고치지 않고 더 쓰지도 않는다.

**필기자의 밑줄·형광펜마다.** lines.json은 필기자가 필기에 그은 밑줄과 형광펜을 쪽마다 모은 것이다. 쪽마다 본다.
표시가 붙은 내용을 답 자리에서 묻는 문항이 있는가. 있는 문항만 적는다. 없어도 새로 쓰지 않는다.

# 2. 계약

입력: lines.json, questions.json(문항의 id·쪽·발문·답), S1.md(올해 필기의 글)
출력: links.json 에 아래 모양으로 쓴다. 마지막 응답은 {"path": "links.json", "sha256": "그 파일의 소문자 SHA256"}만.

{"lines": [{"id": "L01", "asked_by": ["Q014", "Q015"]}]}

- lines: lines.json의 쪽 전부. texts는 그 쪽에서 밑줄·형광펜이 덮은 글자다.
  그 글자가 문항의 답에 들어 있을 때만 asked_by에 적는다. 발문에만 있거나 쪽의 제목일 뿐이면 적지 않는다.
- asked_by에는 있는 문항의 id를 적는다. 묻는 문항이 없으면 []로 둔다.
'''


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def one(rid):
    before = WORK / rid / 'before'
    meta, document, result = load(before / 'meta.json'), load(before / 'document.json'), load(before / 'generation-result.json')
    work = WORK / rid / 'links'
    if (work / 'done.json').exists():
        return load(work / 'done.json')
    folder = RUNS / '_root-generation' / meta['revision'].removeprefix('auto-')
    pdf = folder / 'source-0.pdf'
    s1 = next(s for s in document['review']['sources'] if s['source_id'] == 'S1')
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == s1['sha256'], (rid, '로컬 필기 PDF가 공개판의 S1과 다르다')
    lines = root_v6.writer_lines(pdf)
    questions = result['manifest']['v6']['questions']
    slim = [{'id': q['id'], 'page': q['learning_page'], 'question': q['question'],
             'answers': v6.blanks(q) if q['format'] == 'cloze' else q['answers']} for q in questions]
    work.mkdir(parents=True, exist_ok=True)
    for name in ('links.json', 'failure.json'):
        (work / name).unlink(missing_ok=True)
    (work / 'lines.json').write_text(json.dumps(lines, ensure_ascii=False, indent=1), encoding='utf-8')
    (work / 'questions.json').write_text(json.dumps({'questions': slim}, ensure_ascii=False, indent=1), encoding='utf-8')
    material = folder / 'front' / 'material' / 'S1.md'
    if material.exists():
        (work / 'S1.md').write_bytes(material.read_bytes())
    task = TASK.replace('$title', document['title'])
    (work / 'task.md').write_bytes(task.encode('utf-8'))
    ids, known = {q['id'] for q in questions}, {m['id'] for m in lines}
    if not lines:                                   # 표시가 없는 편(손그림만 쓰는 필기자)은 모델을 부르지 않는다
        value, info, attempt = {'lines': []}, {}, 0
        (work / 'links.json').write_text(json.dumps(value), encoding='utf-8')
    else:
        error = None
        for attempt in (1, 2):
            frozen = tree_hashes(work)
            started = time.time()
            try:
                info = codex.run(task + inline_inputs(work, frozen), blind=False, cwd=work, model=None, timeout=1800,
                                 label='v6-lines-links', schema=RECEIPT, system=SYSTEM)
                receipt = json.loads(info['text'])
                body = (work / 'links.json').read_bytes()
                assert receipt.get('path') == 'links.json' and hashlib.sha256(body).hexdigest() == receipt.get('sha256'), '영수증이 파일과 다르다'
                for rel, expected in frozen.items():
                    assert hashlib.sha256((work / rel).read_bytes()).hexdigest() == expected, '모델이 입력 파일을 바꿨다: ' + rel
                value = json.loads(body.decode('utf-8-sig'))
                rows = value.get('lines')
                assert isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get('asked_by'), list) for r in rows), 'lines 모양이 다르다'
                assert {r.get('id') for r in rows} == known, '쪽 목록이 lines.json과 다르다'
                assert all(v6._full_id(i) in ids for r in rows for i in r['asked_by']), '없는 문항 id'
                error = None
                break
            except Exception as failure:  # noqa: BLE001 — 한 번 더 해 본다
                error = f'{type(failure).__name__}: {str(failure)[:300]}'
                (work / 'failure.json').write_text(json.dumps({'attempt': attempt, 'error': error}, ensure_ascii=False), encoding='utf-8')
                (work / 'links.json').unlink(missing_ok=True)
        if error:
            raise RuntimeError(f'{rid}: {error}')
        info['duration_ms'] = int((time.time() - started) * 1000)
    done = {'runId': rid, 'pages': len(lines), 'marks': sum(len(m['texts']) for m in lines),
            'linkedPages': sum(1 for r in value['lines'] if r['asked_by']),
            'linkedQuestions': len({v6._full_id(i) for r in value['lines'] for i in r['asked_by']}),
            'attempt': attempt, 'session_id': info.get('session_id', ''), 'usage': info.get('usage', {}), 'duration_ms': info.get('duration_ms', 0),
            'fileSha256': hashlib.sha256((work / 'links.json').read_bytes()).hexdigest()}
    (work / 'done.json').write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding='utf-8')
    return done


if __name__ == '__main__':
    for rid in sys.argv[1:]:
        try:
            print(json.dumps({k: v for k, v in one(rid).items() if k not in ('usage', 'fileSha256')}, ensure_ascii=False), flush=True)
        except Exception as error:  # noqa: BLE001
            print(json.dumps({'runId': rid, 'stopped': str(error)[:300]}, ensure_ascii=False), flush=True)
    print('ALL-DONE', flush=True)
