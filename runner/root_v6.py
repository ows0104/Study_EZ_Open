"""Main-Quiz v6 (`map-tree/6`, docs/changes/2026-12-01-main-quiz-v6-runner): 러너가 도는 단계들.

    python -m runner.root_v6 --packet <packet.json> --out <실행 폴더> [--model 이름]

    앞 단계 준비(원본 → 글·쪽 그림, 족보 색인, 짚은 쪽 기록)  — runner.root_front.Front.prepare 그대로
    → 최초 출제(모델) → 채우기(모델) → 형식 검사(코드, 걸린 문항만 모델이 고침 ≤2회)
    → 객관식 선지(모델) → 의학 검토(모델, 표시만·선지의 오답만 뺌) → 등급·순서·조립(코드) → result.json

지도·포인트 단계가 없다. 등급·순서·공개 문서는 `studyez_contracts.roots.generation_v6`가 만든다.
지시문은 `content/prompts/learning-links/v6/`(사용자가 문장 단위로 검토한 것)이고 여기서 문장을 덧붙이지 않는다.

실패(사용자 2026-12-01 「재시도 1회 후 오류로 남기고 넘어가자」):
- 모델 단계는 한 번 더 해 본다. 최초 출제와 형식 검사는 그래도 안 되면 멈춘다.
- 채우기·선지·의학 검토는 오류를 기록에 남기고 그 단계 없이 넘어간다. 어느 단계도 문항을 빼지 않는다.
  족집게형 강의의 짚지 않은 쪽 문항도 빼지 않는다(사용자 2026-12-01 「탈락의 구멍은 만들고 싶지 않아」). 등급이 Optional로 내릴 뿐이다.

재개: 끝난 단계는 `<실행>/v6/<단계>/done.json`이 있고 다시 부르지 않는다. 실패한 시도의 폴더는 `<단계>.failed-N`으로 남긴다.
게시·자산 올리기는 `runner.connection_generation`이 한다. 이 모듈은 서버를 부르지 않는다.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import time
import unicodedata
from pathlib import Path
from quizbank import material_links
from string import Template

from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots import map_tree
from studyez_llm import codex

from .root_front import EXAM_ITEMS, RECEIPT, SYSTEM, Front, inline_inputs, read, text_of, tree_hashes, write

PROMPTS = Path(__file__).resolve().parents[1] / 'content/prompts/learning-links/v6'
FOLDER = 'v6'
ATTEMPTS = 2                       # 재시도 1회
TIMEOUT = 2400
MIN_WRONG = 2
# 오답 이유를 복사한 문항이 이 비율을 넘으면 선지 단계를 다시 부른다(사용자 2026-12-08 「원래는 오답 해설 하나씩 친절하게 달아줬잖아」).
# 일꾼이 문항당 이유 한 문장을 오답마다 펼친 편은 84~100%, 오답마다 쓴 편은 많아야 17%였다(docs/changes/2026-12-08-v6-why-repeat-check).
COPIED_WHY_LIMIT = 0.5
BLOCK_FACTS = 400      # 다른 강의의 짧은 정답은 강의마다 전부 준다(한 강의 150개 안팎). 40개만 골라 주던 때는 다른 강의 오답이 1%였다
_PAREN = re.compile(r'\([^()]*\)')
CHOICE_FORMATS = ('basic', 'list', 'cloze', 'sequence')   # ox·mcq는 문항이 이미 선지다
IDS = 'ABCDEFGHIJKLMNOP'
MAX_IMAGE_BYTES, MAX_IMAGE_SIDE = 1_000_000, 4096
MARKED_SIGN = '짚은 쪽에서만 시험을 낸다'
MARK_MIN_COUNT = 3                 # 같은 도장을 이만큼 찍었으면 필기자의 표시다. 한두 번은 붙여넣은 그림이다(quizgen.prep과 같은 선)
STAGES = ('author', 'fill', 'check', 'choices', 'review', 'assemble')
LABELS = {'author': '최초 출제', 'fill': '채우기', 'check': '형식 검사', 'choices': '선지', 'review': '의학 검토', 'assemble': '조립'}


class StageError(RuntimeError):
    pass


def copied_why(rows: list, formats: dict) -> tuple[int, int]:
    """(이유가 되풀이된 문항 수, 센 문항 수). 같은 묶음에 오답이 둘 이상인 문항만 센다.
    순서 문항은 오답마다 정답 순서를 말하는 게 자연스러워 세지 않는다."""
    copied = counted = 0
    for row in rows:
        if not isinstance(row, dict) or formats.get(row.get('id')) not in CHOICE_FORMATS or formats.get(row.get('id')) == 'sequence':
            continue
        by_group: dict = {}
        for w in row.get('wrong') or []:
            if isinstance(w, dict) and str(w.get('why_wrong') or '').strip():
                by_group.setdefault(w.get('group', -1), []).append(str(w['why_wrong']).strip())
        groups = [whys for whys in by_group.values() if len(whys) >= 2]
        if groups:
            counted += 1
            copied += any(len(set(whys)) < len(whys) for whys in groups)
    return copied, counted


def prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding='utf-8')


def _norm(text) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKC', text or '').casefold() if c.isalnum())


def _in_stem(text: str, stem: str) -> bool:
    """오답이 발문에 그대로 있다. 괄호로 덧붙인 말은 떼고도 본다 — 발문이 든 후보에 「(46개)」만 붙인 선지가 그대로 나갔다(2026-12-03)."""
    return any(len(t) >= 2 and t in stem for t in {_norm(text), _norm(_PAREN.sub('', text))})


def _slots(q: dict, value) -> list[str] | None:
    """선지 단계가 쓴 자리 이름(발문이 각각 묻는 대상, 정답마다 하나)이 쓸 만하면 그 목록, 아니면 None.

    순서대로 고르기(2026-12-10 ordered-pick). 정답 수와 같고, 비지 않고 서로 다른 짧은 글이어야 한다."""
    from studyez_contracts.roots import order
    answers = q.get('answers') or []
    if q.get('format') != 'list' or not isinstance(value, list) or not order.MIN_SLOTS <= len(answers) <= order.MAX_UNITS:
        return None
    if len(value) != len(answers) or any(not isinstance(s, str) or not _norm(s) or len(s.strip()) > order.SLOT_MAX for s in value):
        return None
    names = [s.strip() for s in value]
    return names if len({_norm(s) for s in names}) == len(names) else None


def _listed(q: dict, right: list[str]) -> str:
    """발문이 후보를 들어 놓고 고르게 하는 문항(「A, B, C 중 …은?」)이면 후보가 놓인 앞부분, 아니면 ''.

    이런 문항에 발문 밖의 오답을 쓰면 발문에 있는 선지가 곧 정답이다(2026-12-03, 15편에 34문항). 후보만 선지로 쓴다.
    판정은 선지 자산 검사(`mcq.listed_head`)와 같은 코드다 — 후보가 둘뿐이면 오답 하나로도 선지가 된다."""
    from studyez_contracts.roots import mcq
    return mcq.listed_head(q['question'], q['format'], right)


def _tagged(text: str, head: str) -> bool:
    """발문에 없는 수치를 괄호로 붙였다(「균형 전좌 보인자(45개)」). 후보 옆의 수치가 답을 알려 준다."""
    return _norm(text) not in head and any(c.isdigit() for part in _PAREN.findall(text) for c in part)


def _cue(correct: list[str], text: str) -> str:
    """정답과 견주어 오답 티가 나는 표기(한영·병기·길이·단정 표현). 앞선 길의 `mcq.cue_errors`를 그대로 쓴다."""
    from studyez_contracts.roots import mcq
    found = mcq.cue_errors(correct, text)
    outer = lambda t: mcq.script(_PAREN.sub('', t))   # noqa: E731 — 「영문(한글)」과 「한글(영문)」은 둘 다 병기지만 순서로 티가 난다
    if not found and {outer(t) for t in correct} | {outer(text)} == {'ko', 'en'} and len({outer(t) for t in correct}) == 1:
        found = ['병기 순서가 정답과 다름']
    return '; '.join(found)


def writer_marks(pdf) -> list[dict]:
    """필기자가 되풀이해 찍은 도장(PDF의 Stamp 주석)의 자리. 도장의 글자·모양은 필기자마다 달라서 뜻은 읽지 않는다.

    [{id, stamp, label, page, box}] — stamp는 같은 도장끼리 같은 글자(A, B, …), label은 도장에 글자가 있으면 그 글자,
    box는 그 쪽 그림에서의 [left, top, right, bottom] 비율. 파일을 못 읽으면 []."""
    import pymupdf
    try:
        doc = pymupdf.open(str(pdf))
    except Exception:
        return []
    found = []
    with doc:
        for page in doc:
            w, h = page.rect.width, page.rect.height
            for a in page.annots() or []:
                name = a.info.get('name', '')
                if a.type[1] != 'Stamp' or name.startswith('clipboard.image') or not (w and h):
                    continue
                r = a.rect
                lines = [x.strip() for x in page.get_textbox(r).splitlines() if x.strip()]
                found.append({'name': name, 'label': ' '.join(dict.fromkeys(lines))[:40], 'page': page.number + 1,
                              'box': [round(max(0.0, min(1.0, v)), 3) for v in (r.x0 / w, r.y0 / h, r.x1 / w, r.y1 / h)]})
    from collections import Counter
    counts = Counter(m['name'] for m in found)
    letters = {name: IDS[i % len(IDS)] for i, name in enumerate(n for n, c in counts.items() if c >= MARK_MIN_COUNT)}
    kept = [m for m in found if m['name'] in letters]
    labels = {name: Counter(m['label'] for m in kept if m['name'] == name).most_common(1)[0][0] for name in letters}
    return [{'id': 'M%02d' % (i + 1), 'stamp': letters[m['name']], 'label': labels[m['name']], 'page': m['page'], 'box': m['box']}
            for i, m in enumerate(kept)]


LINE_KINDS = ('Highlight', 'Underline')
LINE_TEXT_MAX, LINE_WORD_SHARE = 200, 0.5


def writer_lines(pdf) -> list[dict]:
    """필기자가 그은 밑줄·형광펜(PDF의 Underline·Highlight 주석)을 쪽마다 모은다 (writer-lines/1).

    [{id, page, texts}] — texts는 그 쪽에서 표시가 덮은 글자(표시마다 한 줄, 같은 글자는 한 번). 글자를 못 읽은 표시는 뺀다.
    네모·선·손그림(Ink)은 읽지 않는다: 무엇을 가리키는지 글자로 알 수 없다. 파일을 못 읽으면 []."""
    import pymupdf
    try:
        doc = pymupdf.open(str(pdf))
    except Exception:
        return []
    found = []
    with doc:
        for page in doc:
            words, texts = None, []
            for a in page.annots() or []:
                if a.type[1] not in LINE_KINDS:
                    continue
                if words is None:
                    words = page.get_text('words')
                points = a.vertices or []
                areas = [pymupdf.Quad(points[i:i + 4]).rect for i in range(0, len(points) - 3, 4)] or [a.rect]
                hit = []
                for w in words:
                    box = pymupdf.Rect(w[:4])
                    size = box.get_area()
                    if size and any((box & area).get_area() / size >= LINE_WORD_SHARE for area in areas):
                        hit.append(w)
                text = ' '.join(w[4] for w in sorted(hit, key=lambda w: (w[5], w[6], w[7])))[:LINE_TEXT_MAX].strip()
                if len(text) >= 2 and text not in texts:
                    texts.append(text)
            if texts:
                found.append({'page': page.number + 1, 'texts': texts})
    return [{'id': 'L%02d' % (i + 1), **row} for i, row in enumerate(found)]


def page_texts(pdf: Path, pages) -> dict[int, str]:
    """S1의 쪽마다 글(슬라이드 글 + 필기). 짚은 쪽 연결(marked-links/1)을 찾는 데 쓴다."""
    import pymupdf
    with pymupdf.open(str(pdf)) as doc:
        return {n: doc[n - 1].get_text() for n in pages if 1 <= n <= doc.page_count}


def marked_paragraph(record) -> str:
    """족집게형 교수의 강의에만 붙는 문단(marked.md). 기록이 없으면 ''."""
    if not record:
        return ''
    return Template(prompt('marked.md')).substitute(
        pages=', '.join(map(str, v6.marked_pages(record))), marker=record.get('marker') or '교수가 짚은 쪽',
        quote=' '.join(record['instruction']['quote'].split())).rstrip()


NO_OWN_RULE = '- exam-items.json에 올해 담당 교수의 문항(own=true)이 하나도 없으면 다른 교수의 문항을 올해 것처럼 다룬다.\n'
# 채우기의 찾을 것 첫째에만 있는 문장(fill.md). 족집게형 강의에서는 뺀다.
OTHERS_LINE = '   다른 교수의 문항(own=false)도 같은 방법으로 본다. 여러 해가 같은 문항을 냈으면 한 번만 보고 그 문항들을 한 줄에 모두 적는다.\n'


def with_marked(task: str, paragraph: str) -> str:
    """과제문의 철학 칸 끝(형식 칸 바로 앞)에 문단을 넣는다.

    족집게형 강의에서는 「올해 교수 문항이 없으면 다른 교수의 문항을 올해 것처럼」 규칙을 뺀다(사용자 2026-12-01):
    문단의 「다른 교수의 족보 문항은 참고로만 본다」와 부딪쳐, 생식자 발생에서 다른 교수 족보로 14문항이 더 나왔다."""
    if not paragraph:
        return task
    if task.count(NO_OWN_RULE) != 1:
        raise StageError('과제문에 올해 교수 문항이 없을 때의 규칙이 하나여야 한다')
    task = task.replace(NO_OWN_RULE, '').replace(OTHERS_LINE, '')   # 채우기: 문단의 「다른 교수의 족보 문항은 참고로만」과 부딪친다
    head = '# 3. 형식'
    if task.count(head) != 1:
        raise StageError('과제문에 형식 칸이 하나여야 한다')
    return task.replace(head, paragraph + '\n\n' + head)


class Run:
    def __init__(self, packet: dict, out, *, model=None, invoke=None):
        map_tree.require_server_packet(packet)
        if packet['pipeline'] != map_tree.PIPELINE6:
            raise ValueError('root_v6는 map-tree/6 요청만 받는다')
        self.packet, self.out, self.model = packet, Path(out), model
        self.work = self.out / FOLDER
        self.invoke = invoke or self._codex
        self.stages: dict[str, dict] = {}

    # ------------------------------------------------------------ 모델 호출
    def _codex(self, task: str, work: Path, label: str) -> dict:
        return codex.run(task, blind=False, cwd=work, model=self.model, timeout=TIMEOUT, label=label, schema=RECEIPT, system=SYSTEM)

    def call(self, name: str, task: str, filename: str, inputs: dict, check=None) -> dict:
        """한 모델 단계. `inputs`: {파일 이름: 값(dict·list는 JSON으로) 또는 글}. 끝난 단계는 다시 부르지 않는다.

        모델이 쓴 파일을 읽어 돌려준다. 두 번 해도 안 되면 StageError."""
        work = self.work / name
        done = work / 'done.json'
        if done.exists():
            record = read(done)
            if hashlib.sha256((work / filename).read_bytes()).hexdigest() != record['fileSha256']:
                raise StageError(f'{name}: 끝난 단계의 결과 파일이 바뀌었다')
            self.stages[name] = record
            return read(work / filename)
        failures = []
        for attempt in range(1, ATTEMPTS + 1):
            if work.exists():   # 앞선 시도의 흔적은 지우지 않고 옆에 둔다
                n = 1
                while (self.work / f'{name}.failed-{n}').exists():
                    n += 1
                work.replace(self.work / f'{name}.failed-{n}')
            work.mkdir(parents=True)
            material_links.link_tree(self.front / 'material', work / 'material')
            for key, value in inputs.items():
                if isinstance(value, (dict, list)):
                    write(work / key, value)
                else:
                    (work / key).write_bytes(str(value).encode('utf-8'))
            (work / 'task.md').write_bytes(task.encode('utf-8'))
            frozen = tree_hashes(work)
            started = time.time()
            print(json.dumps({'stage': f'v6-{name}', 'status': 'started', 'attempt': attempt}, ensure_ascii=False), flush=True)
            try:
                info = self.invoke(task + inline_inputs(work, frozen), work, f'v6-{name}')
                receipt = json.loads(info['text'])
                if receipt.get('path') != filename:
                    raise StageError('다른 파일을 썼다')
                body = (work / filename).read_bytes()
                if hashlib.sha256(body).hexdigest() != receipt.get('sha256'):
                    raise StageError('영수증의 지문이 파일과 다르다')
                for rel, expected in frozen.items():
                    if hashlib.sha256((work / rel).read_bytes()).hexdigest() != expected:
                        raise StageError('모델이 입력 파일을 바꿨다: ' + rel)
                value = json.loads(body.decode('utf-8-sig'))
                if check:
                    check(value)
            except Exception as error:   # 어떤 실패든 한 번 더 해 본다. 원문은 폴더에 남는다
                failures.append(f'{type(error).__name__}: {str(error)[:500]}')
                (work / 'failure.json').write_text(json.dumps({'attempt': attempt, 'error': failures[-1]}, ensure_ascii=False), encoding='utf-8')
                print(json.dumps({'stage': f'v6-{name}', 'status': 'failed', 'attempt': attempt, 'error': failures[-1][:200]}, ensure_ascii=False), flush=True)
                continue
            record = {'status': 'completed', 'attempt': attempt, 'file': filename, 'fileSha256': hashlib.sha256(body).hexdigest(),
                      'duration_ms': int((time.time() - started) * 1000), 'usage': info.get('usage', {}), 'session_id': info.get('session_id', ''),
                      'failures': failures}
            write(done, record)
            self.stages[name] = record
            print(json.dumps({'stage': f'v6-{name}', 'status': 'completed', 'attempt': attempt}, ensure_ascii=False), flush=True)
            return value
        raise StageError(f'{name}: ' + ' | '.join(failures))

    def optional(self, name: str, step):
        """오류로 남기고 넘어가는 단계(채우기·선지·의학 검토)."""
        try:
            return step()
        except Exception as error:
            self.stages[name] = {'status': 'failed', 'error': f'{type(error).__name__}: {str(error)[:800]}'}
            print(json.dumps({'stage': f'v6-{name}', 'status': 'skipped', 'error': str(error)[:200]}, ensure_ascii=False), flush=True)
            return None

    # ------------------------------------------------------------ 준비
    def prepare(self):
        self.front = self.out / 'front'
        self.front.mkdir(parents=True, exist_ok=True)
        info = Front(self.packet, self.front, model=self.model).prepare()
        # 자료가 무엇인지(사실)만 남긴다. 「S1이 다루지 않는 S2 내용은 범위 밖」 같은 앞선 판의 방침은 v6 지시문이 정한다.
        pages = {s['source_id']: s['page_count'] for s in info['sources']}
        scope = f"S1은 올해 필기({pages['S1']}쪽)" + (f", S2는 이 강의 족보({pages['S2']}쪽)다. 족보는 각 쪽 머리에 연도와 교수가 적혀 있다." if 'S2' in pages else '다.')
        self.info = {**info, 'scope': scope}
        self.pages = pages
        from studyez_contracts.roots import generation_v5 as v5
        exams = [s['id'] for s in self.packet['sources'] if map_tree.SOURCE_KINDS.get(s['id']) == 'jokbo']
        self.exam_index = v5.exam_index_of({sid: text_of(self.front / 'material' / (sid + '.md')) for sid in exams})
        self.items = {i['item_id']: i for s in self.exam_index['sources'] for i in s['items']}
        self.marked = v6.marked_record(info)
        self.paragraph = marked_paragraph(self.marked)
        self.marks = writer_marks(self.front / 'material' / 'S1.pdf')
        self.lines = writer_lines(self.front / 'material' / 'S1.pdf')
        self.common = {'input.json': self.info, EXAM_ITEMS: self.exam_index}

    # ------------------------------------------------------------ 단계
    def author(self) -> list[dict]:
        task = with_marked(Template(prompt('author.md')).substitute(title=self.packet['title'], filename='questions.json'), self.paragraph)
        self.author_task = task

        def check(value):
            if not (isinstance(value, dict) and isinstance(value.get('questions'), list) and value['questions']
                    and all(isinstance(q, dict) for q in value['questions'])):
                raise StageError('questions가 비었거나 모양이 다르다')
        value = self.call('author', task, 'questions.json', {**self.common, 'questions.schema.json': read(PROMPTS / 'questions.schema.json')}, check)
        return value['questions']

    def fill(self, base: list[dict]) -> list[dict]:
        """빠진 연결을 찾아 문항을 더 쓴다. 있는 문항은 코드가 그대로 둔다 — 새 문항만 받아 뒤에 붙인다."""
        author = prompt('author.md')
        part = lambda a, b: author[author.index(a):author.index(b)].rstrip()   # noqa: E731
        numbers = [int(q['id'][1:]) for q in base if isinstance(q.get('id'), str) and re.fullmatch(r'Q[0-9]{3}', q['id'])]
        task = Template(prompt('fill.md')).substitute(
            title=self.packet['title'], filename='cover.json', next='Q%03d' % (max(numbers, default=0) + 1),
            fields=author[author.index('- learning_page:'):].rstrip(),
            philosophy=part('# 2. 철학', '# 3. 형식'), format=part('# 3. 형식', '# 4. 규칙'), rules=part('# 4. 규칙', '# 5. 계약'))
        task = with_marked(task, self.paragraph)
        taken = {q.get('id') for q in base}
        padded: dict = {}

        def check(value):
            new = value.get('questions') if isinstance(value, dict) else None
            if not isinstance(new, list) or any(not isinstance(q, dict) for q in new):
                raise StageError('questions가 없다')
            padded.update(v6.pad_ids(new))        # Q65 → Q065: 자릿수만 다른 id는 코드가 맞춘다
            ids = [q.get('id') for q in new]
            if len(set(ids)) != len(ids) or taken & set(ids):
                raise StageError('새 문항의 id가 있는 문항과 겹친다')
        value = self.call('fill', task, 'cover.json', {**self.common, 'questions.json': {'questions': base}, 'marks.json': self.marks, 'lines.json': self.lines,
                                                       'questions.schema.json': read(PROMPTS / 'questions.schema.json')}, check)
        self.cover = {k: value.get(k, []) for k in ('exam', 'others', 'remarks', 'roots', 'marks', 'lines')}
        # 도장이 붙은 내용인데 묻는 문항이 없는 것을 센다. 막지 않고 보고만 한다.
        seen = {m.get('id'): m for m in self.cover['marks'] if isinstance(m, dict)}
        self.stages['fill']['marks'] = {
            'found': len(self.marks), 'missing': [m['id'] for m in self.marks if m['id'] not in seen],
            'unasked': [m['id'] for m in self.marks if m['id'] in seen and seen[m['id']].get('what') and not seen[m['id']].get('asked_by')]}
        drawn = {m.get('id'): m for m in self.cover['lines'] if isinstance(m, dict)}
        self.stages['fill']['lines'] = {'found': len(self.lines), 'missing': [m['id'] for m in self.lines if m['id'] not in drawn],
                                        'asked': sum(1 for m in self.lines if (drawn.get(m['id']) or {}).get('asked_by'))}
        renamed = {**padded, **v6.pad_ids(value['questions'])}   # 끝난 단계를 다시 읽을 때도 같은 결과가 되게
        if renamed:
            self.stages['fill']['paddedIds'] = renamed
        return value['questions']

    def check(self, questions: list[dict]) -> list[dict]:
        """코드가 먼저 보고 걸린 문항만 모델이 고친다. 두 번 고쳐도 남으면 멈춘다. 문항을 빼지 않는다."""
        record = {'normalized': {}, 'repairs': []}
        renamed = v6.pad_ids(questions)
        if renamed:
            record['paddedIds'] = renamed
        for attempt in range(3):
            for q in questions:
                changed = v6.normalize(q) if isinstance(q, dict) else []
                if changed:
                    record['normalized'][q.get('id')] = sorted(set(record['normalized'].get(q.get('id'), []) + changed))
            found = v6.question_errors(questions, set(self.items), self.pages)
            if not found:
                break
            if attempt == 2:
                raise StageError('형식 오류가 두 번 고친 뒤에도 남았다: ' + ', '.join(f'{k}({v[0]})' for k, v in found.items()))
            wrong = [q for q in questions if isinstance(q, dict) and q.get('id') in found]
            task = Template(prompt('repair.md')).substitute(filename='repaired.json')
            value = self.call(f'repair-{attempt + 1}', task, 'repaired.json',
                              {'questions.json': {'questions': wrong}, 'errors.json': {str(k): v for k, v in found.items()}, 'author-task.md': self.author_task})
            fixed = {q['id']: q for q in value.get('questions', []) if isinstance(q, dict) and q.get('id') in found}
            questions = [fixed.get(q.get('id'), q) if isinstance(q, dict) else q for q in questions]
            record['repairs'].append({'attempt': attempt + 1, 'questions': sorted(str(k) for k in found), 'returned': sorted(fixed)})
        self.stages['check'] = {'status': 'completed', **record}
        return questions

    @staticmethod
    def _correct(q) -> list[str]:
        if q['format'] == 'list': return list(q['answers'])
        if q['format'] == 'sequence': return [' → '.join(q['answers'])]
        if q['format'] == 'cloze': return [' / '.join(v6.blanks(q))]
        return [q['answers'][0]]

    @staticmethod
    def _shown(q, w):
        need = len(q['answers']) if q['format'] == 'sequence' else len(v6.blanks(q)) if q['format'] == 'cloze' and len(v6.blanks(q)) > 1 else 0
        if not need:
            return (w.get('text') or '').strip() or None
        parts = [str(p).strip() for p in w.get('parts') or []]
        if len(parts) != need or not all(parts):
            return None
        if q['format'] == 'sequence' and sorted(map(_norm, parts)) != sorted(map(_norm, q['answers'])):
            return None
        return (' → ' if q['format'] == 'sequence' else ' / ').join(parts)

    def block_pool(self) -> dict:
        """같은 과목 다른 강의의 짧은 정답들(오답 재료). 이 PC에서 게시한 판만, 강의마다 가장 최근 게시 하나.

        `runner.root_choices._published`는 v6 실행(`v6/result.json`)을 보지 않아 여기서 따로 훑는다. 서버를 부르지 않는다."""
        from studyez_contracts.roots import mcq
        found: dict[str, list] = {}
        for folder in self.out.parent.glob('*/'):
            try:
                packet, posted = read(folder / 'packet.json'), read(folder / 'published.json')
                path = next(p for p in (folder / FOLDER / 'result.json', folder / 'generation' / 'result.json', folder / 'result.json') if p.is_file())
                stamp = (folder / 'published.json').stat().st_mtime
            except (OSError, ValueError, StopIteration):
                continue
            run_id = packet.get('runId')
            if packet.get('subject') != self.packet['subject'] or posted.get('status') != 'ready' or not run_id or run_id == self.packet['runId']:
                continue
            found.setdefault(run_id, []).append((stamp, posted.get('revision'), path))
        lectures = []
        for _, rows in sorted(found.items()):
            for _, revision, path in sorted(rows, key=lambda r: r[0], reverse=True):
                try:
                    document = read(path)['document']
                except (OSError, ValueError, KeyError):
                    continue
                if document.get('revision') == revision:   # 게시 응답의 판과 결과 문서의 판이 같은 것만
                    lectures.append({'title': document.get('title', ''), 'facts': mcq.lecture_facts(document, limit=BLOCK_FACTS)})
                    break
        return {'subject': self.packet['subject'], 'lectures': lectures}

    def choices(self, questions: list[dict], only=None, block=None) -> dict:
        """모델은 오답만 쓴다. 정답 선지는 코드가 문항의 정답을 그대로 넣는다. 오답이 2개가 안 되면 그 문항은 선지 없이 남는다."""
        targets = [q['id'] for q in questions if q['format'] in CHOICE_FORMATS and (only is None or q['id'] in only)]   # only: 게시된 판에서 선지가 없는 문항만 채울 때
        task = Template(prompt('choices.md')).substitute(title=self.packet['title'], filename='choices.json')
        keep = ('id', 'format', 'question', 'answers', 'options', 'explanation', 'learning_page', 'exam', 'image')

        def check(value):
            if not (isinstance(value, dict) and isinstance(value.get('choices'), list)):
                raise StageError('choices가 없다')
            copied, counted = copied_why(value['choices'], {q['id']: q['format'] for q in questions})
            if counted and copied / counted > COPIED_WHY_LIMIT:
                raise StageError(f'오답 이유를 오답마다 쓰지 않고 복사했다: {copied}/{counted}문항')
        block = block or self.block_pool()   # block: 게시된 판의 선지를 다시 쓸 때 운영에서 읽은 문서로 만든 재료
        by = {q['id']: q for q in questions}
        grouped = {i: g for i in targets if (g := v6.choice_groups(by[i]))}
        value = self.call('choices', task, 'choices.json', {**self.common, 'questions.json': {'questions': [{k: q[k] for k in keep} for q in questions]},
                                                            'targets.json': {'targets': targets}, 'block.json': block,
                                                            'groups.json': {'groups': {i: [{'group': n, **g} for n, g in enumerate(found)] for i, found in grouped.items()}}}, check)
        rows = {r.get('id'): r for r in value['choices'] if isinstance(r, dict)}
        result, skipped, dropped = {}, {}, []
        for i in targets:
            q, row = by[i], rows.get(i)
            if row is None:
                skipped[i] = '모델이 줄을 쓰지 않았다'
                continue
            if i in grouped:
                made = self._grouped(i, grouped[i], row, dropped)
                if isinstance(made, str):
                    skipped[i] = made
                else:
                    result[i] = made
                continue
            right = self._correct(q)
            taken, stem, good = {_norm(t) for t in right}, _norm(q['question']), []
            head = _listed(q, right)
            if head and any(_tagged(t, head) for t in right):
                skipped[i] = '발문이 든 후보 가운데 정답에만 수치가 붙어 있다'
                continue
            for w in row.get('wrong') or []:
                text = self._shown(q, w) if isinstance(w, dict) else None
                why = ('모양이 형식과 다르다' if text is None else '정답과 같다' if _norm(text) in taken
                       else '이유가 없다' if not str(w.get('why_wrong') or '').strip()
                       else ('발문이 든 후보가 아니다' if not _in_stem(text, head) else '발문의 후보에 수치를 붙였다' if _tagged(text, head) else '') if head
                       else '발문에 그대로 있다' if q['format'] != 'cloze' and _in_stem(text, stem)
                       else '족보 id가 색인에 없다' if w.get('from') == 'jokbo' and w.get('exam') not in self.items
                       else _cue(right, text))
                if why:
                    dropped.append([i, text or '', why])
                    continue
                taken.add(_norm(text))
                good.append({'text': text, 'from': w.get('from') if w.get('from') in ('jokbo', 'lecture', 'block', 'made') else 'made',
                             'exam': w.get('exam') or '', 'why_wrong': str(w['why_wrong']).strip()})
            if len(good) < (1 if head else MIN_WRONG):
                skipped[i] = str(row.get('skip') or '').strip() or f'쓸 수 있는 오답 {len(good)}개'
                continue
            ordered = sorted([*((t, None) for t in right), *((w['text'], w) for w in good)],
                             key=lambda p: hashlib.sha256(f'{i}\n{_norm(p[0])}'.encode()).hexdigest())
            result[i] = {'choices': [{'id': IDS[n], 'text': t} for n, (t, _) in enumerate(ordered)],
                         'correct_ids': [IDS[n] for n, (_, w) in enumerate(ordered) if w is None],
                         'wrong': {IDS[n]: {k: w[k] for k in ('from', 'exam', 'why_wrong')} for n, (_, w) in enumerate(ordered) if w is not None},
                         **({'listed': True} if head else {})}
            slots = _slots(q, row.get('slots'))
            if slots:
                result[i]['slots'] = slots      # 순서대로 고르기(2026-12-10 ordered-pick): 대상마다 답하는 list 문항의 자리 이름
            elif row.get('slots'):
                dropped.append([i, ' / '.join(str(s) for s in row['slots']) if isinstance(row['slots'], list) else str(row['slots']), '자리 이름이 정답과 맞지 않는다'])
        self.stages['choices'].update(targets=len(targets), attached=len(result), skipped=skipped, dropped=dropped, blockLectures=len(block['lectures']),
                                      grouped=len(grouped), groupedAttached=sum(1 for i in result if i in grouped),
                                      slotted=sum(1 for c in result.values() if c.get('slots')))
        return result

    def _grouped(self, i: str, found: list[dict], row: dict, dropped: list):
        """나눠 묻는 문항의 선지 칸, 또는 선지 없이 두는 이유. 묶음마다 오답이 MIN_WRONG개는 있어야 한다."""
        from studyez_contracts.roots import mcq
        taken = [{_norm(g['correct'])} for g in found]
        good: list[list[dict]] = [[] for _ in found]
        for w in row.get('wrong') or []:
            n = w.get('group') if isinstance(w, dict) else None
            text = (w.get('text') or '').strip() if isinstance(w, dict) and isinstance(w.get('text'), str) else ''
            why = ('묶음 번호가 없다' if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(found) else '글이 없다' if not text
                   else '정답과 같다' if _norm(text) in taken[n] else '이유가 없다' if not str(w.get('why_wrong') or '').strip()
                   else '족보 id가 색인에 없다' if w.get('from') == 'jokbo' and w.get('exam') not in self.items
                   else _cue([found[n]['correct']], text))
            if why:
                dropped.append([i, text, why])
                continue
            taken[n].add(_norm(text))
            good[n].append({'text': text, 'from': w.get('from') if w.get('from') in ('jokbo', 'lecture', 'block', 'made') else 'made',
                            'exam': w.get('exam') or '', 'why_wrong': str(w['why_wrong']).strip()})
        short = [g['label'] for g, rows in zip(found, good, strict=True) if len(rows) < MIN_WRONG]
        if short:
            return str(row.get('skip') or '').strip() or f"오답이 {MIN_WRONG}개 미만인 묶음: {', '.join(short)}"
        choices, correct, wrong = [], [], {}
        for n, (g, rows) in enumerate(zip(found, good, strict=True)):
            ordered = sorted([(g['correct'], None), *((w['text'], w) for w in rows)],
                             key=lambda p, n=n: hashlib.sha256(f'{i}|{n}|{_norm(p[0])}'.encode()).hexdigest())
            for text, w in ordered:
                cid = mcq.choice_id(i, text, n)
                choices.append({'id': cid, 'text': text, 'group': n})
                if w is None:
                    correct.append(cid)
                else:
                    wrong[cid] = {k: w[k] for k in ('from', 'exam', 'why_wrong')}
        return {'groups': found, 'choices': choices, 'correct_ids': correct, 'wrong': wrong}

    def review(self, questions: list[dict], chosen: dict) -> list[dict]:
        """표시만 한다. 문항을 고치거나 빼지 않는다. 선지는 검토가 지목한 오답만 뺀다."""
        task = Template(prompt('review.md')).substitute(title=self.packet['title'], filename='reviews.json')
        keep = ('id', 'format', 'question', 'answers', 'options', 'explanation', 'learning_page', 'exam', 'image')

        def check(value):
            if not (isinstance(value, dict) and isinstance(value.get('reviews'), list)):
                raise StageError('reviews가 없다')
        value = self.call('review', task, 'reviews.json', {
            **self.common, 'questions.json': {'questions': [{k: q[k] for k in keep} for q in questions]},
            # 오답을 쓴 쪽의 이유는 주지 않는다
            'choices.json': {'choices': {i: {'choices': c['choices'], 'correct_ids': c['correct_ids'],
                                             **({'groups': [g['label'] for g in c['groups']]} if c.get('groups') else {})} for i, c in chosen.items()}}}, check)
        removed, lost = [], []
        for c in value.get('choices') or []:
            row = chosen.get(c.get('id')) if isinstance(c, dict) else None
            hit = next((o for o in row['choices'] if _norm(o['text']) == _norm(c.get('text')) and o['id'] not in row['correct_ids']
                        and (not row.get('groups') or c.get('group') in (None, o['group']))), None) if row else None
            if hit is None:
                continue
            row['choices'].remove(hit)
            row['wrong'].pop(hit['id'], None)
            removed.append([c['id'], hit['text'], str(c.get('reason') or '')[:300]])
        def short(row):
            if not row.get('groups'):
                return len(row['wrong']) < (1 if row.get('listed') else MIN_WRONG)
            return any(sum(1 for o in row['choices'] if o['group'] == n and o['id'] in row['wrong']) < MIN_WRONG for n in range(len(row['groups'])))
        for i in [i for i, row in chosen.items() if short(row)]:
            lost.append(i)
            del chosen[i]
        self.stages['review'].update(removedChoices=removed, lostChoices=lost)
        return [r for r in value['reviews'] if isinstance(r, dict)]

    def stimuli(self, questions: list[dict]) -> dict:
        """이미지 문항: 쪽 그림에서 영역을 잘라 문항 그림으로. 1MB를 넘으면 줄인다.

        그림은 PyMuPDF로 다룬다 — 앞 단계가 쪽 그림을 만들 때 쓰는 것이라 러너에 늘 있다(Pillow는 설치 목록에 없다)."""
        import pymupdf
        sources = {s['id']: s for s in self.packet['sources']}
        out = {}
        for q in questions:
            image = q['image']
            if not image:
                continue
            page = pymupdf.Pixmap(str(self.front / 'material' / f"{image['source_id']}-{image['page']:04d}.png"))
            if page.alpha:
                page = pymupdf.Pixmap(page, 0)
            w, h = page.width, page.height
            left, top, right, bottom = image['crop']
            x0, y0 = int(left * w), int(top * h)
            box = pymupdf.IRect(x0, y0, min(w, max(int(right * w), x0 + 1)), min(h, max(int(bottom * h), y0 + 1)))
            cut = pymupdf.Pixmap(page.colorspace, box, False)
            cut.copy(page, box)
            cut.set_origin(0, 0)
            while True:
                side = max(cut.width, cut.height)
                if side > MAX_IMAGE_SIDE:
                    cut = pymupdf.Pixmap(cut, max(1, cut.width * MAX_IMAGE_SIDE // side), max(1, cut.height * MAX_IMAGE_SIDE // side))
                body = cut.tobytes('png')
                if len(body) <= MAX_IMAGE_BYTES or min(cut.width, cut.height) < 64:
                    break
                cut = pymupdf.Pixmap(cut, max(1, int(cut.width * 0.8)), max(1, int(cut.height * 0.8)))
            out[q['id']] = [{'source_id': image['source_id'], 'source_sha256': sources[image['source_id']]['sha256'], 'page': image['page'],
                             'crop': image['crop'], 'sha256': hashlib.sha256(body).hexdigest(), 'width': cut.width, 'height': cut.height,
                             'png_base64': base64.b64encode(body).decode()}]
        return out

    # ------------------------------------------------------------ 전체
    def run(self) -> dict:
        result_path = self.work / 'result.json'
        if result_path.exists():
            return read(result_path)
        self.work.mkdir(parents=True, exist_ok=True)
        self.prepare()
        base = self.author()                                       # 실패하면 멈춘다
        self.cover = {}
        new = self.optional('fill', lambda: self.fill(base)) or []
        questions = self.check(base + new)                         # 실패하면 멈춘다
        chosen = self.optional('choices', lambda: self.choices(questions)) or {}
        reviews = self.optional('review', lambda: self.review(questions, chosen))
        print(json.dumps({'stage': 'v6-assemble', 'status': 'started'}, ensure_ascii=False), flush=True)
        # marked-links/1: 짚은 쪽에도 있는 연결을 묻는 다른 쪽 문항(코드가 쪽 글로 판단한다. 모델을 부르지 않는다).
        links = v6.marked_links(questions, self.marked, page_texts(self.front / 'material' / 'S1.pdf', v6.marked_pages(self.marked))) if self.marked else {}
        sources = [{'source_id': s['source_id'], 'label': s['label'], 'sha256': s['sha256'],
                    'kind': 'exam' if s['kind'] == 'jokbo' else 'notes', 'page_count': s['page_count']} for s in self.info['sources']]
        built = v6.assemble(subject=self.packet['subject'], run_id=self.packet['runId'], title=self.packet['title'], revision=self.packet['revision'],
                            sources=sources, scope=self.info['scope'], questions=questions, items=self.items, stimuli=self.stimuli(questions),
                            marked=self.marked, exam_date=self.packet.get('examDate'), cover=self.cover, marks=self.marks, lines=self.lines,
                            no_own=True, links=links)
        document = built['document']
        table = built['table']['questions']
        from collections import Counter
        ids = {q['id'] for q in questions}
        manifest = {
            'pipelineVersion': v6.POLICY, 'inputHash': self.packet['inputHash'], 'model': codex.model_name(self.model),
            'stages': [{'name': name, **self.stages.get(name, {'status': 'not_run'})} for name in ('author', 'fill', 'check', 'choices', 'review')],
            'v6': {'questions': questions, 'examItems': self.items, 'marked': self.marked, 'order': built['order'], 'skippedPrerequisites': built['skipped'],
                   'authored': len(base), 'filled': len(new), 'cover': self.cover, 'coverBasis': v6.COVER_BASIS,
                   'emphasisBasis': v6.NO_OWN_EMPHASIS, 'choices': chosen,
                   'reviews': reviews if reviews is not None else [], 'medicalReviewed': reviews is not None,
                   'markedParagraph': bool(self.paragraph), 'writerMarks': self.marks, 'writerLines': self.lines,
                   **({'markedLinks': links} if links else {})},
            'questionImportance': {k: {'tier': r['tier'], 'score': r['score'], 'rule': r['rule'], 'basis': r['basis']} for k, r in table.items()},
            'tiers': dict(Counter(r['tier'] for r in table.values())),
        }
        # 기존 읽는 쪽(학생 화면의 검토 의견·관리자 보고)이 찾는 칸은 빈 값으로라도 둔다.
        manifest['medicalFinal'] = reviews is not None
        result = {'brief': {'targets': []}, 'document': document,
                  'sourceAudit': {'input_issues': [], 'question_checks': {'reviews': []}, 'review': {'coverage': []}},
                  'medical': v6.medical(reviews or [], ids),
                  'validation': {'pass': True, 'errors': v6.bank_errors(document), 'warnings': []}, 'manifest': manifest}
        v6.validate_result(result, self.packet)
        mcq_asset = v6.mcq_asset(document, chosen)
        write(self.work / 'mcq.json', mcq_asset)
        write(self.work / 'order.json', v6.order_asset(document, questions, chosen, mcq_asset))
        write(result_path, result)
        print(json.dumps({'stage': 'v6-assemble', 'status': 'completed', 'questions': len(questions), 'tiers': manifest['tiers']}, ensure_ascii=False), flush=True)
        return result


def main(argv=None):
    p = argparse.ArgumentParser(description='Main-Quiz v6 (map-tree/6): 출제 → 채우기 → 형식 검사 → 선지 → 의학 검토 → 조립')
    p.add_argument('--packet', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--model')
    a = p.parse_args(argv)
    try:
        Run(read(a.packet), a.out, model=a.model).run()
    except Exception as error:
        print('Main-Quiz v6 보류: ' + str(error)[:2000], flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
