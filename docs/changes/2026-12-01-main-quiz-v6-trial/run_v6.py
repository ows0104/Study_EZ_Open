"""Main-Quiz v6 시험: 최초 출제 한 호출을 로컬에서. 게시·서버 호출 없음.

    python run_v6.py <v5 front/bank 폴더> <out 폴더>

입력(material·exam-items.json·input.json)은 v5 실행의 것을 그대로 복사한다. 달라지는 것은 지시문(prompt.md)과
출력 계약(questions.schema.json), 그리고 input.json의 scope에서 v5의 출제 방침 문장을 뺀 것뿐이다.
호출 방식(모델·system·receipt·입력 첨부)은 runner.root_front의 앞 단계와 같다.
"""
import hashlib, json, shutil, sys, time
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from runner.root_front import RECEIPT, SYSTEM, inline_inputs, tree_hashes
from studyez_llm import codex

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
PROMPT = sys.argv[3] if len(sys.argv) > 3 else 'prompt.md'
FILENAME = sys.argv[4] if len(sys.argv) > 4 else 'questions.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

if not (OUT / 'input.json').exists():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SRC / 'material', OUT / 'material')
    shutil.copyfile(SRC / 'exam-items.json', OUT / 'exam-items.json')
    info = json.loads((SRC / 'input.json').read_text(encoding='utf-8'))
    # scope: 자료가 무엇인지(사실)만 남긴다. 「S1이 다루지 않는 S2 내용은 범위 밖」 같은 v5 방침은 v6 지시문이 정한다.
    notes = next(s for s in info['sources'] if s['source_id'] == 'S1')
    jokbo = next(s for s in info['sources'] if s['source_id'] == 'S2')
    info['scope'] = (f"S1은 올해 필기({notes['page_count']}쪽), S2는 이 강의 족보({jokbo['page_count']}쪽)다. "
                     '족보는 각 쪽 머리에 연도와 교수가 적혀 있다.')
    (OUT / 'input.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
    if FILENAME == 'questions.json': shutil.copyfile(HERE / 'questions.schema.json', OUT / 'questions.schema.json')

title = json.loads((OUT / 'input.json').read_text(encoding='utf-8'))['title']
task = Template((HERE / PROMPT).read_text(encoding='utf-8')).substitute(title=title, filename=FILENAME)
sys.path.insert(0, str(HERE)); import marked
task = marked.into(task, marked.paragraph(marked.of(OUT)))   # 족집게형 교수의 강의에만
(OUT / 'task.md').write_text(task, encoding='utf-8')
frozen = tree_hashes(OUT)
started = time.time()
(OUT.parent / (OUT.name + '.state.json')).write_text(json.dumps({'status': 'started', 'startedAt': started, 'model': codex.model_name(None)}), encoding='utf-8')
print('== v6 최초 출제', title, codex.model_name(None), flush=True)
info = codex.run(task + inline_inputs(OUT, frozen), blind=False, cwd=OUT, timeout=2400, label='v6-' + FILENAME.split('.')[0], schema=RECEIPT, system=SYSTEM)
(OUT.parent / (OUT.name + '.model-response.json')).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
receipt = json.loads(info['text'])
result = OUT / FILENAME
assert receipt['path'] == FILENAME and result.is_file(), 'Missing result file'
assert sha(result) == receipt['sha256'], 'Output receipt mismatch'
for rel, expected in frozen.items():
    assert sha(OUT / rel) == expected, 'Model modified input ' + rel
doc = json.loads(result.read_bytes().decode('utf-8-sig'))
if FILENAME == 'questions.json':
    import jsonschema
    errors = sorted(jsonschema.Draft202012Validator(json.loads((HERE / 'questions.schema.json').read_text(encoding='utf-8'))).iter_errors(doc), key=lambda e: list(e.path))
    for e in errors[:20]: print('SCHEMA', list(e.path), e.message[:160])
    print('schema errors', len(errors))
count = len(next(v for v in doc.values() if isinstance(v, list)))
print(f"DONE {(time.time()-started)/60:.1f} min · {FILENAME} {count} · usage {info.get('usage')} · duration_ms {info.get('duration_ms')}", flush=True)
