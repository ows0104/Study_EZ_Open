"""Main-Quiz v6 (`map-tree/6`, `root-generation/6`; docs/changes/2026-12-01-main-quiz-v6-runner).

모델은 문항만 쓴다(출제 → 채우기). 등급·학습 순서·공개 문서의 뼈대는 이 모듈의 코드가 만든다.
개념 지도는 없다: 문항마다 개념·관계·목표·방향·대응·포인트·범위 결과를 하나씩 만들어 `roots/1` 문서를 조립하고
`concept_map: "none"`으로 표시한다. 모델 판정이 들어가는 칸은 없다.

공개 문서의 `generation_policy`는 `root-generation/4`다 — 서버의 과제별 학습 상태·기록 승계가 그 값에 걸려 있다.
판 이름 `/6`은 packet과 manifest에만 쓴다(/5와 같은 방식).

DB·서버·모델 실행·그림 처리에 의존하지 않는다. 그림은 러너가 잘라 `stimuli`로 넘긴다.
"""
from __future__ import annotations

import re

from studyez_contracts.bank import importance as imp
from studyez_contracts.learning_links.validate import require

PIPELINE = 'map-tree/6'
POLICY = 'root-generation/6'
DOCUMENT_POLICY = 'root-generation/4'
METHOD = 'question-set/6'
RESULT_KEYS = {'brief', 'document', 'sourceAudit', 'medical', 'validation', 'manifest'}

FORMATS = ('basic', 'list', 'cloze', 'ox', 'sequence', 'mcq')
EMPHASIS = ('learning_objective', 'slide_emphasis', 'professor_remark', 'writer_stamp', 'writer_mark', 'last_year_emphasis')
QUESTION_KEYS = ('id', 'format', 'question', 'answers', 'options', 'explanation', 'learning_page', 'prerequisites', 'exam',
                 'forecast', 'emphasis', 'image')
REVIEW_KINDS = {'wrong': '자료를 잘못 옮김', 'conflict': '자료끼리 다름', 'current': '현재 의학과 다름'}
_BLANK = re.compile(r'\{([^{}]*)\}')
_ID = re.compile(r'^Q[0-9]{3}$')

# ── 등급 (사용자 2026-12-01) ─────────────────────────────────────────────────
# 기존 계산(bank.importance)에 사실 근거만 넣는다. v6에서 다른 것:
# - 학습목표·Summary는 1.0점(한 쪽에 18문항이 걸려 그것만으로 Core가 됐다).
# - 슬라이드 강조가 문항의 30% 넘게 붙은 강의에서는 슬라이드 강조를 세지 않는다.
# - 물려받기: max(원래 등급, 위에 선 문항의 등급 - 1).
# - 족집게형 강의(marked): 짚은 쪽 문항은 Core 이상, 다른 교수 족보는 참고로만.
#
# 족집게형 강의의 짚지 않은 쪽(사용자 2026-12-01):
# - 보통 강의의 Optional은 그대로 둔다. v6는 문항 수가 줄어 Optional도 풀 만하다(사용자 2026-12-01).
# - 족집게형 강의에서는 Optional에 뜻이 있다: 교수가 짚지 않은 쪽이다. 짚지 않은 쪽 문항은 Optional이 기본이고,
#   오르는 길은 셋뿐이다 — 교수가 따로 시험에 낸다고 했거나 강조한 말(forecast), 올해 담당 교수가 실제로 낸 족보,
#   짚은 쪽 문항이 딛고 선 문항(물려받기). 슬라이드 강조·필기자 표시·학습목표로는 오르지 않는다.
#   「다른 쪽에서는 정말 알아야 할 것만」을 문항 수가 아니라 등급으로 지킨다: 생식자 발생에서 짚지 않은 쪽 41문항 중 11개가 Core였다.
OBJECTIVE_WEIGHT, COMMON_SLIDE_EMPHASIS, MARKED_FLOOR = 1.0, 0.30, 'Core'

# ── 채우기가 적은 이음 (cover-basis/1, 사용자 2026-12-02; docs/changes/2026-12-02-v6-cover-basis) ─────────────────
# 채우기(fill)는 족보 선지·도장·교수의 말마다 「그것을 답 자리에서 묻는 문항」을 cover.json에 적는다. 등급은 그것을 읽지 않았다:
# 태아 성장 14쪽의 유잔 구조 문항 다섯이 전부 Optional이었다(족보가 다섯 번 꺾은 선지, 「족보!」 도장).
# v6 10편에서 꺾은 선지를 묻는 문항 192개 중 164개가 exam 칸이 비었다 — exam은 「답이 족보의 판단과 같을 때만」 적기 때문이다.
# - 올해 교수 족보의 오답 선지가 꺾은 연결을 답으로 묻는 문항: 1점(정답으로 낸 것은 해마다 2점 그대로).
#   2점으로 세면 10편의 Must-Know가 91 → 188이 됐다(선지 하나에 문항 여럿이 걸린다). 1점은 91 → 97.
# - 다른 교수 족보의 꺾은 선지: 0.5점(다른 교수가 정답으로 낸 것과 같은 값).
# - 족보 문항의 정답이 말한 연결을 답으로 묻는 문항: 문항이 exam에 적지 않았으면 그 족보 문항을 적은 것으로 센다
#   (올해 교수는 해마다 2점, 다른 교수는 0.5점 — exam 칸과 같은 값).
# - 도장·교수의 말이 붙은 내용을 묻는 문항: 문항이 그 강조를 적지 않았으면 그 강조(writer_stamp·professor_remark)로 센다.
# - 올해 교수 족보가 적은 편(few-own/1): 사용자 2026-12-02 「이 교수님은 올해 교수님 족보가 적으니까 족보관련 개념 점수를
#   높여도 될듯. 올리자.」「낸해가 적으면 그 교수 족보의 점수를 높이라는 거였어.」
#   적다 = 올해 교수가 낸 해가 한 해뿐(사용자가 고름. v6 10편 중 4편: 태아 성장 3문항·생리적 변화 3·발생 3주 4·발생 1~2주 5,
#   나머지는 2해 이상 6~17문항). 한 해로는 정답으로 낸 연결도 2점(Core)에서 멈춘다. 그런 편에서는
#   · 올해 교수의 족보를 1.5배로 센다: 정답 3점, 꺾은 선지 1.5점(사용자가 고름. 두 배면 발생 3주의 Must-Know가 3 → 12).
#   · 글자가 「족보」인 도장에 0.5점을 더 준다(도장 0.5 + 0.5 = 1점). 다른 편에서는 더하지 않는다(사용자 「적은 편에서만 1점」).
#     태아 성장 14쪽 「족보!」 도장의 Q120·Q121은 도장 0.5점만으로 Optional이었다. 도장의 글자는 PDF에서 코드가 읽는다.
#     족집게형 강의에는 도장 점수를 더하지 않는다(짚은 쪽은 이미 Core 이상이고 짚지 않은 쪽은 도장으로 오르지 않는다).
#   다른 교수의 족보는 0.5점 그대로다. 올해 교수 문항이 하나도 없는 편은 앞선 규칙 그대로다(다른 교수의 문항을 올해 것처럼).
# 족집게형 강의의 짚지 않은 쪽은 그대로다: 올해 교수가 정답으로 낸 족보와 예고로만 오른다.
# 필기자의 밑줄·형광펜(writer-lines/1, 사용자 2026-12-02 「05가 이상하네」→「진행」; docs/changes/2026-12-02-v6-writer-lines):
# writer_mark(필기자의 형광펜·밑줄, 바닥 Important)는 문항이 스스로 적을 때만 붙었고 편마다 적는 정도가 달랐다 —
# 261202_05는 표시 88개에 1문항, 같은 날 07은 87개에 26문항. 표시의 자리와 글자는 코드가 PDF에서 읽어 채우기에 쪽마다 주고(lines.json),
# 채우기는 그 내용을 답 자리에서 묻는 문항을 cover.json의 lines에 적는다. 등급은 그 문항에 writer_mark를 더한다(문항이 이미 적었으면 그대로).
# 점수는 그대로다(바닥 Important). 족집게형 강의의 짚지 않은 쪽은 이것으로 오르지 않는다(앞선 규칙 그대로). lines가 없는 cover는 앞선 계산과 같다.
COVER_BASIS = 'cover-basis/1'
TWIST_WEIGHTS = {'exam_twist': 1.0, 'other_exam_twist': 0.5, 'exam_stamp': 0.5, 'important_stamp': 0.5}   # v6만의 근거 종류(공용 종류에 없다)
SHOWN_AS = {'exam_twist': 'other_exam', 'other_exam_twist': 'other_exam', 'exam_stamp': 'writer_stamp',
            'important_stamp': 'writer_stamp'}   # 목표의 시험 축에 보일 때
EXAM_STAMP_WORD = '족보'
FEW_OWN_YEARS, FEW_OWN_FACTOR = 1, 1.5
# 올해 교수의 족보는 두 해까지만 센다(사용자 2026-12-02 「중첩에 제한을 두어야할듯. 최대 2번?」): 소아의 신체 발달 Q029가
# 정답 이음으로 일곱 해가 붙어 16점이 됐다. 두 해면 이미 4점(Must-Know)이라 등급은 달라지지 않고 점수만 멈춘다.
EXAM_YEARS_CAP = 2
# 올해 교수 문항이 하나도 없는 편(no-own/2, 사용자 2026-12-02 「올해 교수가 없는 편은 그 바로 전년도만 2점, 1점, 나머지는 1점 0.5점」):
# 족보의 가장 최근 해만 올해 교수의 것처럼 세고(정답 2점, 꺾은 선지 1점), 그 앞의 해들은 정답 1점·꺾은 선지 0.5점으로 센다.
# 아홉 해를 전부 올해 것처럼 세면 소아의 신체 발달의 Must-Know가 24 → 41이 됐다. cover-basis/1로 조립할 때만 본다.
NO_OWN_OLDER_EXAM = 1.0
# 올해 교수 기출이 없는 편의 강조(no-own-emphasis/1, 사용자 2026-12-08 「중요 도장의 점수를 좀 올리고, 교수의 말, 슬라이드 강조도
# 조금 올리자」→ 범위 「편 단위」·점수 「도장 1.0·말 1.5·슬라이드 1.5」; docs/changes/2026-12-08-v6-no-jokbo-emphasis):
# 올해 교수 족보 문항이 하나도 없는 편(족보가 아예 없는 편 포함)은 족보 말고는 시험을 가리키는 것이 강의 안의 강조뿐이다.
# 그런 편에서만 교수의 말 1 → 1.5, 슬라이드 강조 1 → 1.5(흔한 편의 0점은 그대로), 글자가 「중요」인 도장 0.5 → 1점.
# 의학연구 1의 그런 6편(462문항): Must-Know/Core/Important/Optional 33/153/168/108 → 36/190/144/92.
# 족집게형 강의는 그대로다. 결과의 manifest.v6.emphasisBasis가 이 값일 때만 이렇게 센다(없으면 앞선 계산 — 앞선 러너의 결과도 받는다).
NO_OWN_EMPHASIS = 'no-own-emphasis/1'
NO_OWN_WEIGHTS = {'professor_remark': 1.5, 'slide_emphasis': 1.5}
IMPORTANT_STAMP_WORD = '중요'
# 짚은 쪽에도 있는 연결(marked-links/1, 사용자 2026-12-22 「나 안으로 만들되, 짚은 쪽은 학생에게도 보여주면 좋겠어」;
# docs/changes/2026-12-22-marked-page-links): 문항은 쪽을 하나만 적는다. 같은 연결이 짚은 쪽과 그 옆 쪽에 다 있는데 옆 쪽으로 적힌
# 문항은 짚지 않은 쪽 문항이라 Optional이 됐다 — 생성발 1 시험 6번(epiblast → 외배엽)을 묻던 발생 1~2주 Q031·Q074(14쪽)와
# 발생 3주 Q017(14쪽)이 그랬다. 그 연결은 짚은 쪽(15쪽·42쪽)에도 있었다.
# 러너가 코드로 판단한다(모델을 부르지 않는다): 짚은 쪽 한 장의 글에 문항의 답 열쇠말 60% 이상과 발문 열쇠말 하나 이상이 함께 있으면
# 그 쪽에도 있는 연결이다. 강의록은 한글과 영어가 섞여 있어(외배엽 ↔ ectoderm) 같은 편 문항이 적은 「한글(영어)」 짝을 사전으로 쓴다.
# 결과는 manifest.v6.markedLinks({문항 id: [쪽]})로 남고, 등급은 그 문항을 짚은 쪽 문항으로 친다(Core 바닥). 그 쪽은 문항의 인용 쪽에도 싣는다.
# 문항의 learning_page는 바꾸지 않는다(학생 화면의 근거 슬라이드가 요약 쪽으로 바뀌지 않게). markedLinks가 없는 결과는 앞선 계산과 같다.
LINK_ANSWER_SHARE = 0.6
_TERM = re.compile(r'[A-Za-z][A-Za-z\-]{3,}|[가-힣]{2,}')
_PAIR = re.compile(r'([가-힣]{2,})\s*\(([A-Za-z][A-Za-z \-]{2,})\)')
LINK_STOP = frozenset('무엇 어느 어떤 무엇인가 것은 이루는 되는 하는 있는 위해 때의 그림 표시 각각 쓰시오 이름 무엇이라 하는가 구조 세포 발생 형성 배아 '
                      'the and with from that this what which'.split())


def _squash(text: str) -> str:
    return re.sub(r'\s+', '', text.lower())


_PARTICLE = tuple('은는이가을를의에도와과로')


def _terms(text: str) -> list[str]:
    """열쇠말. 한글 말 끝의 조사 한 글자는 뗀다(「두겹배아원반의」 → 「두겹배아원반」)."""
    out = []
    for t in _TERM.findall(text):
        t = t[:-1] if len(t) >= 3 and '가' <= t[-1] <= '힣' and t.endswith(_PARTICLE) else t
        if t.lower() not in LINK_STOP:
            out.append(_squash(t))
    return out


def marked_links(questions: list[dict], marked, page_texts: dict[int, str]) -> dict[str, list[int]]:
    """짚지 않은 쪽 문항 중 그 연결이 짚은 쪽 글에도 있는 것 → {문항 id: [짚은 쪽]} (marked-links/1).

    `page_texts`: {쪽 번호: 그 쪽의 글(슬라이드 글 + 필기)}. 짚은 쪽만 있으면 된다. 같은 입력이면 늘 같은 결과다."""
    on = marked_pages(marked)
    if not on:
        return {}
    pages = {n: _squash(page_texts.get(n) or '') for n in on}
    pair: dict[str, set] = {}
    for q in questions:
        blob = ' '.join([q.get('question') or '', *map(str, q.get('answers') or []), q.get('explanation') or ''])
        for ko, en in _PAIR.findall(blob):
            ko, en = _squash(ko), _squash(en)
            pair.setdefault(ko, set()).add(en)
            pair.setdefault(en, set()).add(ko)
    found = lambda t, text: t in text or any(x in text for x in sorted(pair.get(t, ())))   # noqa: E731
    out = {}
    for q in questions:
        if q.get('learning_page') in on:
            continue
        answer = _terms(' '.join(map(str, q.get('answers') or [])))
        cue = [t for t in _terms(q.get('question') or '') if t not in answer]
        if not answer or not cue:
            continue
        hit = [n for n in on if sum(found(t, pages[n]) for t in answer) / len(answer) >= LINK_ANSWER_SHARE
               and any(found(t, pages[n]) for t in cue)]
        if hit:
            out[q['id']] = hit
    return out


def blanks(question: dict) -> list[str]:
    return [m.strip() for m in _BLANK.findall(question.get('question') or '')]


def choice_groups(question: dict) -> list[dict] | None:
    """나눠 묻는 문항의 묶음 [{label, correct}] 또는 None. v6 모양의 문항을 본다.

    공개 문서에서 `mcq.groups`가 읽는 것과 같은 기준이다: 빈칸이 여럿인 cloze는 빈칸마다, 답이 모두 「이름: 값」인 나열은 이름마다."""
    from studyez_contracts.roots import mcq
    if question.get('format') == 'cloze':
        found = [{'label': f'빈칸 {i + 1}', 'correct': b} for i, b in enumerate(blanks(question))]
    elif question.get('format') == 'list':
        hits = [mcq._LABELED.match(a) if isinstance(a, str) else None for a in question.get('answers') or []]
        if not hits or not all(hits) or len({mcq.normalized(m.group(1)) for m in hits}) != len(hits):
            return None
        found = [{'label': m.group(1).strip(), 'correct': m.group(2).strip()} for m in hits]
    else:
        return None
    return found if 2 <= len(found) <= mcq.MAX_GROUPS else None


def pad_ids(questions: list) -> dict[str, str]:
    """`Q65`처럼 자릿수만 다른 id를 `Q065`로 맞춘다. 선행 문항이 가리키는 곳도 같이 바꾼다. {옛 id: 새 id}.

    2026-12-01 시험(발생 1~2주): 채우기가 새 문항 20개를 Q65~Q84로 썼다. 수선은 id를 그대로 두라는 지시라 고치지 못했고
    그 강의 전체가 형식 검사에서 멈췄다. 뜻이 같은 것은 코드가 맞춘다. 맞춘 id가 다른 문항과 겹치면 건드리지 않는다(형식 오류로 남는다)."""
    ids = [q.get('id') for q in questions if type(q) is dict]
    renamed = {}
    for i in ids:
        if type(i) is str and re.fullmatch(r'Q[0-9]{1,2}', i):
            padded = 'Q' + i[1:].zfill(3)
            if padded not in ids and padded not in renamed.values():
                renamed[i] = padded
    if renamed:
        for q in questions:
            if type(q) is not dict:
                continue
            if q.get('id') in renamed:
                q['id'] = renamed[q['id']]
            if type(q.get('prerequisites')) is list:
                # 세 자리 id가 따로 있는 문항을 가리키던 것은 그대로 둔다(ids에 없던 것만 바꾼 것이므로 겹치지 않는다).
                q['prerequisites'] = [renamed.get(p, p) for p in q['prerequisites']]
    return renamed


def normalize(question: dict) -> list[str]:
    """뜻이 같은 채로 모양만 맞춘다(빈 칸 null → 빈 값, 앞뒤 공백). 바꾼 칸의 이름."""
    changed = []
    for key, empty in (('forecast', ''), ('explanation', ''), ('answers', []), ('options', []), ('prerequisites', []), ('exam', []), ('emphasis', [])):
        if question.get(key) is None:
            question[key] = empty
            changed.append(key)
    for key in ('question', 'explanation', 'forecast'):
        if isinstance(question.get(key), str) and question[key] != question[key].strip():
            question[key] = question[key].strip()
            changed.append(key)
    return changed


def _shape(q) -> str:
    """한 문항의 칸 모양 오류(첫 번째 것). 없으면 ''."""
    if type(q) is not dict or set(q) - {'case'} != set(QUESTION_KEYS):   # case는 없어도 된다(없으면 증례 문제가 아니다)
        return '칸이 빠졌거나 모르는 칸이 있다'
    if type(q.get('case', False)) is not bool: return 'case는 true 또는 false다'
    text = lambda v: type(v) is str   # noqa: E731
    texts = lambda v: type(v) is list and all(text(x) for x in v)   # noqa: E731
    if not (text(q['id']) and _ID.match(q['id'])): return 'id는 Q001 꼴이다'
    if q['format'] not in FORMATS: return 'format을 모른다'
    if not (text(q['question']) and q['question'].strip()): return 'question이 비었다'
    if not (texts(q['answers']) and texts(q['prerequisites']) and texts(q['exam']) and text(q['explanation']) and text(q['forecast'])):
        return 'answers·prerequisites·exam은 글의 목록, explanation·forecast는 글이다'
    if not (type(q['options']) is list and all(type(o) is dict and set(o) == {'id', 'text'} and text(o['id']) and text(o['text']) for o in q['options'])):
        return 'options는 {id, text}의 목록이다'
    page = q['learning_page']
    if not (page is None or (type(page) is int and page >= 1)): return 'learning_page는 1 이상의 쪽이거나 null이다'
    if not (type(q['emphasis']) is list and all(type(e) is dict and set(e) == {'kind', 'page'} and e['kind'] in EMPHASIS
                                                 and type(e['page']) is int and e['page'] >= 1 for e in q['emphasis'])):
        return 'emphasis는 {kind, page}의 목록이다'
    image = q['image']
    if image is not None:
        number = lambda v: type(v) in (int, float)   # noqa: E731
        if not (type(image) is dict and set(image) == {'source_id', 'page', 'crop'} and text(image['source_id']) and type(image['page']) is int
                and image['page'] >= 1 and type(image['crop']) is list and len(image['crop']) == 4 and all(number(v) for v in image['crop'])):
            return 'image는 {source_id, page, crop[4]}이거나 null이다'
    return ''


def question_errors(questions: list, item_ids, page_counts: dict) -> dict[str, list[str]]:
    """형식 검사: {문항 id: [오류 문장]}. 코드가 먼저 보고, 걸린 문항만 모델이 고친다. 문항을 빼지 않는다."""
    out: dict[str, list[str]] = {}
    add = lambda i, m: out.setdefault(i, []).append(m)   # noqa: E731
    ids = [q.get('id') if type(q) is dict else None for q in questions]
    pages = page_counts.get('S1', 0)
    for q in questions:
        i = q.get('id') if type(q) is dict else None
        shape = _shape(q)
        if shape:
            add(i, '형식: ' + shape)
            continue
        if ids.count(i) > 1: add(i, 'id가 겹친다')
        text = q['question'] + ' '.join(q['answers']) + ' '.join(o['text'] for o in q['options'])
        if '�' in text or re.search(r'\?{2,}', text): add(i, '글자가 깨졌다')
        found = blanks(q)
        if q['format'] == 'cloze':
            if not found or any(not b for b in found): add(i, 'cloze: question에 {정답}이 있어야 한다')
            if q['answers']: add(i, 'cloze: answers는 비운다')
        elif not q['answers'] or any(not a.strip() for a in q['answers']): add(i, 'answers가 비었다')
        if q['format'] == 'basic' and len(q['answers']) != 1: add(i, 'basic: answers는 하나다')
        if q['format'] in ('list', 'sequence') and len(q['answers']) < 2: add(i, q['format'] + ': answers가 둘 이상이어야 한다')
        if q['format'] == 'ox':
            if q['answers'] not in (['O'], ['X']): add(i, 'ox: answers는 ["O"] 또는 ["X"]다')
            if not q['explanation']: add(i, 'ox: explanation 첫 문장에 이유를 쓴다')
        if q['format'] == 'mcq':
            option_ids = [o['id'] for o in q['options']]
            if len(option_ids) < 2 or len(option_ids) != len(set(option_ids)): add(i, 'mcq: 선지가 둘 이상이고 id가 서로 달라야 한다')
            if not q['answers'] or any(a not in option_ids for a in q['answers']): add(i, 'mcq: answers는 선지 id다')
        elif q['options']: add(i, q['format'] + ': options는 mcq에만 쓴다')
        for p in q['prerequisites']:
            if p not in ids or p == i: add(i, f'prerequisites: {p}는 다른 문항의 id여야 한다')
        for e in q['exam']:
            if e not in item_ids: add(i, f'exam: {e}는 족보 색인에 없다')
        if q['learning_page'] is not None and q['learning_page'] > pages: add(i, f"learning_page {q['learning_page']}가 S1 쪽수 {pages}를 넘는다")
        if q['learning_page'] is None and not q['exam']: add(i, 'learning_page도 exam도 없다: 이 내용이 있는 쪽을 적는다')
        for e in q['emphasis']:
            if e['page'] > pages: add(i, f"emphasis 쪽 {e['page']}가 S1 쪽수 {pages}를 넘는다")
        image = q['image']
        if image:
            left, top, right, bottom = image['crop']
            if image['page'] > page_counts.get(image['source_id'], 0): add(i, 'image: 없는 자료나 쪽이다')
            if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1): add(i, 'image: crop은 0~1 비율이고 left<right, top<bottom이다')
    return out


# ── 족집게형 교수 ────────────────────────────────────────────────────────────

def marked_record(info: dict):
    """관리자가 「짚은 쪽에서만 낸다」고 적은 강의의 기록(input.json의 marked_pages). 아니면 None."""
    record = (info or {}).get('marked_pages')
    return record if record and record.get('exclusive') else None


def marked_pages(record) -> list[int]:
    return sorted({p for row in (record or {}).get('pages', []) if row.get('source_id') == 'S1' for p in row.get('pages', [])})


# ── 등급 ────────────────────────────────────────────────────────────────────

def basis(question: dict, items: dict) -> list[dict]:
    """문항이 적은 사실 근거 → 기존 importance_basis 줄. 족보는 색인에서 연도·올해 교수 여부를 읽는다."""
    page = [{'source_id': 'S1', 'pages': [question['learning_page'] or 1]}]
    rows = []
    quote = (question.get('forecast') or '').strip()
    if quote:
        rows.append({'kind': 'exam_forecast', 'refs': page, 'quote': quote, 'reason': 'forecast', 'year': None})
    for item_id in question['exam']:
        item = items.get(item_id)
        if item is None:
            continue
        ref = [{'source_id': item['source_id'], 'pages': item['pages']}]
        if item['own']:
            rows.append({'kind': 'current_exam', 'refs': ref, 'quote': '', 'reason': item_id, 'year': int(str(item['year'])[:4])})
        else:
            rows.append({'kind': 'other_exam', 'refs': ref, 'quote': '', 'reason': item_id, 'year': None})
    for e in question.get('emphasis', []):
        rows.append({'kind': e['kind'], 'refs': [{'source_id': 'S1', 'pages': [e['page']]}], 'quote': '', 'reason': e['kind'], 'year': None})
    return rows


def _full_id(value) -> str:
    """cover.json의 `Q65`를 문항의 `Q065`로 읽는다(pad_ids가 문항 쪽을 그렇게 맞춘다)."""
    return 'Q' + value[1:].zfill(3) if type(value) is str and re.fullmatch(r'Q[0-9]{1,2}', value) else value


def _askers(row) -> list:
    asked = row.get('asked_by') if type(row) is dict else None
    return [_full_id(i) for i in asked] if type(asked) is list else []


def cover_rows(questions: list[dict], items: dict, cover, marks=None, lines=None, important_stamp: bool = False) -> dict[str, list[dict]]:
    """채우기가 cover.json에 적은 이음 → {문항 id: 더할 근거 줄} (cover-basis/1).

    모델이 쓴 파일이라 모양이 다른 줄·모르는 문항·모르는 족보 문항은 건너뛴다. 문항이 이미 적은 근거는 다시 더하지 않는다.
    `important_stamp`(no-own-emphasis/1): 글자가 「중요」인 도장을 묻는 문항에 important_stamp 줄을 더한다."""
    by = {q['id']: q for q in questions}
    out: dict[str, list[dict]] = {}
    cover = cover if type(cover) is dict else {}

    def rows_of(key):
        return [r for r in cover.get(key) or [] if type(r) is dict] if type(cover.get(key) or []) is list else []

    def add(qid, row):
        if qid in by and not any(r['kind'] == row['kind'] and r['reason'] == row['reason'] for r in out.get(qid, [])):
            out.setdefault(qid, []).append(row)

    for entry in rows_of('exam') + rows_of('others'):
        named = entry.get('item_ids') if type(entry.get('item_ids')) is list else [entry.get('item_id')]   # others는 같은 문항을 낸 해들을 한 줄에
        for item in [items[i] for i in named if type(i) is str and i in items]:
            ref = [{'source_id': item['source_id'], 'pages': item['pages']}]
            for qid in _askers(entry):                                       # 정답이 말한 연결을 묻는 문항
                if qid in by and item['item_id'] not in by[qid]['exam']:
                    add(qid, {'kind': 'current_exam', 'refs': ref, 'quote': '', 'reason': item['item_id'], 'year': int(str(item['year'])[:4])}
                        if item['own'] else {'kind': 'other_exam', 'refs': ref, 'quote': '', 'reason': item['item_id'], 'year': None})
            for twist in entry.get('twists') if type(entry.get('twists')) is list else []:
                for qid in _askers(twist):
                    if qid in by and item['item_id'] not in by[qid]['exam']:     # 정답으로 낸 것으로 이미 적은 문항은 한 번만 센다
                        add(qid, {'kind': 'exam_twist' if item['own'] else 'other_exam_twist', 'refs': ref,
                                  'quote': str(twist.get('option') or '').strip()[:300], 'reason': item['item_id'], 'year': None})
    known = {m.get('id'): m for m in marks or [] if type(m) is dict}
    for mark in rows_of('marks'):
        at = known.get(mark.get('id')) or {}
        page = at.get('page')
        if type(page) is not int or page < 1 or not str(mark.get('what') or '').strip():
            continue                                                         # 내용에 붙지 않은 도장(뜻풀이·꾸밈)
        ref = [{'source_id': 'S1', 'pages': [page]}]
        for qid in _askers(mark):
            if qid in by and not any(e['kind'] == 'writer_stamp' for e in by[qid].get('emphasis', [])):
                add(qid, {'kind': 'writer_stamp', 'refs': ref, 'quote': '', 'reason': 'writer_stamp', 'year': None})
            if EXAM_STAMP_WORD in str(at.get('label') or ''):
                add(qid, {'kind': 'exam_stamp', 'refs': ref, 'quote': str(at['label']), 'reason': 'exam_stamp', 'year': None})
            if important_stamp and IMPORTANT_STAMP_WORD in re.sub(r'\s+', '', str(at.get('label') or '')):   # 「중     요」처럼 띄어 찍힌 글자도
                add(qid, {'kind': 'important_stamp', 'refs': ref, 'quote': str(at['label']), 'reason': 'important_stamp', 'year': None})
    for remark in rows_of('remarks'):
        page = remark.get('page')
        if type(page) is not int or page < 1:
            continue
        for qid in _askers(remark):
            if qid in by and not (by[qid].get('forecast') or '').strip() \
                    and not any(e['kind'] == 'professor_remark' for e in by[qid].get('emphasis', [])):
                add(qid, {'kind': 'professor_remark', 'refs': [{'source_id': 'S1', 'pages': [page]}],
                          'quote': str(remark.get('quote') or '').strip()[:300], 'reason': 'professor_remark', 'year': None})
    drawn = {m.get('id'): m for m in lines or [] if type(m) is dict}
    for line in rows_of('lines'):                                            # writer-lines/1: 필기자의 밑줄·형광펜이 붙은 내용을 묻는 문항
        page = (drawn.get(line.get('id')) or {}).get('page')
        if type(page) is not int or page < 1:
            continue                                                         # 코드가 찾지 않은 쪽
        for qid in _askers(line):
            if qid in by and not any(e['kind'] == 'writer_mark' for e in by[qid].get('emphasis', [])):
                add(qid, {'kind': 'writer_mark', 'refs': [{'source_id': 'S1', 'pages': [page]}], 'quote': '', 'reason': 'writer_mark', 'year': None})
    return out


def _score(rows: list[dict], weights: dict, years_cap=None) -> dict:
    """bank.importance.score와 같은 규칙을 v6 가중치로(공용 가중치를 건드리지 않는다)."""
    imp.validate_basis([r for r in rows if r['kind'] not in TWIST_WEIGHTS])   # 꺾은 선지는 v6만의 근거라 공용 종류에 없다
    kinds = {r['kind'] for r in rows}
    if 'exam_exclusion' in kinds:
        return {'tier': 'Optional', 'importance': imp.BANK_IMPORTANCE['Optional'], 'score': 0.0, 'rule': 'exclusion'}
    if 'exam_forecast' in kinds:
        return {'tier': 'Essential', 'importance': imp.BANK_IMPORTANCE['Essential'], 'score': None, 'rule': 'forecast'}
    total = sum(weights[k] for k in kinds if k in weights and k != 'current_exam')
    years = len({r['year'] for r in rows if r['kind'] == 'current_exam'})
    total += weights['current_exam'] * (years if years_cap is None else min(years, years_cap))
    tier = ('Essential' if total >= imp.MUST_KNOW_SCORE else 'Core' if total >= imp.CORE_SCORE
            else 'Important' if total >= imp.IMPORTANT_SCORE else 'Optional')
    rule = 'sum'
    if imp.FLOOR in kinds and tier == 'Optional':
        tier, rule = 'Important', 'floor'
    return {'tier': tier, 'importance': imp.BANK_IMPORTANCE[tier], 'score': total, 'rule': rule}


def tiers(questions: list[dict], items: dict, marked=None, carry: bool = True, cover=None, marks=None, lines=None,
          no_own: bool = False, links=None) -> dict[str, dict]:
    """{문항 id: {tier, importance, score, rule, basis}}. `carry=False`는 물려받기 전 값(비교용).

    `cover`(cover-basis/1): 채우기가 적은 이음. 주면 꺾은 선지·도장·교수의 말을 근거로 더한다. None이면 앞선 계산 그대로다.
    `no_own`(no-own-emphasis/1): 올해 교수 족보 문항이 없는 편이면 강조 점수를 올린다. cover와 함께일 때만 본다.
    `links`(marked-links/1): {문항 id: [짚은 쪽]}. 그 문항은 짚은 쪽 문항으로 친다."""
    links = links or {}
    own = any(i['own'] for i in items.values()) or bool(marked)
    plain = no_own and cover is not None and not own      # 족집게형(marked)은 own으로 세어 빠진다
    # few-own/1: 올해 교수가 낸 해가 한 해뿐인 편. cover-basis/1로 조립할 때만 본다(앞선 결과의 대조가 달라지지 않게).
    few = cover is not None and len({str(i['year'])[:4] for i in items.values() if i['own']}) == FEW_OWN_YEARS
    times = FEW_OWN_FACTOR if few else 1.0
    # 올해 교수 문항이 하나도 없으면 다른 교수 문항을 올해 것처럼 센다. 족집게형 강의는 그러지 않는다.
    # no-own/2(cover-basis/1로 조립할 때): 가장 최근 해만 올해 것처럼, 그 앞의 해들은 정답 1점·꺾은 선지 0.5점.
    older = None
    if not own and cover is not None and items:
        latest = max(str(i['year'])[:4] for i in items.values())
        items, older = {k: {**v, 'own': str(v['year'])[:4] == latest} for k, v in items.items()}, NO_OWN_OLDER_EXAM
    elif not own:
        items = {k: {**v, 'own': True} for k, v in items.items()}
    share = sum(any(e['kind'] == 'slide_emphasis' for e in q.get('emphasis', [])) for q in questions) / max(1, len(questions))
    weights = {**imp.WEIGHTS, **TWIST_WEIGHTS, 'learning_objective': OBJECTIVE_WEIGHT,
               'current_exam': imp.WEIGHTS['current_exam'] * times, 'exam_twist': TWIST_WEIGHTS['exam_twist'] * times,
               'exam_stamp': TWIST_WEIGHTS['exam_stamp'] if few and not marked else 0.0,
               'other_exam': older or imp.WEIGHTS['other_exam'],
               'important_stamp': TWIST_WEIGHTS['important_stamp'] if plain else 0.0,
               'professor_remark': NO_OWN_WEIGHTS['professor_remark'] if plain else imp.WEIGHTS['professor_remark'],
               'slide_emphasis': 0.0 if share > COMMON_SLIDE_EMPHASIS
               else NO_OWN_WEIGHTS['slide_emphasis'] if plain else imp.WEIGHTS['slide_emphasis']}
    extra = cover_rows(questions, items, cover, marks, lines, important_stamp=plain) if cover is not None else {}
    rows = {}
    for q in questions:
        found = basis(q, items) + extra.get(q['id'], [])
        rows[q['id']] = {**_score(found, weights, EXAM_YEARS_CAP if cover is not None else None), 'basis': found}
    on = set(marked_pages(marked))
    for q in questions:
        row = rows[q['id']]
        if row['rule'] == 'exclusion':
            continue
        if not marked:
            continue
        if q['learning_page'] in on or on & set(links.get(q['id'], ())):
            if imp.ORDER[row['tier']] < imp.ORDER[MARKED_FLOOR]:
                row.update(tier=MARKED_FLOOR, importance=imp.BANK_IMPORTANCE[MARKED_FLOOR], rule='marked_page')
        elif row['rule'] != 'forecast' and not any(b['kind'] == 'current_exam' for b in row['basis']):
            row.update(tier='Optional', importance=imp.BANK_IMPORTANCE['Optional'], rule='off_marked')
    if not carry:
        return rows
    above: dict[str, list[str]] = {}
    for q in questions:
        for p in q['prerequisites']:
            if p in rows and p != q['id']:
                above.setdefault(p, []).append(q['id'])
    name = {v: k for k, v in imp.ORDER.items()}
    changed = True
    while changed:   # 등급은 오르기만 하고 네 단계뿐이라 돌고 도는 선행이 있어도 끝난다
        changed = False
        for trunk, leaves in above.items():
            if rows[trunk]['rule'] == 'exclusion':
                continue
            level = max(imp.ORDER[rows[leaf]['tier']] for leaf in leaves) - 1
            if level > imp.ORDER[rows[trunk]['tier']]:
                rows[trunk].update(tier=name[level], importance=imp.BANK_IMPORTANCE[name[level]], rule='carries')
                changed = True
        # 증례 문제는 자기가 딛고 선 기준 문항의 등급을 그대로 받는다(사용자 2026-12-01 「그렇게 등급을 손봐줘」).
        # 증례는 새로 쓴 발문이라 강조·족보 근거가 붙지 않는다: 소아의 신체 발달에서 증례 8문항 중 6개가 Optional이었다.
        # 교수가 안 낸다고 한 것과 족집게형 강의의 짚지 않은 쪽은 오르지 않는다.
        for q in questions:
            row = rows[q['id']]
            if q.get('case') is not True or row['rule'] in ('exclusion', 'off_marked'):
                continue
            level = max((imp.ORDER[rows[p]['tier']] for p in q['prerequisites'] if p in rows and p != q['id']), default=0)
            if level > imp.ORDER[row['tier']]:
                row.update(tier=name[level], importance=imp.BANK_IMPORTANCE[name[level]], rule='case')
                changed = True
    return rows


# ── 학습 순서 ────────────────────────────────────────────────────────────────

def order(questions: list[dict]) -> tuple[list[str], list[tuple[str, str]]]:
    """(순서대로의 문항 id, 건너뛴 선행 [(문항, 선행)]). 쪽이 낮은 문항부터, 선행 문항 먼저.

    선행이 뒤쪽 쪽에 있으면 앞으로 당겨 온다. 돌고 도는 선행은 멈추지 않고 그 한 줄만 건너뛴다
    (사용자 2026-12-01 「슬라이드 번호가 가장 낮은 것에서 시작」)."""
    by = {q['id']: q for q in questions}
    number = {q['id']: n for n, q in enumerate(questions)}
    key = lambda i: (by[i]['learning_page'] if by[i]['learning_page'] is not None else 10 ** 9, number[i])   # noqa: E731
    placed, opened, out, skipped = set(), set(), [], []

    def place(i):
        if i in placed:
            return
        opened.add(i)
        for p in sorted({p for p in by[i]['prerequisites'] if p in by and p != i}, key=key):
            if p in opened:
                skipped.append((i, p))
            else:
                place(p)
        opened.discard(i)
        placed.add(i)
        out.append(i)

    for i in sorted(by, key=key):
        place(i)
    return out, skipped


# ── 공개 문서 조립 ───────────────────────────────────────────────────────────

def _number(question_id: str) -> str:
    return question_id[1:]


def bank_question(q: dict, row: dict, items: dict, known: set, skipped: set, stimuli: list, linked=()) -> dict:
    """v6 문항 → 공개 문서의 문항. sequence는 list로 싣고 순서는 순서 맞추기 자산이 가진다."""
    form, answers, options, correct = q['format'], q['answers'], [], []
    if form == 'cloze':
        units = blanks(q)
        answer = _BLANK.sub(lambda m: m[1].strip(), q['question'])
    elif form == 'mcq':
        options, correct = [dict(o) for o in q['options']], list(answers)
        text = {o['id']: o['text'] for o in options}
        units = [text[i] for i in answers]
        answer = ' / '.join(units)
        form = 'mcq' if len(answers) == 1 else 'multi_select'
    elif form == 'sequence':
        units, answer, form = list(answers), ' → '.join(answers), 'list'
    elif form == 'list':
        units, answer = list(answers), ' / '.join(answers)
    else:
        units, answer = [answers[0]], answers[0]
    page = q['learning_page']
    refs = [{'source_id': 'S1', 'locator': f'p.{page}'}] if page else []
    for p in linked:                                 # marked-links/1: 같은 연결이 있는 짚은 쪽
        if {'source_id': 'S1', 'locator': f'p.{p}'} not in refs:
            refs.append({'source_id': 'S1', 'locator': f'p.{p}'})
    for item_id in q['exam']:
        item = items.get(item_id)
        for p in (item or {}).get('pages', []):
            ref = {'source_id': item['source_id'], 'locator': f'p.{p}'}
            if ref not in refs:
                refs.append(ref)
    n = _number(q['id'])
    out = {'question_id': q['id'], 'concept_id': 'C' + n, 'tier': row['tier'], 'importance': row['importance'], 'advanced': False,
           'item_difficulty': 2, 'format': form, 'retrieval_direction': 'direct', 'mcq_mode': 'recall_first' if options else 'none',
           'question': q['question'], 'answer': answer, 'answer_units': units,
           'prerequisites': [p for p in dict.fromkeys(q['prerequisites']) if p in known and p != q['id'] and (q['id'], p) not in skipped],
           'explanation': q['explanation'], 'source_refs': refs, 'exam_rationale': '', 'conflict_id': '', 'options': options,
           'correct_option_ids': correct, 'matching_left': [], 'matching_right': [], 'answer_pairs': [], 'sequence_items': [],
           'correct_order': [], 'option_explanations': [], 'option_pools': [], 'point_ids': ['P' + n]}
    if page:
        out['learning_page'] = page
    if stimuli:
        out['stimuli'] = stimuli
    return out


def assemble(*, subject: str, run_id: str, title: str, revision: str, sources: list[dict], scope: str, questions: list[dict],
             items: dict, stimuli: dict | None = None, marked=None, exam_date=None, cover=None, marks=None, lines=None,
             no_own: bool = False, links=None) -> dict:
    """v6 문항 묶음 → `{document, table, order, skipped}`. 같은 입력이면 늘 같은 문서다(서버가 다시 조립해 대조한다).

    `sources`: `[{source_id, label, sha256, kind: 'notes'|'exam', page_count}]`.
    `stimuli`: `{문항 id: [그림]}` — 러너가 쪽 그림에서 잘라 만든 것.
    `cover`·`marks`(cover-basis/1): 채우기의 cover.json과 도장 자리. `cover`가 None이면 등급에 쓰지 않는다(앞선 판과 같은 문서).
    `lines`(writer-lines/1): 필기자의 밑줄·형광펜이 있는 쪽(코드가 PDF에서 읽은 것).
    `no_own`(no-own-emphasis/1): 올해 교수 족보 문항이 없는 편의 강조 점수. 결과에는 `emphasisBasis`로 남긴다.
    `links`(marked-links/1): 러너가 marked_links로 찾은 {문항 id: [짚은 쪽]}. 결과에는 `markedLinks`로 남긴다."""
    from studyez_contracts.learning_links.validate import question_hash
    from studyez_contracts.roots.validate import document_hash
    stimuli = stimuli or {}
    page_counts = {s['source_id']: s['page_count'] for s in sources}
    found = question_errors(questions, set(items), page_counts)
    require(not found, 'v6: 형식 오류가 남은 문항이 있다: ' + ', '.join(sorted(str(k) for k in found)))
    links = {k: v for k, v in (links or {}).items() if set(v) & set(marked_pages(marked))}
    rows = tiers(questions, items, marked, cover=cover, marks=marks, lines=lines, no_own=no_own, links=links)
    ids, skipped = order(questions)
    by, skip = {q['id']: q for q in questions}, set(skipped)
    bank_questions = [bank_question(q, rows[q['id']], items, set(by), skip, stimuli.get(q['id']) or [],
                                    sorted(set(links.get(q['id'], ())) & set(marked_pages(marked)))) for q in questions]
    concepts = [{'concept_id': q['concept_id'], 'title': q['question'][:80], 'graph_title': '', 'core_facts': [q['answer'][:200]],
                 'source_refs': q['source_refs'], 'importance': q['importance'], 'importance_rationale': POLICY,
                 'concept_difficulty': 2, 'tier': q['tier'], 'exam_signal_strength': 'medium', 'related_concepts': []} for q in bank_questions]
    bank = {'build_meta': {'schema_version': '3.3', 'lecture_title': title}, 'source_summary': [], 'source_conflicts': [],
            'concepts': concepts,
            'retrieval_plan': [{'concept_id': c['concept_id'], 'directions': ['direct'], 'repetition_budget': 1, 'target_mastery': 0.85} for c in concepts],
            'questions': bank_questions, 'audit_summary': {'summary': POLICY, 'rejected_candidate_count': 0, 'changes': []}, 'warnings': []}
    table = {'policy': POLICY, 'source': 'question', 'questions': rows}
    # 목표의 시험 축에는 v6만의 근거도 보인다. 공용 축 표는 그 종류를 모르므로 보일 때만 가까운 공용 종류로 옮긴다.
    shown = {**table, 'questions': {k: {**r, 'basis': [{**b, 'kind': SHOWN_AS[b['kind']], 'reason': f"{b['kind']} {b['reason']}"} if b['kind'] in TWIST_WEIGHTS else b
                                                        for b in r['basis']]} for k, r in rows.items()}}
    relations, targets, mappings, points, coverage = [], [], [], [], []
    for q in bank_questions:
        n, page = _number(q['question_id']), by[q['question_id']]['learning_page']
        first = q['source_refs'][0]
        evidence = [{'source_id': first['source_id'], 'locator': first['locator'], 'pages': [page if page else int(first['locator'][2:])]}]
        reason = f'{POLICY}: 문항 하나가 연결 하나를 묻는다'
        relations.append({'relation_id': 'R' + n, 'from_id': 'C' + n, 'to_id': 'C' + n, 'kind': 'association', 'condition': q['answer'][:300],
                          'evidence': evidence, 'review_status': 'reviewed', 'reason': reason})
        targets.append({'target_id': 'T' + n, 'title': q['question'][:120], 'concept_ids': ['C' + n], 'relation_ids': ['R' + n], 'role': 'leaf',
                        'reason': reason, 'evidence': evidence,
                        'directions': [{'direction_id': 'D' + n, 'cue': q['question'], 'answer_scope': q['answer'][:500], 'requirement': 'required',
                                        'relation_ids': ['R' + n], 'components': [{'component_id': f'K{n}_1', 'text': q['answer'][:500]}],
                                        'requires_visual': bool(q.get('stimuli'))}],
                        'importance': imp.target_axes(shown, [q['question_id']], page_counts)})
        mappings.append({'question_id': q['question_id'], 'question_sha256': question_hash(q, bank), 'target_id': 'T' + n, 'direction_id': 'D' + n,
                         'tested_relation_ids': ['R' + n], 'provided_relation_ids': [], 'explanation_relation_ids': [], 'reason': reason})
        points.append({'point_id': 'P' + n, 'text': q['question'][:200], 'evidence': evidence, 'target_ids': ['T' + n],
                       'scope_status': 'included', 'reason': reason})
        coverage.append({'point_id': 'P' + n, 'status': 'covered', 'confirmed_direction_ids': ['D' + n], 'partial_direction_ids': [],
                         'missing_direction_ids': [], 'unknown_direction_ids': [], 'reason': reason, 'exclusion_basis': None})
    review = {'schema_version': 'learning-links/2', 'hash_policy': 'learning-links-question/1', 'bank_sha256': document_hash(bank),
              'lecture_id': f'{subject}/{run_id}',
              'scope': {'label': title, 'included': [scope], 'excluded': [], 'reviewed': [], 'limitations': [], 'outside_list_review': 'none'},
              'provenance': {'status': 'reviewed', 'method': METHOD, 'reviewer': 'code', 'independent_points': 'derived',
                             'notes': '개념 지도 없이 문항마다 뼈대를 코드가 만들었다'},
              'sources': [{'source_id': s['source_id'], 'label': s['label'], 'sha256': s['sha256'], 'kind': s['kind'], 'professor': None,
                           'year': None, 'page_count': s['page_count']} for s in sources],
              'concepts': [{'concept_id': c['concept_id'], 'label': c['title'], 'parent_ids': []} for c in concepts],
              'relations': relations, 'targets': targets, 'points': points, 'mappings': mappings, 'coverage': coverage}
    document = {'schema_version': 'roots/1', 'generation_policy': DOCUMENT_POLICY, 'concept_map': 'none', 'revision': revision, 'title': title,
                'review': review, 'bank_snapshot': bank, 'bank_source': 'standalone', 'bank_build_id': None,
                'adopted_target_ids': [t['target_id'] for t in targets],
                'tasks': [{'task_id': 'task-' + document_hash([i, 'D' + _number(i)])[:24], 'question_id': i, 'direction_id': 'D' + _number(i)} for i in ids],
                'exam_date': exam_date, 'equivalences': [], 'prerequisites': []}
    return {'document': document, 'table': table, 'order': ids, 'skipped': [list(pair) for pair in skipped]}


def bank_errors(document: dict) -> list[str]:
    """은행 검사(품질 규칙 제외)에서 「선행은 같은 쪽이거나 앞쪽」 한 줄만 뺀 것.

    v6는 선행 문항이 뒤쪽 쪽에 있을 수 있다. 학습 순서가 그 문항을 앞으로 당겨 온다(spec R5)."""
    from studyez_contracts.bank.validate import validate_bank
    sources = [s['source_id'] for s in document['review']['sources']]
    report = validate_bank(document['bank_snapshot'], sources, check_quality=False)
    return [e for e in report['errors'] if '학습 위치가 선행 문항' not in e]


# ── 자산과 검토 의견 ─────────────────────────────────────────────────────────

def mcq_asset(document: dict, choices: dict) -> dict:
    """v6 선지(`{문항 id: {choices, correct_ids, wrong}}`) → 선지 자산(`root-mcq/2`). 모델을 다시 부르지 않는다.

    지금 자산 검사에 맞는 문항만 싣고 나머지는 이유와 함께 `skipped`에 둔다(그 문항은 주관식으로 남는다)."""
    from studyez_contracts.bank.slide_focus import authored_hash
    from studyez_contracts.roots import mcq
    questions = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    rows, skipped = {}, {}
    for qid, row in (choices or {}).items():
        q = questions.get(qid)
        if q is None:
            continue
        if not mcq.eligible(q):
            skipped[qid] = '선지를 붙일 수 없는 형식'
            continue
        found, mine = mcq.groups(q), row.get('groups')
        if bool(found) != bool(mine) or found and [mcq.normalized(g['correct']) for g in found] != [mcq.normalized(g['correct']) for g in mine]:
            skipped[qid] = '묶음이 공개 문서와 다르다'       # 선지를 쓸 때 본 묶음과 문서의 묶음이 같아야 번호가 맞는다
            continue
        wrong = [{'id': mcq.choice_id(qid, c['text'], c.get('group')), 'text': c['text'], **({'group': c['group']} if found else {}),
                  'source': row['wrong'][c['id']].get('from') or 'made',
                  'why_wrong': row['wrong'][c['id']]['why_wrong']} for c in row['choices'] if c['id'] in row['wrong']]
        entry = {'question_hash': authored_hash(q), 'wrong': wrong}
        errors = mcq.entry_errors_v2(q, entry)
        if errors:
            skipped[qid] = '; '.join(errors)[:300]
        else:
            rows[qid] = entry
    return {'schema': 'root-mcq/2', 'revision': document['revision'], 'questions': rows, 'skipped': skipped}


def order_asset(document: dict, questions: list[dict], choices: dict | None = None, mcq_asset: dict | None = None) -> dict:
    """v6의 sequence 문항 → 순서 맞추기 자산(`root-order/1`). 답을 바른 순서대로 적었으므로 순열은 0..n-1이다.

    순서대로 고르기(2026-12-10 ordered-pick): 선지 단계가 list 문항에 자리 이름(`slots`)을 썼고 그 문항의 선지가 자산에 실렸으면
    자리 이름을 실은 칸을 둔다. 선지가 실리지 않은 문항은 섞을 오답이 없으므로 두지 않는다(모두 고르기로 남는다)."""
    from studyez_contracts.roots import order as contract
    bank = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    attached = (mcq_asset or {}).get('questions') or {}
    rows, rest = {}, {}
    for q in questions:
        slots = (choices or {}).get(q['id'], {}).get('slots') if q['format'] == 'list' else None
        if slots:
            target = bank[q['id']]
            if q['id'] not in attached:
                rest[q['id']] = '자리 이름은 있으나 선지가 실리지 않았다'
            elif contract.slot_errors(target, slots):
                rest[q['id']] = '; '.join(contract.slot_errors(target, slots))
            else:
                rows[q['id']] = contract.entry(target, list(range(len(target['answer_units']))),
                                               f'{POLICY}: 선지 단계가 대상마다 답하는 문항으로 표시했다', slots)
            continue
        if q['format'] != 'sequence':
            continue
        target = bank[q['id']]
        if contract.eligible(target):
            rows[q['id']] = contract.entry(target, list(range(len(target['answer_units']))), f'{POLICY}: 출제가 순서 문항으로 썼다')
        else:
            rest[q['id']] = '단계가 3개 미만이거나 묶음 문항'
    return {'schema': contract.SCHEMA, 'revision': document['revision'], 'questions': rows, 'not_ordered': rest}


def medical(reviews: list[dict], known: set) -> dict:
    """v6 검토 의견 → 결과 기록의 의학 검토 칸(학생 화면 「검토 의견」이 읽는 모양). 종류는 note 앞에 붙인다."""
    rows = []
    for r in reviews or []:
        if r.get('id') in known and r.get('kind') in REVIEW_KINDS and str(r.get('note') or '').strip():
            where = f" ({r['where'].strip()})" if str(r.get('where') or '').strip() else ''
            rows.append({'question_id': r['id'], 'verdict': 'doubt', 'kind': r['kind'],
                         'note': f"[{REVIEW_KINDS[r['kind']]}] {r['note'].strip()}{where}", 'suggested_answer': ''})
    return {'policy': 'v6-medical/1', 'reviews': rows}


# ── 결과 검사 ────────────────────────────────────────────────────────────────

def validate_result(result, packet) -> dict:
    """러너가 보낸 결과를 서버가 다시 본다: 받은 문항으로 문서를 다시 조립해 보낸 문서와 같은지 대조한다. 문서를 돌려준다."""
    from studyez_contracts.roots.validate import validate_document
    require(type(result) is dict and set(result) == RESULT_KEYS, 'result: missing or unknown artifacts')
    document, manifest = result['document'], result['manifest']
    require(type(document) is dict and type(manifest) is dict, 'result: malformed document/manifest')
    require(manifest.get('pipelineVersion') == POLICY, 'result: not a root-generation/6 result')
    v6 = manifest.get('v6')
    require(type(v6) is dict and type(v6.get('questions')) is list and type(v6.get('examItems')) is dict, 'result: v6 questions required')
    require(document.get('revision') == packet.get('revision'), 'result: different revision')
    sources = {s['source_id']: s for s in document.get('review', {}).get('sources', [])}
    for s in packet.get('sources', []):
        sid = s.get('id') or s.get('source_id')
        if sid in sources:
            require(sources[sid]['sha256'] == s['sha256'], 'result: different source file')
    validate_document(document)
    require(document.get('concept_map') == 'none', 'result: v6 has no concept map')
    stimuli = {q['question_id']: q['stimuli'] for q in document['bank_snapshot']['questions'] if q.get('stimuli')}
    # cover-basis/1로 조립한 결과만 채우기의 이음을 넣어 다시 조립한다. 표시가 없는 결과는 앞선 계산 그대로 대조한다.
    require(v6.get('coverBasis') in (None, COVER_BASIS), 'result: unknown cover basis')
    links = v6.get('markedLinks')
    require(links is None or (type(links) is dict and all(type(k) is str and type(v) is list and v and all(type(p) is int and p >= 1 for p in v)
                                                         for k, v in links.items())), 'result: markedLinks is {question id: [page]}')
    require(not links or bool(v6.get('marked')), 'result: markedLinks needs marked pages')
    cover = {'cover': v6.get('cover') or {}, 'marks': v6.get('writerMarks') or [], 'lines': v6.get('writerLines') or []} if v6.get('coverBasis') else {}
    # no-own-emphasis/1은 표시가 있는 결과만 그렇게 센다. 표시 없는 결과(앞선 러너)는 앞선 계산 그대로 대조한다.
    require(v6.get('emphasisBasis') in (None, NO_OWN_EMPHASIS), 'result: unknown emphasis basis')
    require(not v6.get('emphasisBasis') or v6.get('coverBasis'), 'result: emphasis basis needs the cover basis')
    if v6.get('emphasisBasis'):
        cover['no_own'] = True
    again = assemble(subject=packet['subject'], run_id=packet['runId'], title=document['title'], revision=document['revision'],
                     sources=[{k: s[k] for k in ('source_id', 'label', 'sha256', 'kind', 'page_count')} for s in document['review']['sources']],
                     scope=document['review']['scope']['included'][0], questions=v6['questions'], items=v6['examItems'], stimuli=stimuli,
                     marked=v6.get('marked'), exam_date=document.get('exam_date'), links=v6.get('markedLinks'), **cover)
    require(again['document'] == document, 'result: document is not the assembly of the submitted questions')
    errors = bank_errors(document)
    require(not errors, 'result: bank errors: ' + '; '.join(errors[:3]))
    known = {q['id'] for q in v6['questions']}
    require(all(r.get('question_id') in known for r in (result['medical'] or {}).get('reviews', [])), 'result: review of an unknown question')
    return document
