"""root-generation/4 contracts: exam points are a coverage checklist (docs/changes/2026-11-10-importance-at-authoring).

The /3 stages, their inputs and their proof chain are reused. What changes (spec R1-R8):
- Exam points carry no importance. Authoring writes a basis per question; it travels beside the bank
  (manifest `questionImportance`) because bank 3.3 questions take no extra field (R1, R2).
- A goal is covered when every component is asked as an answer by some question: the union, not one
  question that answers it all (R5).
- Every question whose source verdict is ok is a task, except true duplicates merged by the coverage
  judgment (R6). The medical review never removes a task (medical-final/1).
- Importance, target, scope and visual judgments never decide a task; they steer what is added and are
  recorded (R3, R7). Unreviewed relations still cannot be tested (learning_links contract).
Pure functions only: no model, DB or server.
"""
import copy
import json
import re

from studyez_contracts.learning_links.schema import obj, arr, TEXT
from studyez_contracts.learning_links.validate import require, validate_shape, index_by
from studyez_contracts.bank import importance as imp
from .validate import document_hash, validate_document
from . import generation_v2 as v2
from . import generation_v3 as v3
from . import recall_units as recall
from . import presuppose as pre
from . import discriminate as dis

POLICY = 'root-generation/4'
_STRING = {'type': 'string'}

# ---------------------------------------------------------------- stage outputs
POINT = copy.deepcopy(v3.POINT)                       # R1: a point is {point, source_refs}
POINT['properties'].pop('importance_basis')
POINT['required'].remove('importance_basis')
BASIS = copy.deepcopy(v3.POINT['properties']['importance_basis'])

DUPLICATE = obj(question_ids=arr(TEXT, 2), reason=TEXT)
_COVERAGE_ROW = copy.deepcopy(v3.COVERAGE_OUTPUT['properties']['rows']['items'])
_COVERAGE_ROW['properties']['duplicates'] = arr(DUPLICATE)
_COVERAGE_ROW['required'].append('duplicates')
COVERAGE_OUTPUT = copy.deepcopy(v3.COVERAGE_OUTPUT)
COVERAGE_OUTPUT['properties']['rows']['items'] = _COVERAGE_ROW

_REVIEW = copy.deepcopy(v3.ITEM_REVIEW_OUTPUT['properties']['reviews']['items'])
_REVIEW['properties']['importance_note'] = _STRING    # R3: recorded, never a verdict
_REVIEW['required'].append('importance_note')
ITEM_REVIEW_OUTPUT = copy.deepcopy(v3.ITEM_REVIEW_OUTPUT)
ITEM_REVIEW_OUTPUT['properties']['reviews']['items'] = _REVIEW

# review-evidence/1 (docs/changes/2026-11-11-evidence-from-citations): a new run's item review also names the
# notes pages that prove each answer, so the evidence after publishing needs no second model pass and a citation
# that points at the wrong page is aligned in code. Only when the review input carries `evidence_source`.
REVIEW_EVIDENCE = 'review-evidence/1'
EVIDENCE = obj(mode={'type': 'string', 'enum': ['single', 'linked', 'unresolved']}, reason=TEXT,
               slides=arr(obj(page={'type': 'integer', 'minimum': 1}, evidence=TEXT)))
_REVIEW_EVIDENCE = copy.deepcopy(_REVIEW)
_REVIEW_EVIDENCE['properties']['evidence'] = EVIDENCE
_REVIEW_EVIDENCE['required'].append('evidence')
ITEM_REVIEW_EVIDENCE_OUTPUT = copy.deepcopy(ITEM_REVIEW_OUTPUT)
ITEM_REVIEW_EVIDENCE_OUTPUT['properties']['reviews']['items'] = _REVIEW_EVIDENCE

# R2: authoring outputs name each question's basis beside the questions (bank 3.3 questions take no extra field).
QUESTION_IMPORTANCE = obj(question_id=TEXT, importance_basis=BASIS)


def _with_basis(schema, minimum=1):
    value = copy.deepcopy(schema)
    value['properties']['question_importance'] = arr(QUESTION_IMPORTANCE, minimum)
    value['required'].append('question_importance')
    return value


INTAKE_OUTPUT = _with_basis(v3.INTAKE_OUTPUT)
ADD_OUTPUT = _with_basis(v3.ADD_OUTPUT)
# goal-duplicates/1 (docs/changes/2026-11-12-goal-dedupe): an add stage that was shown which questions already ask
# its goals (`asked`) may write nothing, when only an interpretive caveat is left to ask. The schema follows from the
# stage input, so the receipt of an add stage made before (no `asked`, at least one question) still validates.
GOAL_DUPLICATES = 'goal-duplicates/1'
ADD_OUTPUT_OPEN = _with_basis(v3.ADD_OUTPUT, 0)
ADD_OUTPUT_OPEN['properties']['questions']['minItems'] = 0


def shows_asked(ctx):
    return any('asked' in goal for goal in (ctx or {}).get('goals', []))


def add_schema(ctx):
    return ADD_OUTPUT_OPEN if shows_asked(ctx) else ADD_OUTPUT
FIX_OUTPUT = _with_basis(v3.FIX_OUTPUT)
SUPPLEMENT_OUTPUT = obj(rows=arr(obj(question_id=TEXT, decision=v3.SUPPLEMENT_OUTPUT['properties']['rows']['items']['properties']['decision'],
                                     point={'anyOf': [POINT, {'type': 'null'}]}, duplicate_of=v3._NULLABLE, reason=TEXT), 1))
OUTPUTS = {**v3.OUTPUTS, 'coverage': COVERAGE_OUTPUT, 'item-review': ITEM_REVIEW_OUTPUT, 'supplement': SUPPLEMENT_OUTPUT,
           'add': ADD_OUTPUT, 'fix': FIX_OUTPUT}


# ---------------------------------------------------------------- importance per question (R2)
def collect_basis(rows, question_ids):
    """`question_importance` rows of an authoring output -> basis by question_id.

    Exactly one row per question the output wrote; an empty list means no basis was found. Contents are
    not judged here (R3); a malformed row is a format error of that stage (no new retry)."""
    require(type(rows) is list, 'v4 authoring: question_importance list required')
    found = {}
    for row in rows:
        require(type(row) is dict and set(row) == {'question_id', 'importance_basis'}, 'v4 authoring: malformed question_importance row')
        qid = row['question_id']
        require(qid not in found, f'v4 authoring: {qid} has two importance rows')
        b = row['importance_basis']
        require(type(b) is list and all(type(x) is dict and set(x) == {'kind', 'refs', 'quote', 'reason', 'year'}
                                         and (x['year'] is None or type(x['year']) is int)
                                         and type(x['refs']) is list and all(type(r) is dict and set(r) == {'source_id', 'pages'} for r in x['refs'])
                                         for x in b), f'v4 authoring: {qid} malformed importance_basis row')
        try:
            imp.validate_basis(b)
        except imp.ImportanceError as e:
            raise ValueError(f'v4 authoring: {qid} {e}') from None
        found[qid] = copy.deepcopy(b)
    missing = [q for q in question_ids if q not in found]
    require(not missing, 'v4 authoring: importance_basis missing for ' + ', '.join(missing) + ' (an empty list when none)')
    require(set(found) <= set(question_ids), 'v4 authoring: importance rows for questions this output did not write')
    return found


def without_basis(value):
    """The /3 shape of a /4 authoring output (for the /3 checks and merges)."""
    return {k: v for k, v in value.items() if k != 'question_importance'}


def check_intake(value):
    """The independent bank (1c) of map-tree/3: /3 shape plus one basis row per question."""
    require(type(value) is dict and set(value) == set(INTAKE_OUTPUT['properties']), 'v4 intake bank: fields')
    validate_shape(without_basis(value), v3.INTAKE_OUTPUT, 'v4 intake bank')
    return collect_basis(value['question_importance'], [q['question_id'] for q in value['bank']['questions']])


def empty_added(value):
    """An add output that writes no question (and so nothing a question would need)."""
    return type(value) is dict and value.get('questions') == []


def check_added(value, ctx, state=None):
    require(type(value) is dict and set(value) == set(ADD_OUTPUT['properties']), 'v4 add output: fields')
    if empty_added(value):
        require(shows_asked(ctx), 'v4 add: an output without questions needs the goals\' asked questions in its input')
        require(all(value[k] == [] for k in ADD_OUTPUT['properties']), 'v4 add: an output without questions carries nothing else')
        return value
    collect_basis(value['question_importance'], [q['question_id'] for q in value['questions']])
    v3.check_added(without_basis(value), ctx, state)
    return value


def check_fixed(value, ctx, state=None):
    require(type(value) is dict and set(value) == set(FIX_OUTPUT['properties']), 'v4 fix output: fields')
    collect_basis(value['question_importance'], [q['question_id'] for q in value['questions']])
    v3.check_fixed(without_basis(value), ctx, state)
    return value


# review-relations/1 (docs/changes/2026-11-11-place-by-review): the item review also names the map relations a question
# recalls, and the question is placed by them; the goal coverage judgment only finds what is not yet asked.
REVIEW_PLACEMENT = 'review-relations/1'
# review-relations/2 (docs/changes/2026-11-14-map-relation-guard): as /1, and a question whose item review names no map
# relation takes the relations its goal coverage judgment names where it answers some component (B); what is still
# unplaced goes once more to the supplement stage after the review (C), and what is left is reported (D).
REVIEW_PLACEMENT2 = 'review-relations/2'
# review-relations/3 (docs/changes/2026-11-29-points-never-dropped, PR-A): as /2, and
# - a question is a task whatever its item review said of its answer or design (the remarks are recorded as `flagged`);
# - a question neither its review nor B ties to a goal takes one goal its coverage judgment looked at it for: where it
#   answers the most components, else where it is only a candidate. It claims that goal's supported relations.
# - a question still untied stands on a relation the map check did not support: the relations its review names, else
#   the judged goal's own. The map check's doubt is about the map, not the question; the relation is marked
#   (`UNCHECKED`) and recorded (`uncheckedPlacements`), and no prerequisite order is taken from it.
# What is still unplaced was judged for no goal at all; it is reported as before.
REVIEW_PLACEMENT3 = 'review-relations/3'
PLACEMENT_RULE = {REVIEW_PLACEMENT: 'review', REVIEW_PLACEMENT2: 'review-coverage', REVIEW_PLACEMENT3: 'serve'}
RELATION_CLAIM = obj(relation_id=TEXT, part={'type': 'string', 'enum': ['whole', 'partial']}, reason=TEXT)


# answer-level/1 (docs/changes/2026-11-26-answer-holds-the-link): a new run's item review also names the exam years
# whose question asked something coarser than this question's answer (R2); the assembly leaves those current_exam
# rows out of the tier and raises a question that asks a link to the tier of the questions whose stems give it (R3).
ANSWER_LEVEL = 'answer-level/1'
OFF_LEVEL = 'off_level_exam_years'


# fix-kind/1 + split/1 (docs/changes/2026-11-29-points-never-dropped R5, R6-2): a new run's item review also names what
# kind of change its design remark asks for; a question whose remark asks for a split is split by its own stage into
# questions that each ask one of its links (the fix stage can only replace a question under its own id).
FIX_KIND = 'fix-kind/1'
FIX_KINDS = ('none', 'stem', 'layout', 'split')
SPLIT = 'split/1'
SPLIT_PARTS = 3          # new ids offered per split question
SPLIT_OUTPUT = obj(splits=arr(obj(question_id=TEXT, questions=arr(v3.AUTHORED_QUESTION), reason=_STRING)))
OUTPUTS['split'] = SPLIT_OUTPUT
_PICK = ('mcq', 'ox', 'multi_select')
_INHERITED = ('concept_id', 'point_ids', 'source_refs', 'conflict_id', 'importance')


def _units(question):
    return sorted(re.sub(r'\s+', ' ', u if type(u) is str else json.dumps(u, ensure_ascii=False, sort_keys=True)).strip()
                  for u in v3.normalize_cloze(question).get('answer_units') or [])


def split_problem(original, parts):
    """Why these questions are not a split of `original` (None when they are): together they ask exactly its answer
    units, and a recall question does not become a choice."""
    if _units(original) != sorted(u for part in parts for u in _units(part)):
        return '나눈 문항들의 답 단위를 합친 것이 원래 문항의 답 단위와 같지 않다(빠지거나 더해졌다)'
    if original.get('format') not in _PICK and any(part.get('format') in _PICK for part in parts):
        return '주관식 문항을 고르기(mcq·ox·multi_select)로 바꿨다'
    return None


def check_split(value, ctx):
    """One row per target. `questions` is [] (not split; say why) or the split: the first keeps the id, the others
    take allowed new ids."""
    require(type(value) is dict and set(value) == {'splits'} and type(value['splits']) is list
            and all(type(r) is dict and set(r) == {'question_id', 'questions', 'reason'} and type(r['questions']) is list
                    and type(r['reason']) is str for r in value['splits']), 'v4 split output: {"splits": [{question_id, questions, reason}]}')
    for r in value['splits']:
        if r['questions']:
            # the questions are authored ones, read as a fix stage's are (the same projection, then the shape)
            validate_shape(v3._authored({'questions': r['questions'], 'source_conflicts': [], 'visual_stimuli': [],
                                         'clinical_conflicts': []}), v3.FIX_OUTPUT, f"v4 split output: {r['question_id']}")
    targets = index_by(ctx['questions'], 'question_id')
    rows = index_by(value['splits'], 'question_id')
    require(set(rows) == set(targets), 'v4 split: exactly one row per target question')
    free = set(ctx['allowed_question_ids'])
    for qid, row in rows.items():
        parts = row['questions']
        if not parts:
            require(row['reason'].strip(), f'v4 split: {qid} is not split and gives no reason')
            continue
        require(len(parts) >= 2 and parts[0]['question_id'] == qid,
                f'v4 split: {qid} needs at least two questions, the first under the original id')
        new = [part['question_id'] for part in parts[1:]]
        require(len(new) == len(set(new)) and set(new) <= free, f'v4 split: {qid} uses a new id that is not allowed or twice')
        free -= set(new)
        problem = split_problem(targets[qid], parts)
        require(problem is None, f'v4 split: {qid} {problem}')
    return value


def apply_split(bank, clinical_conflicts, value, ctx):
    """The bank with every split applied: the original id keeps the first question, the others follow it in the
    bank. Each part takes the original's concept, points, citations and conflict; a later part names the original as
    its prerequisite. Returns (bank, clinical_conflicts, {original id: [ids of its parts]})."""
    check_split(value, ctx)
    targets = index_by(ctx['questions'], 'question_id')
    firsts, rest, bundles = [], [], {}
    for row in value['splits']:
        qid, parts = row['question_id'], copy.deepcopy(row['questions'])
        if not parts:
            continue
        for i, part in enumerate(parts):
            part.update({k: copy.deepcopy(targets[qid][k]) for k in _INHERITED if k in targets[qid]})
            part['prerequisites'] = list(targets[qid].get('prerequisites', [])) if i == 0 else [qid]
        firsts.append(parts[0])
        rest.extend(parts[1:])
        bundles[qid] = [part['question_id'] for part in parts]
    if not bundles:
        return bank, clinical_conflicts, {}
    merged, clinical_conflicts, _ = v3.merge_fixes(bank, clinical_conflicts, {
        'questions': firsts, 'source_conflicts': [], 'visual_stimuli': [], 'clinical_conflicts': []}, list(bundles))
    merged, clinical_conflicts = v3.merge_added(merged, clinical_conflicts, {
        'questions': rest, 'concepts': [], 'retrieval_plan': [], 'source_conflicts': [], 'visual_stimuli': [],
        'clinical_conflicts': []}, ctx['allowed_question_ids'])
    by_id = index_by(merged['questions'], 'question_id')
    moved = {q for ids in bundles.values() for q in ids[1:]}
    order = []
    for q in merged['questions']:
        if q['question_id'] in moved:
            continue
        order.append(q)
        order.extend(by_id[i] for i in bundles.get(q['question_id'], [])[1:])
    merged['questions'] = order
    return merged, clinical_conflicts, bundles


# provisional-tier/1 + fix-scope/1 (docs/changes/2026-11-29-points-never-dropped R1, R6): the tier a question would get
# is computed right after it is written, by the table the assembly computes, and the stages after it spend by it. The
# fix stage takes one round, only questions that are Important or higher, and only a remark it can act on; a fix is
# kept only when it leaves what its kind may not touch.
PROVISIONAL_TIER = 'provisional-tier/1'
FIX_SCOPE = 'fix-scope/1'
SCOPED_FIX_LIMIT = 1


# goal-scope/1 + add-scope/1 (R3, R4): an existence or a reverse goal is made only where a question that is Important or
# higher stands on it, and the add stage runs once and keeps only what has a reason to be asked: a question whose own
# basis makes it Important or higher, or one written for an existence goal, a reverse goal or a marked page.
GOAL_SCOPE = 'goal-scope/1'
ADD_SCOPE = 'add-scope/1'
SCOPED_ADD_LIMIT = 1
# added-tier/1 (사용자 결정 2026-11-30, measure.md 11-2): a clinical or a structural reason is enough for an added question
# to enter the bank, and it does not raise the question's tier (importance-basis/4). The manifest lists the questions
# the add stage wrote (`addedQuestions`), the parts a split made of them included.
ADDED_TIER = 'added-tier/1'
# exam-floor/1 (사용자 결정 2026-11-30, measure.md 11-5·11-6): an added question on a point that cites this year's
# professor's exam enters the bank and is at least Important (importance-basis/5). The citation adds nothing to the
# score: one exam question's citation sits on many questions of its points (RA 261123_05: 20 on one), so the score stays
# the question's own basis.
# Which exam pages are this year's professor's is read from the heads of the exam PDF's pages, not from the words of a
# point's citation: over 118 stored runs the citation's words told a 참고 page from the professor's own in 201 of 434.
EXAM_FLOOR = 'exam-floor/1'
EXAM_PAGE = re.compile(r'^## \S+ physical PDF page (\d+)\n', re.M)     # the page mark of the material text (prepare)
EXAM_HEADER = re.compile(r'^\s*(?:19|20)\d{2}(?:-[12])?\s*\|[^|\n]*\|\s*R?\d{1,3}\s*번', re.M)   # 「2023 | 김지은 | 79번」
EXAM_HEAD_CHARS = 400
REFERENCE_MARK = '참고 기출'   # the head of another professor's exam question (docs/policies/jokbo-attachments.md)


def own_exam_pages(text):
    """exam-floor/1: the physical pages of an exam source's material text that hold this year's professor's exam
    questions. The common jokbo PDF heads each question page with 「연도 | 교수 | N번」 and 「같은 교수 기출 우선」 or
    「참고 기출」; a headed page not marked 참고 기출 is this year's professor's. A text with no headed page at all is
    not in that format, and every page of it counts (the floor errs towards keeping a question)."""
    marks = list(EXAM_PAGE.finditer(text))
    heads = {int(m.group(1)): text[m.end():(marks[i + 1].start() if i + 1 < len(marks) else len(text))][:EXAM_HEAD_CHARS]
             for i, m in enumerate(marks)}
    headed = {n for n, head in heads.items() if EXAM_HEADER.search(head)}
    if not headed:
        return sorted(heads)
    return sorted(n for n in headed if REFERENCE_MARK not in heads[n])


def check_exam_pages(rows, brief=None):
    """`examFloor.pages`: [{source_id, pages}] → {source_id: {pages}}. With the brief: only of its exam sources."""
    require(type(rows) is list and all(
        type(r) is dict and set(r) == {'source_id', 'pages'} and type(r['source_id']) is str and type(r['pages']) is list
        and all(type(n) is int and n > 0 for n in r['pages']) and r['pages'] == sorted(set(r['pages'])) for r in rows)
        and len({r['source_id'] for r in rows}) == len(rows), 'exam-floor: pages need a source_id and sorted physical pages')
    if brief is not None:
        exams = {x['source_id'] for x in brief['sources'] if x.get('kind') == 'exam'}
        require({r['source_id'] for r in rows} <= exams, 'exam-floor: pages of a source that is not an exam')
    return {r['source_id']: set(r['pages']) for r in rows}


def exam_points(brief, pages):
    """exam-floor/1: brief points whose evidence cites one of this year's professor's exam pages."""
    return marked_points(brief, pages)


def exam_floor_questions(brief, bank, written, pages):
    """exam-floor/1: the questions an add stage wrote that stand on such a point, in bank order."""
    points, written = set(exam_points(brief, pages)), set(written or ())
    return [q['question_id'] for q in bank['questions']
            if q['question_id'] in written and points & set(q.get('point_ids') or [])]


def added_to_keep(value, profile, special_points=()):
    """(ids kept, [{question_id, point_ids, question, reason}] left out) of an add output."""
    special = set(special_points)
    basis = collect_basis(value['question_importance'], [q['question_id'] for q in value['questions']])
    keep, left = [], []
    for q in value['questions']:
        qid = q['question_id']
        if imp.score(basis[qid], profile['emphasis_style'])['tier'] != 'Optional' or special & set(q.get('point_ids') or []):
            keep.append(qid)
        else:
            left.append({'question_id': qid, 'point_ids': list(q.get('point_ids') or []), 'question': q.get('question', ''),
                         'reason': '중요도 근거가 없거나 약해 Optional'})
    return keep, left


def added_part(value, question_ids):
    """The part of an add output that belongs to `question_ids`: their questions, basis and images, the new concepts
    they use with their retrieval plans, and the conflicts they cite."""
    keep = set(question_ids)
    out = copy.deepcopy(value)
    out['questions'] = [q for q in out['questions'] if q['question_id'] in keep]
    out['question_importance'] = [r for r in out['question_importance'] if r['question_id'] in keep]
    out['visual_stimuli'] = [s for s in out['visual_stimuli'] if s['question_id'] in keep]
    concepts = {q['concept_id'] for q in out['questions']}
    out['concepts'] = [c for c in out['concepts'] if c['concept_id'] in concepts]
    out['retrieval_plan'] = [p for p in out['retrieval_plan'] if p['concept_id'] in concepts]
    cited = {q['conflict_id'] for q in out['questions'] if q.get('conflict_id')}
    out['source_conflicts'] = [c for c in out['source_conflicts'] if c['conflict_id'] in cited]
    out['clinical_conflicts'] = [c for c in out['clinical_conflicts'] if c['conflict_id'] in cited]
    return out


PREREQUISITE_MOVES = 'prerequisite-moves/1'


def prerequisite_moves(bank, coverage_rows):
    """R6-3: [{from, to}] — a question the duplicate judgments would merge away, that another question names as its
    prerequisite, and the question kept in its place. The dependant then waits for the kept one, and the duplicate
    can be merged instead of being served twice. A move that would make a question wait for itself (through the
    prerequisites of the kept one) is left out; the assembly keeps such a prerequisite as before."""
    verdict = {q['question_id']: 'ok' for q in bank['questions']}
    kept = {m['question_id']: m['kept'] for m in merged_duplicates(coverage_rows, bank, verdict)}
    before = {q['question_id']: list(q.get('prerequisites', [])) for q in bank['questions']}

    def needs(qid, seen=()):
        out = set()
        for p in before.get(qid, []):
            if p not in seen:
                out |= {p} | needs(p, (*seen, p))
        return out
    moves = []
    for gone, keep in kept.items():
        dependants = [q for q, pres in before.items() if gone in pres]
        if dependants and not any(d == keep or d in needs(keep) for d in dependants):
            moves.append({'from': gone, 'to': keep})
    return moves


def move_prerequisites(bank, moves):
    to = {m['from']: m['to'] for m in moves}
    if not to:
        return bank
    questions = []
    for q in bank['questions']:
        if set(q.get('prerequisites', [])) & set(to):
            q = {**q, 'prerequisites': list(dict.fromkeys(to.get(p, p) for p in q['prerequisites']))}
        questions.append(q)
    return {**bank, 'questions': questions}


def provisional_tiers(brief, bank, coverage_rows, basis, profile, presuppositions=None, exam_date=None, answer_level=False,
                      reasons_only=None, exam_floor=None):
    """{question_id: tier} as the assembly would compute it now: the question's basis, a marked page (from the goals
    it answers; the review's evidence pages are not there yet) and, for answer-level runs, the trunk raised to the
    questions standing on it. Off-level exam rows are the review's to find, so none is left out here."""
    ids = [q['question_id'] for q in bank['questions']]
    pages = marked_pages(profile, exam_date)
    marked = sorted(set(marked_questions(brief, coverage_rows, pages)) & set(ids)) if pages else None
    carries = carried_by(brief, bank, coverage_rows, presuppositions) if answer_level else None
    table = question_table({q: basis[q] for q in ids}, profile, bank, marked, carries, reasons_only=reasons_only,
                           exam_floor=None if exam_floor is None else exam_floor_questions(brief, bank, reasons_only, exam_floor))
    return {qid: row['tier'] for qid, row in table['questions'].items()}


QUALITY_ADVICE = '문항 품질: '   # generation_v2.quality_reasons: a measure that advises (length, exposed words), not an error


def fix_kind_of(review, code_findings=()):
    """What a fix of this question may change: 'code' (a format error the code found), 'answer' (the review doubts
    the answer), 'advice' (the code's quality measures only: the shape may change, the answer content may not),
    'stem' or 'layout' (its design remark), or None when the fix stage has nothing it can act on.

    `code_findings`: the code's texts for this question (True stands for a format error)."""
    found = [True] if code_findings is True else list(code_findings or [])
    if any(f is True or not str(f).startswith(QUALITY_ADVICE) for f in found):
        return 'code'
    if review['verdict'] != 'ok':
        return 'answer'
    if found:
        return 'advice'
    if review['design'] != 'ok' and review.get('fix_kind') in ('stem', 'layout'):
        return review['fix_kind']
    return None


def _letters(question):
    """The answer units as a bag of words, whatever way they are grouped into units."""
    return sorted(w for u in _units(question) for w in re.findall(r'\w+', u))


def _carried(word, words):
    """Is `word` among `words`, the same up to a particle or an ending (근위부 ~ 근위부와, papule ~ papules)."""
    return any(word == w or (len(w) >= 2 and word.startswith(w)) or (len(word) >= 2 and w.startswith(word)) for w in words)


def _outside(original, fixed):
    """(answer words that are gone, answer words that came from outside) of a fix that may move words between the
    frame and the answer: a word of the old answer is still asked or now given in the question, and a word of the
    new answer was in the old question or answer."""
    said = lambda q: {w.casefold() for w in re.findall(r'\w+', q.get('question') or '')}   # noqa: E731
    had, has = ({w.casefold() for w in _letters(q)} for q in (original, fixed))
    return (sorted(w for w in had if not _carried(w, has | said(fixed))),
            sorted(w for w in has if not _carried(w, had | said(original))))


def fix_problem(kind, original, fixed):
    """Why this fix is not kept (None when it is). A fix answers the question it was given: a stem fix leaves the
    answer as it is, a layout fix only regroups the answer, a fix for the code's advice keeps the content of the
    answer (words may move between the frame and the answer), and none turns a recall question into a choice."""
    if kind == 'code':
        return None
    if kind == 'advice':
        gone, new = _outside(original, fixed)
        if gone or new:
            return ('모양만 고칠 문항의 답 내용이 바뀌었다('
                    + ' · '.join(t for t in (gone and '빠짐: ' + ', '.join(gone[:6]), new and '새로 들어옴: ' + ', '.join(new[:6])) if t) + ')')
    if original.get('format') not in _PICK and fixed.get('format') in _PICK:
        return '주관식 문항을 고르기(mcq·ox·multi_select)로 바꿨다'
    if kind == 'stem' and (_units(original) != _units(fixed) or original.get('format') != fixed.get('format')):
        return '발문만 고칠 문항의 정답·형식이 바뀌었다'
    if kind == 'layout' and _letters(original) != _letters(fixed):
        return '배열만 고칠 문항의 답 내용이 바뀌었다(빠지거나 더해졌다)'
    return None


def review_schema(ctx):
    """The item-review output schema of this review input: with evidence pages when the input names a notes source,
    with the recalled map relations when it lists the map relations, with the off-level exam years when it asks for
    the exam level (exam_level)."""
    evidence, relations, level = bool(ctx.get('evidence_source')), 'map_relations' in ctx, bool(ctx.get('exam_level'))
    kinds = bool(ctx.get('fix_kinds'))
    if not relations and not level and not kinds:
        return ITEM_REVIEW_EVIDENCE_OUTPUT if evidence else ITEM_REVIEW_OUTPUT
    schema = copy.deepcopy(ITEM_REVIEW_EVIDENCE_OUTPUT if evidence else ITEM_REVIEW_OUTPUT)
    item = schema['properties']['reviews']['items']
    if relations:
        item['properties']['relations'] = arr(RELATION_CLAIM)
        item['required'].append('relations')
    if level:
        item['properties'][OFF_LEVEL] = arr({'type': 'integer'})
        item['required'].append(OFF_LEVEL)
    if kinds:
        item['properties']['fix_kind'] = {'type': 'string', 'enum': list(FIX_KINDS)}
        item['required'].append('fix_kind')
    return schema


def map_relations(brief, map_checks):
    """The review input's map relations: those the map check supported (an unreviewed relation cannot be tested) and
    some goal carries (a question is placed on goals by them), each with its two concept labels and the fact it states.
    The first judgment of a relation stands, as at assembly."""
    status = {}
    for m in map_checks:
        for r in m['relation_checks']:
            status.setdefault(r['relation_id'], r['status'])
    labels = {c['concept_id']: c['label'] for c in brief['concepts']}
    on_goals = {rid for t in brief['targets'] for d in t['directions'] for rid in d['relation_ids']}
    return [{'relation_id': r['relation_id'], 'from': labels.get(r['from_id'], r['from_id']), 'to': labels.get(r['to_id'], r['to_id']),
             'kind': r['kind'], 'condition': r.get('condition', '')}
            for r in brief['relations'] if status.get(r['relation_id']) == 'supported' and r['relation_id'] in on_goals]


def relation_findings(brief):
    """A (docs/changes/2026-11-14-map-relation-guard): goals whose relations cannot tell what they recall.

    A content relation is any but `classification` (the provided Map's parent_id hierarchy). A goal with no content
    relation, or with the same content relations as three or more other goals, gives the item review nothing to name
    for a question that asks it, and the question drops out of the map (261105_03: 75 of 138 goals, 107 questions).
    Returns brief-fix findings, as brief_findings does; the brief is not changed."""
    kinds = {r['relation_id']: r['kind'] for r in brief['relations']}
    goals = [d for t in brief['targets'] for d in t['directions']]
    content = {d['direction_id']: frozenset(r for r in d['relation_ids'] if kinds.get(r) != 'classification') for d in goals}
    shared = {}
    for did, rel in content.items():
        shared.setdefault(rel, []).append(did)
    out = []
    for d in goals:
        did = d['direction_id']
        if not content[did]:
            out.append(f'{did}: 계층(classification) 관계만 있다. 이 방향이 회상시키는 원본 사실을 잇는 내용 관계를 relations에 만들고 relation_ids에 넣어라.')
        elif len(shared[content[did]]) >= RELATION_SHARED:
            others = [x for x in shared[content[did]] if x != did]
            out.append(f'{did}: 다른 방향 {len(others)}개({", ".join(others[:6])})와 내용 관계 묶음이 같다. 방향마다 그 방향이 회상시키는 사실을 잇는 관계로 나눠라.')
    return out


def relation_defect_share(brief):
    goals = sum(len(t['directions']) for t in brief['targets'])
    return len(relation_findings(brief)) / goals if goals else 0.0


PROVISIONAL_CONTEXT = {'clinical_context_status': 'consistent', 'clinical_context_problem': 'none',
                       'clinical_context_reason': 'C: provisional placement before the context judgment; placement does not read it'}


def provisional_unplaced(brief, bank, coverage_rows, map_check, reviews, basis, profile, *, revision, title, exam_date,
                         placement):
    """C: the questions the assembly would leave off the map now (after the review, before the context judgment), by
    the same assembly the run ends with. The clinical-context slot does not take part in placement."""
    raw = assessment_raw(brief, bank, coverage_rows, map_check, reviews, PROVISIONAL_CONTEXT, 'C provisional placement', placement)
    audit = compile_assessment(brief, bank, v2.envelope(brief, bank, raw), placement)
    _, placed, _ = assemble(brief, bank, audit, coverage_rows, basis, profile, revision=revision, title=title,
                            exam_date=exam_date, placement=placement)
    return placed['unplacedQuestions']


def check_review_input(value, ctx):
    source = ctx.get('evidence_source')
    validate_shape(value, review_schema(ctx), 'v4 review output')
    if source:
        for r in value['reviews']:
            check_evidence(r['evidence'], source['page_count'], r['question_id'])
    if 'map_relations' in ctx:
        known = {r['relation_id'] for r in ctx['map_relations']}
        for r in value['reviews']:
            ids = [c['relation_id'] for c in r['relations']]
            require(len(ids) == len(set(ids)) and set(ids) <= known,
                    f"v4 review: {r['question_id']} names a relation that is not a supported map relation, or one twice")
    if ctx.get('exam_level'):
        cited = {r['question_id']: {b['year'] for b in r['importance_basis'] if b['kind'] == 'current_exam'}
                 for r in ctx['question_importance']}
        for r in value['reviews']:
            years = r[OFF_LEVEL]
            require(len(years) == len(set(years)) and set(years) <= cited.get(r['question_id'], set()),
                    f"v4 review: {r['question_id']} names an off-level exam year its basis does not cite, or one twice")
    v3.check_review_input({'reviews': [{k: v for k, v in r.items() if k not in ('importance_note', 'evidence', 'relations', OFF_LEVEL, 'fix_kind')}
                                       for r in value['reviews']]}, ctx)
    return value


def off_level_years(item_reviews, basis):
    """{question: exam years} the last item reviews found off level, kept to the years the basis still cites (a fix
    may have rewritten the basis after the review)."""
    out = {}
    for r in item_reviews or []:
        cited = {b['year'] for b in basis.get(r['question_id'], []) if b['kind'] == 'current_exam'}
        years = sorted(set(r.get(OFF_LEVEL) or []) & cited)
        if years:
            out[r['question_id']] = years
    return out


def carried_by(brief, bank, coverage_rows, presuppositions):
    """{trunk question: [questions whose stem gives, as known, the link the trunk asks]} from the presupposition
    records: the questions a record names as recalling the link, or, for a link nobody recalled, the questions that
    answer the whole existence goal made for it."""
    present = {q['question_id'] for q in bank['questions']}
    whole = {}
    for qid, did in pre.whole_answers(coverage_rows, brief, presuppositions):
        whole.setdefault(did, set()).add(qid)
    targets = {p['point_id']: p.get('target_ids') or [] for p in brief['points']}
    goals = {t['target_id']: [d['direction_id'] for d in t['directions']] for t in brief['targets']}
    out = {}
    for r in presuppositions or []:
        leaf = r['question_id']
        if leaf not in present:
            continue
        trunks = set(r['recalled_by'])
        if r['point_id']:
            for tid in targets.get(r['point_id'], []):
                for did in goals.get(tid, []):
                    trunks |= whole.get(did, set())
        for trunk in sorted((trunks & present) - {leaf}):
            if leaf not in out.setdefault(trunk, []):
                out[trunk].append(leaf)
    return {k: sorted(v) for k, v in sorted(out.items())}


# ---------------------------------------------------------------- evidence pages and citations (review-evidence/1)
def evidence_source(sources):
    """{source_id, page_count} of the notes PDF the reviews name pages of, or None (no notes PDF: nothing to name)."""
    notes = [s for s in sources if s.get('kind') == 'notes' and s.get('page_count')]
    return {'source_id': notes[0]['source_id'], 'page_count': notes[0]['page_count']} if notes else None


def check_evidence(evidence, page_count, qid):
    """single: one page, linked: two or more, unresolved: none; real pages of the notes, each with its proof."""
    pages = [s['page'] for s in evidence['slides']]
    count = {'single': len(pages) == 1, 'linked': len(pages) >= 2, 'unresolved': not pages}[evidence['mode']]
    require(count, f'v4 review: {qid} evidence pages do not fit mode {evidence["mode"]}')
    require(len(set(pages)) == len(pages) and all(type(p) is int and 1 <= p <= page_count for p in pages),
            f'v4 review: {qid} evidence names a page outside the notes (1-{page_count})')


def evidence_pages(review):
    """The notes pages a review proves its answer with; None when it has none (unresolved, or an older review)."""
    evidence = (review or {}).get('evidence')
    if not evidence or evidence['mode'] == 'unresolved':
        return None
    return sorted(s['page'] for s in evidence['slides'])


def _cited(refs, source_id):
    return sorted({p for sid, p in v3.cited_pages([r for r in refs if r['source_id'] == source_id])})


def aligned_refs(refs, source_id, pages):
    """`refs` with the `source_id` citations replaced by one per evidence page, where the first of them stood."""
    at = next((i for i, r in enumerate(refs) if r['source_id'] == source_id), 0)
    others = [copy.deepcopy(r) for r in refs if r['source_id'] != source_id]
    before = len([r for r in refs[:at] if r['source_id'] != source_id])
    return others[:before] + [{'source_id': source_id, 'locator': f'PDF 물리 {p}쪽'} for p in pages] + others[before:]


def align_citations(bank, reviews, source_id):
    """R2: the notes citations of each question follow its review's evidence pages. Nothing else changes: text,
    answers and other sources' citations stay. Returns the bank and one record per changed question."""
    bank = copy.deepcopy(bank)
    reviews = reviews if isinstance(reviews, dict) else index_by(reviews, 'question_id')
    records = []
    for q in bank['questions']:
        pages = evidence_pages(reviews.get(q['question_id']))
        refs = q.get('source_refs', [])
        if pages is None or _cited(refs, source_id) == pages:
            continue
        after = aligned_refs(refs, source_id, pages)
        records.append({'question_id': q['question_id'], 'before': copy.deepcopy(refs), 'after': after})
        q['source_refs'] = copy.deepcopy(after)
    return bank, records


def check_alignments(meta, final):
    """The consumer side of R2. The alignment runs once after every fix (context repair included), so every final
    question cites its last review's evidence pages, through an alignment record when it did not already.
    `final`: question by id. Returns the questions in their pre-alignment form for the add-only check."""
    records = meta.get('citationAlignments', [])
    require(type(records) is list and len({r['question_id'] for r in records}) == len(records), 'result4: citation alignments repeat a question')
    source = meta.get('reviewEvidence', {}).get('sourceId')
    reviews = index_by(meta['itemReviews'], 'question_id')
    before = dict(final)
    for r in records:
        qid = r['question_id']
        require(qid in final and qid in reviews, 'result4: a citation alignment names a missing question')
        pages = evidence_pages(reviews[qid])
        require(pages is not None and _cited(r['after'], source) == pages and _cited(r['before'], source) != pages,
                f'result4: {qid} citation alignment is not its review evidence')
        require(r['after'] == aligned_refs(r['before'], source, pages), f'result4: {qid} alignment changed more than the notes citations')
        require(final[qid].get('source_refs') == r['after'], f'result4: {qid} citations differ from the alignment')
        before[qid] = {**final[qid], 'source_refs': copy.deepcopy(r['before'])}
    aligned = {r['question_id'] for r in records}
    for qid, q in final.items():
        if qid in aligned:
            continue
        pages = evidence_pages(reviews.get(qid))
        require(pages is None or _cited(q.get('source_refs', []), source) == pages,
                f'result4: {qid} cites other notes pages than its review evidence without an alignment')
    return before


def _as_v3_points(value):
    """A /4 supplement output or points doc in /3 form (an empty basis on every point) so the /3 checks and
    attach_points run unchanged; the basis is dropped again afterwards."""
    value = copy.deepcopy(value)
    for p in value.get('points', []):
        require('importance_basis' not in p, 'v4: exam points carry no importance (R1)')
        p['importance_basis'] = []
    for r in value.get('rows', []):
        if type(r) is dict and type(r.get('point')) is dict:
            require('importance_basis' not in r['point'], 'v4 supplement: a point carries no importance (R1)')
            r['point']['importance_basis'] = []
    return value


def check_supplement(value, ctx, state=None):
    v3.check_supplement(_as_v3_points(value), ctx, {'points_doc': _as_v3_points(state['points_doc'])} if state is not None else None)
    return value


def attach_points(points_doc, output, off_goal_ids, page_counts, reserved=()):
    """v3.attach_points for /4 points (no basis): returns (points_doc, decisions)."""
    value, _, decisions = v3.attach_points(_as_v3_points(points_doc), _as_v3_points(output), off_goal_ids, page_counts,
                                           reserved)
    for p in value['points']:
        p.pop('importance_basis')
    return value, decisions


# ---------------------------------------------------------------- marked pages (2026-11-25-professor-marked-pages)
MARKED_SOURCES = ('notes', 'admin')
MARKED_ORIGIN = 'marked'


def check_marked_pages(value):
    """`notebook_profile.marked_pages`: the professor's words that name pages for the exam, and those pages.

    {instruction: {quote, refs, year, source: notes|admin}, marker, pages: [{source_id, pages}]}. The pages are the
    lecture's own pages (what the words point at); the instruction refs are where the words are written."""
    def refs(rows, what):
        require(type(rows) is list and rows and all(type(r) is dict and type(r.get('source_id')) is str and r['source_id']
                and type(r.get('pages')) is list and r['pages'] and all(type(n) is int and n >= 1 for n in r['pages'])
                for r in rows), f'marked_pages: {what} need source_id and physical pages')
        require(len({r['source_id'] for r in rows}) == len(rows), f'marked_pages: {what} name each source once')
    require(type(value) is dict, 'marked_pages: object required')
    ins = value.get('instruction')
    require(type(ins) is dict and type(ins.get('quote')) is str and ins['quote'].strip(), "marked_pages: the professor's words are required")
    require(type(ins.get('year')) is int and ins.get('source') in MARKED_SOURCES, 'marked_pages: instruction year and source (notes|admin)')
    if ins['source'] == 'notes':
        refs(ins.get('refs'), 'instruction refs')
    require(type(value.get('marker')) is str, 'marked_pages: marker must be a string')
    refs(value.get('pages'), 'pages')
    # marked-tier/1 (docs/changes/2026-11-30-main-quiz-v5): the floor of these pages, when the administrator's record names
    # one. A model never writes it: what the notes say gives Core, as before.
    require('tier' not in value or (value['tier'] in imp.MARKED_TIERS and ins['source'] == 'admin'),
            "marked_pages: tier is Core or Essential, and only in the administrator's record")
    # marked-only/1 (same change, 사용자 「다른 슬라이드에서는 문제를 정말정말 중요한게 아니면 안 내도 될듯」): the professor sets
    # questions from these pages only. It is an instruction to the bank authoring; no tier is lowered by it.
    require('exclusive' not in value or (value['exclusive'] is True and ins['source'] == 'admin'),
            "marked_pages: exclusive is true, and only in the administrator's record")
    require(set(value) <= {'instruction', 'marker', 'pages', 'tier', 'exclusive'}, 'marked_pages: unknown field')
    return value


def marked_pages(profile, exam_date=None):
    """{source_id: set(pages)} the importance floor applies to, or None. Words found only in an earlier year's notes
    are reported for the admin and not applied (user decision 3, 2026-11-25); the admin's record always applies."""
    value = (profile or {}).get('marked_pages')
    if value is None:
        return None
    check_marked_pages(value)
    ins = value['instruction']
    year = int(exam_date[:4]) if type(exam_date) is str and exam_date[:4].isdigit() else None
    if ins['source'] != 'admin' and (year is None or ins['year'] < year):
        return None
    return {r['source_id']: set(r['pages']) for r in value['pages']}


def marked_points(brief, pages):
    """Brief points cited on a marked page."""
    return [p['point_id'] for p in brief['points']
            if any(set(e.get('pages') or []) & pages.get(e['source_id'], set()) for e in p.get('evidence') or [])]


def marked_goals(brief, pages):
    """Goals (direction ids) of the targets of points cited on a marked page: what a fill on those pages writes for."""
    pids = set(marked_points(brief, pages))
    tids = {tid for p in brief['points'] if p['point_id'] in pids for tid in p.get('target_ids') or []}
    return [d['direction_id'] for t in brief['targets'] if t['target_id'] in tids for d in t['directions']]


def marked_questions(brief, coverage_rows, pages, item_reviews=None, evidence_source=None):
    """Questions whose answer is on a marked page.

    review-evidence/1 runs: the item review's own evidence slides (the page the answer was checked on) — on the
    2026-11-25 전신경화증 revision this took the 47 questions answered on a sun page and none from the pages around
    them. Older runs: questions answering a component (`location=answer`) of a goal from a marked point's target."""
    if evidence_source is not None:
        wanted = pages.get(evidence_source, set())
        return sorted(r['question_id'] for r in item_reviews or []
                      if {s['page'] for s in (r.get('evidence') or {}).get('slides', [])} & wanted)
    dids = set(marked_goals(brief, pages))
    return sorted({qid for r in coverage_rows if r['direction_id'] in dids for qid in covering(r)})


def marked_report(brief, coverage_rows, pages, table, item_reviews=None, evidence_source=None):
    """Per marked page: points, goals, covered goals and Core+ questions (reported, never a gate)."""
    rows = index_by(coverage_rows, 'direction_id')
    tiers = table['questions']
    out = []
    for sid, nums in sorted(pages.items()):
        for n in sorted(nums):
            one = {sid: {n}}
            pids = set(marked_points(brief, one))
            dids = marked_goals(brief, one)
            goals = [{'direction_id': did} for did in dids]
            qids = marked_questions(brief, coverage_rows, one, item_reviews, evidence_source)
            out.append({'source_id': sid, 'page': n, 'points': len(pids), 'goals': len(goals),
                        'covered': sum(1 for d in goals if d['direction_id'] in rows and rows[d['direction_id']]['status'] == 'covered'),
                        'coreOrAbove': sum(1 for q in qids if q in tiers and imp.ORDER[tiers[q]['tier']] >= imp.ORDER[imp.MARKED_TIER])})
    return out


def check_points(points_doc):
    """A /4 exam-point document: schema version, IDs, the notebook profile; no basis on any point."""
    require(type(points_doc) is dict and points_doc.get('schema_version') == 'exam-point-extract/4', 'v4: points are not exam-point-extract/4')
    profile = points_doc.get('notebook_profile')
    require(type(profile) is dict and profile.get('emphasis_style') in imp.STYLES, 'v4: notebook_profile.emphasis_style required')
    if 'marked_pages' in profile:
        check_marked_pages(profile['marked_pages'])
    ids = [p.get('point_id') for p in points_doc.get('points', [])]
    require(ids and len(ids) == len(set(ids)), 'v4: point IDs')
    require(all('importance_basis' not in p for p in points_doc['points']), 'v4: exam points carry no importance (R1)')
    return points_doc


def question_table(basis, profile, bank, marked=None, carries=None, off_level=None, reasons_only=None, exam_floor=None):
    """The importance table of the final bank: every question needs its basis, nothing else is accepted.
    `marked`: question ids answering a marked page (importance-basis/2), None for /1.
    `carries`, `off_level`: answer-level/1 (importance-basis/3), None for /1 and /2.
    `reasons_only`: added-tier/1 (importance-basis/4) — the questions an add stage wrote; the ones still in the bank
    are the table's.
    `exam_floor`: exam-floor/1 (importance-basis/5) — the ones of them on a point that cites this year's exam."""
    qids = [q['question_id'] for q in bank['questions']]
    require(set(basis) == set(qids), 'v4 importance: every question of the bank needs exactly one basis')
    if reasons_only is not None:
        reasons_only = [q for q in qids if q in set(reasons_only)]
    return imp.question_table({qid: basis[qid] for qid in qids}, profile, marked, carries, off_level, reasons_only, exam_floor)


def project_importance(bank, table):
    """Bank 3.3 snapshot: question tier/importance from its own basis, concepts take their questions' max.

    The proof has the /2 shape, so `v2.restore_importance` restores the bank behind it."""
    value = copy.deepcopy(bank)
    rows = table['questions']
    for q in value['questions']:
        d = rows[q['question_id']]
        q.update(tier=d['tier'], importance=d['importance'])
    for c in value['concepts']:
        own = [rows[q['question_id']]['tier'] for q in value['questions'] if q['concept_id'] == c['concept_id']]
        tier = max(own, key=imp.ORDER.get) if own else c['tier']
        c.update(tier=tier, importance=imp.BANK_IMPORTANCE[tier])
    value['build_meta']['schema_version'] = '3.3'
    proof = {'policy': table['policy'], 'table': table, 'sourceBankHash': document_hash(bank), 'schemaVersion': bank['build_meta']['schema_version'],
             'original': {x.get('question_id', x.get('concept_id')): {'tier': x['tier'], 'importance': x['importance']}
                          for x in [*bank['questions'], *bank['concepts']]},
             'fallback': []}
    return value, proof


def target_questions(brief, review, bank):
    """Questions of each target: its mappings, else the targets of the question's own exam points."""
    owned = {t['target_id']: [] for t in brief['targets']}
    mapped = set()
    for m in review['mappings']:
        if m['target_id'] in owned and m['question_id'] not in owned[m['target_id']]:
            owned[m['target_id']].append(m['question_id'])
            mapped.add(m['question_id'])
    point_targets = {p['point_id']: p.get('target_ids', []) for p in brief['points']}
    for q in bank['questions']:
        if q['question_id'] in mapped:
            continue
        for pid in q.get('point_ids') or []:
            for tid in point_targets.get(pid, []):
                if tid in owned and q['question_id'] not in owned[tid]:
                    owned[tid].append(q['question_id'])
    return owned


def target_importance(brief, review, bank, table):
    counts = {x['source_id']: x.get('page_count') for x in brief['sources']}
    return {tid: imp.target_axes(table, qids, counts) for tid, qids in target_questions(brief, review, bank).items()}


def importance_warnings(table):
    """Reported, never blocking (spec R2): Must-Know share and one forecast quote on many questions."""
    rows = table['questions']
    _, warn = imp.must_know_share(list(rows.values()))
    spread = imp.forecast_spread([{'point_id': qid, 'importance_basis': r['basis']} for qid, r in rows.items()])
    out = {'mustKnow': warn, 'forecastSpread': {k: v for k, v in spread.items() if len(v) > 1}}
    if table['policy'] == imp.POLICY2 or 'marked' in table:
        out['markedFloor'] = sorted(qid for qid, r in rows.items() if r['rule'] == 'marked_page')
    if table['policy'] in (imp.POLICY3, imp.POLICY4, imp.POLICY5):
        out['carriedFloor'] = sorted(qid for qid, r in rows.items() if r['rule'] == 'carries')
        out['offLevelExam'] = table['offLevel']
    if 'examFloor' in table:
        out['examPointFloor'] = sorted(qid for qid, r in rows.items() if r['rule'] == 'exam_point')
    return out


def importance_notes(reviews):
    """R3: the item review may doubt a basis; that is a note for the admin, never a verdict."""
    return [{'question_id': r['question_id'], 'note': r['importance_note']} for r in reviews if r.get('importance_note', '').strip()]


def with_importance(ctx, basis):
    """A review/fix input plus the current basis of its questions (the fix copies it unless the content changes;
    the review may note a basis the source contradicts)."""
    return {**ctx, 'question_importance': [{'question_id': q['question_id'], 'importance_basis': copy.deepcopy(basis.get(q['question_id'], []))}
                                           for q in ctx['questions']]}


def map_check_input(brief, target_ids=None):
    """C2m without importance (R3): goals, relations and their cited pages only."""
    value = v3.map_check_input(brief, None, target_ids)
    for row in value['targets']:
        row.pop('importance_basis')
    return value


# ---------------------------------------------------------------- coverage (R5)
def answered(evidence):
    return {p['component_id'] for p in evidence['components'] if p['location'] == 'answer'}


def full(row, goal):
    """Every component answered by some question, and a visual goal asked through an identified image."""
    comps = {c['component_id'] for c in goal['components']}
    union = set().union(*(answered(e) for e in row['evidence'])) if row['evidence'] else set()
    visual = (not goal['requires_visual']) or any(answered(e) and e['visual_verdict'] == 'ok' for e in row['evidence'])
    return union == comps and visual


def check_coverage(value, goals, questions):
    """/3 shape and references; covered is the union of answered components (R5); duplicates are named
    only among questions that answer in that goal, and one question sits in at most one group."""
    validate_shape(value, COVERAGE_OUTPUT, 'v4 coverage output')
    rows = index_by(value['rows'], 'direction_id')
    require(set(rows) == {g['direction_id'] for g in goals}, 'v4 coverage: one row per goal')
    qids = {q['question_id'] for q in questions}
    goals = {g['direction_id']: g for g in goals}
    units = {q['question_id']: len(q.get('answer_units', [])) for q in questions}
    for did, row in rows.items():
        allowed = {r['relation_id'] for r in goals[did]['relations']}
        comps = {c['component_id'] for c in goals[did]['components']}
        index_by(row['evidence'], 'question_id')
        for e in row['evidence']:
            require(e['question_id'] in qids, 'v4 coverage: evidence names a question outside the batch')
            require(set(e['tested_relation_ids']) <= allowed, 'v4 coverage: tested relation outside the goal')
            require({p['component_id'] for p in e['components']} == comps, 'v4 coverage: each component needs evidence')
            for p in e['components']:
                ix = p['answer_unit_indices']
                require(len(ix) == len(set(ix)) and all(i < units[e['question_id']] for i in ix), 'v4 coverage: nonexistent answer unit')
                require(bool(ix) == (p['location'] == 'answer'), 'v4 coverage: only answer units are recalled evidence')
        if row['status'] != 'unknown':
            want = 'covered' if full(row, goals[did]) else 'missing'
            require(row['status'] == want, f'v4 coverage: {did} is {want} by its evidence (union of answered components)')
        # A duplicate group names questions the judgment reviewed for this goal (its evidence rows), whether or not
        # they answer a whole component (docs/changes/2026-11-11-place-by-evidence).
        asking = {e['question_id'] for e in row['evidence']}
        seen = set()
        for g in row['duplicates']:
            require(set(g['question_ids']) <= asking, 'v4 coverage: a duplicate group names a question that does not answer this goal')
            require(not seen & set(g['question_ids']), 'v4 coverage: a question is in two duplicate groups')
            seen |= set(g['question_ids'])
    require(any(r['status'] != 'unknown' for r in value['rows']), v3.UNPERFORMED_COVERAGE)
    return value


def off_goal(bank, coverage_rows, placement='evidence'):
    """Questions no goal can take: no evidence row of a judged goal names a tested relation for them.

    review-relations/1 (2026-11-11-place-by-review): the item review places by relation after this step, so only a
    question the coverage judgment never looked at for any goal is off the map here; one it judged without a relation
    (part of a bundled goal, the reverse direction, an inference) waits for its review instead of being turned into a
    new goal or dropped as out of scope before anyone reviewed it.

    The same rule the assembly places by (`assessment_raw` claims the tested relations of evidence rows), so a
    question is either placed or sent to the supplement stage for a new point and goal. Before
    2026-11-11-place-by-evidence the supplement took only questions with no evidence row at all; in the 261102_02
    /4 trial 10 questions had rows without relations and fell between the two."""
    placeable = {e['question_id'] for r in coverage_rows if r['status'] != 'unknown' for e in r['evidence']
                 if e['tested_relation_ids'] or placement in REVIEW_RULES}
    return [q['question_id'] for q in bank['questions'] if q['question_id'] not in placeable]


def covering(row):
    """Questions that ask some component of the goal as an answer."""
    if row['status'] == 'unknown':
        return []
    return [e['question_id'] for e in row['evidence'] if answered(e)]


def missing_components(row, goal):
    """Components no question answers: what an add stage fills (R5)."""
    union = set().union(*(answered(e) for e in row['evidence'])) if row['evidence'] else set()
    return [c['component_id'] for c in goal['components'] if c['component_id'] not in union]


def add_input(brief, bank, gaps, allowed_ids, rows=None):
    """C3 for /4: each gap goal carries only its unasked components (gaps: direction_id -> component ids).
    A visual goal whose components are all asked but not through an image keeps its components.

    `rows` (goal-duplicates/1): the coverage rows by direction. Each goal then also carries `asked`: the questions
    judged for it so far and what the judgment said of the components still missing, so the author sees that a
    question already asks this goal and writes only what it leaves out (261111_02: P001, Q002 and Q068 are the same
    question, written three times for one goal whose only gap was a caveat)."""
    value = v3.add_input(brief, bank, list(gaps), allowed_ids)
    for goal in value['goals']:
        keep = set(gaps[goal['direction_id']])
        if keep:
            goal['components'] = [c for c in goal['components'] if c['component_id'] in keep]
        goal['missing_component_ids'] = sorted(keep)
        if rows is not None:
            goal['asked'] = [{'question_id': e['question_id'],
                              'components': [{k: p[k] for k in ('component_id', 'location', 'reason')}
                                             for p in e['components'] if p['component_id'] in keep]}
                             for e in rows[goal['direction_id']]['evidence']]
    return value


def not_ready(brief, coverage_rows, reviews):
    """Goals not fully asked yet, with the reason (reported; never removes a task)."""
    rows = index_by(coverage_rows, 'direction_id')
    verdict = {r['question_id']: r['verdict'] for r in reviews}
    out = []
    for t in brief['targets']:
        for d in t['directions']:
            row = rows.get(d['direction_id'])
            qids = covering(row) if row else []
            if row is None or row['status'] == 'unknown':
                out.append({'direction_id': d['direction_id'], 'reason': 'coverage-unknown'})
            elif not qids:
                out.append({'direction_id': d['direction_id'], 'reason': 'no-question'})
            elif row['status'] != 'covered':
                out.append({'direction_id': d['direction_id'], 'reason': 'visual' if not missing_components(row, d) else 'partial'})
            elif all(verdict.get(q) == 'wrong' for q in qids):
                out.append({'direction_id': d['direction_id'], 'reason': 'question-defect'})
    return out


# ---------------------------------------------------------------- assessment and compile
# How a question is placed on a goal. 'evidence' is the rule since 2026-11-11-place-by-evidence; 'answered' is the
# assembly /4 results were made and published with before it (runner 3b17af44 and earlier). Both stay valid so a
# published result can still be re-imported (docs/changes/2026-11-11-v4-legacy-placement).
PLACEMENTS = ('evidence', 'answered', 'review', 'review-coverage', 'serve')
REVIEW_RULES = ('review', 'review-coverage', 'serve')
COVERAGE_RULES = ('review-coverage', 'serve')      # B: the coverage judgment places what the review ties to nothing
COVERAGE_FALLBACK = 'v4 coverage judgment (fallback)'
COVERAGE_GOAL = 'v4 coverage judgment (goal)'            # serve: the goal it answers most components of
COVERAGE_CANDIDATE = 'v4 coverage judgment (candidate)'  # serve: a goal it was judged for and answers nothing of
UNCHECKED = '; map check not supported'                # serve: the claim stands on a relation the map check doubted
_FALLBACK_REASON = {'coverage': COVERAGE_FALLBACK, 'goal': COVERAGE_GOAL, 'candidate': COVERAGE_CANDIDATE}
FALLBACK_BY = {COVERAGE_FALLBACK: 'relation', COVERAGE_GOAL: 'goal', COVERAGE_CANDIDATE: 'candidate',
               COVERAGE_GOAL + UNCHECKED: 'goal', COVERAGE_CANDIDATE + UNCHECKED: 'candidate'}
RELATION_SHARED = 4       # A: goals sharing one content-relation set (0 in the 33 other v4 runs of 2026-11-14)
RELATION_DEFECT_LIMIT = 0.10   # A: stop when more goals than this stay defective after the brief fix (261105_03: 0.54)
# 'review' (review-relations/1): a question claims the relations its item review names, for every goal that has them.


def assessment_raw(brief, bank, coverage_rows, map_check, reviews, context, summary, placement='evidence'):
    """source-assessment/2 from the /4 judgments. A question claims the tested relations its evidence row names
    for every goal the coverage judgment reviewed it against, whether or not it answers a whole component: placing a
    question follows the evidence, completeness (`full`) follows the answered components
    (docs/changes/2026-11-11-place-by-evidence). Nothing is filled in.

    placement='answered' rebuilds the older assembly, where a question claimed a goal only where it answered one of
    its components (R5). Only the checks use it, for results made before the change."""
    require(placement in PLACEMENTS, 'v4 assembly: unknown placement rule')
    dirs = v3._directions(brief)
    parts = {}
    rows = index_by(coverage_rows, 'direction_id')
    require(set(rows) == set(dirs), 'v4 assembly: every goal needs a coverage judgment')
    qs = {q['question_id'] for q in bank['questions']}
    reviews = index_by(reviews, 'question_id')
    require(set(reviews) == qs, 'v4 assembly: every question needs an item review')
    v3.check_map(map_check, brief)
    v2.validate_context(context)
    scope = {r['direction_id']: r for r in map_check['direction_checks']}
    claims, evidence, unchecked = {}, [], set()
    for did, row in rows.items():
        if row['status'] == 'unknown':
            continue
        for e in row['evidence']:
            require(e['question_id'] in qs, 'v4 assembly: coverage names a missing question')
            evidence.append({k: copy.deepcopy(e[k]) for k in ('question_id', 'components', 'visual_verdict', 'reason')} | {'direction_id': did})
            if placement == 'evidence' or placement == 'answered' and answered(e):
                for rid in e['tested_relation_ids']:
                    claims.setdefault((e['question_id'], rid), set()).add(did)
    if placement in REVIEW_RULES:
        # Placement follows the item review's relations, independent of the goal coverage judgment (R2).
        for qid, r in reviews.items():
            require('relations' in r, f'v4 assembly: {qid} item review names no map relations')
            for claim in r['relations']:
                goals = {did for did, (_, d) in dirs.items() if claim['relation_id'] in d['relation_ids']}
                if goals:
                    claims[(qid, claim['relation_id'])] = goals
                    parts[(qid, claim['relation_id'])] = claim['part']
    if placement in COVERAGE_RULES:
        # B: a question its item review ties to no goal claims the relations its coverage evidence names on the goals
        # where it answers some component. Both are recorded judgments; nothing is inferred from the goal itself.
        tied = {qid for qid, _ in claims}
        for did, row in rows.items():
            if row['status'] == 'unknown':
                continue
            for e in row['evidence']:
                qid = e['question_id']
                if qid in tied or not answered(e):
                    continue
                for rid in e['tested_relation_ids']:
                    if rid in dirs[did][1]['relation_ids']:
                        claims.setdefault((qid, rid), set()).add(did)
                        parts[(qid, rid)] = 'coverage'
    if placement == 'serve':
        # A question no supported relation ties to a goal yet takes one judged goal that has a supported relation.
        supported = {r['relation_id'] for r in map_check['relation_checks'] if r['status'] == 'supported'}
        tied = {qid for (qid, rid), ds in claims.items() if ds and rid in supported}
        order = {did: i for i, did in enumerate(dirs)}
        best = {}
        for did, row in rows.items():
            usable = [rid for rid in dirs[did][1]['relation_ids'] if rid in supported]
            if row['status'] == 'unknown' or not usable:
                continue
            for e in row['evidence']:
                qid = e['question_id']
                if qid in tied:
                    continue
                key = (-len(answered(e)), order[did])
                if qid not in best or key < best[qid][0]:
                    best[qid] = (key, did, usable)
        for qid, (key, did, usable) in best.items():
            for rid in usable:
                claims[(qid, rid)] = {did}
                parts[(qid, rid)] = 'goal' if key[0] else 'candidate'
        # Still untied: the relations its review names stand although the map check did not support them; else the
        # judged goal's own relations do. A reviewed relation needs evidence (learning_links), so one without is left.
        evidenced = {r['relation_id'] for r in brief['relations'] if r['evidence']}
        tied |= set(best)
        named = {qid for (qid, rid), ds in claims.items() if ds and rid in evidenced} - tied
        for (qid, rid), ds in claims.items():
            if qid in named and ds and rid in evidenced:
                unchecked.add((qid, rid))
        best = {}
        for did, row in rows.items():
            usable = [rid for rid in dirs[did][1]['relation_ids'] if rid in evidenced]
            if row['status'] == 'unknown' or not usable:
                continue
            for e in row['evidence']:
                qid = e['question_id']
                if qid in tied or qid in named:
                    continue
                key = (-len(answered(e)), order[did])
                if qid not in best or key < best[qid][0]:
                    best[qid] = (key, did, usable)
        for qid, (key, did, usable) in best.items():
            for rid in usable:
                claims[(qid, rid)] = {did}
                parts[(qid, rid)] = 'goal' if key[0] else 'candidate'
                unchecked.add((qid, rid))
    question_reviews = []
    for q in bank['questions']:
        qid = q['question_id']
        r = reviews[qid]
        relations = [{'relation_id': rid, 'role': 'tested', 'direction_ids': sorted(ds),
                      'reason': (_FALLBACK_REASON.get(parts[(cq, rid)]) or f'v4 item review ({parts[(cq, rid)]})')
                      + (UNCHECKED if (cq, rid) in unchecked else '')
                      if placement in REVIEW_RULES else 'v4 coverage judgment'}
                     for (cq, rid), ds in sorted(claims.items()) if cq == qid]
        question_reviews.append({'question_id': qid, 'verdict': r['verdict'], 'note': r['note'] or 'v4 문항 검토: 지적 없음',
                                 'suggested_answer': r['suggested_answer'], 'relations': relations})
    issues = []

    def issue(kind, text, question_ids, direction_ids):
        issues.append({'issue_id': f'I{len(issues) + 1:03d}', 'kind': kind, 'text': text,
                       'question_ids': question_ids, 'direction_ids': direction_ids})
    for row in map_check['issues']:
        issue('map_fix', row['text'], [], list(row['direction_ids']))
    for qid, r in reviews.items():
        if v3.needs_fix(r):
            issue('question_fix', r['note'] or r['fix'] or 'v4 item review', [qid], [])
    for did, row in rows.items():
        if row['status'] == 'missing' and dirs[did][1]['requirement'] == 'required':
            issue('required_gap', row['reason'], [], [did])
    value = {
        'schema_version': v2.VERSION, 'summary': summary, 'question_reviews': question_reviews,
        'direction_checks': [{'direction_id': did, 'status': 'unknown' if rows[did]['status'] == 'unknown' else 'reviewed',
                              'reason': rows[did]['reason'], 'scope_status': scope[did]['scope_status']} for did in dirs],
        'direction_evidence': evidence,
        'relation_checks': copy.deepcopy(map_check['relation_checks']),
        'target_checks': copy.deepcopy(map_check['target_checks']),
        'prerequisite_checks': [{'question_id': qid, **copy.deepcopy(p)} for qid, r in reviews.items() for p in r['prerequisite_checks']],
        'issues': issues,
        'clinical_context_status': context['clinical_context_status'],
        'clinical_context_reason': context['clinical_context_reason'],
        'design_checks': [{'question_id': qid, 'verdict': r['design'], 'reason': r['note'] or 'v4 item review'} for qid, r in reviews.items()],
    }
    if not recall.enabled(brief):
        value.pop('design_checks')
    validate_shape(value, v2.SOURCE, 'v4 assembly: source-assessment/2')
    return value


def compile_assessment(brief, bank, raw, placement='evidence'):
    """The /2 compile with the /4 acceptance: a question tests a goal where it answers one of its
    components and its relation is supported. Visual, target, scope, prerequisite and clinical-context
    judgments stay in the audit notes and do not decide (R7).

    placement='answered' compiles as before 2026-11-11-place-by-evidence: a question tests a (unit) goal only where it
    answers one of its components. It belongs with an assessment gathered by the same rule (see PLACEMENTS)."""
    require(placement in PLACEMENTS, 'assessment4: unknown placement rule')
    v2.validate_brief(brief)
    require(raw == v2.envelope(brief, bank, raw.get('assessment')), 'assessment4: input revision mismatch')
    validate_shape(raw['assessment'], v2.SOURCE, 'assessment4')
    v2.require_judgment(raw['assessment'])
    if not recall.enabled(brief):
        return _compile(brief, bank, raw, placement)
    projected, proof, groups = recall.project_assessment(brief, bank, raw)
    answered_units = _answered_units(proof, groups) if placement in REVIEW_RULES else None
    audit = _compile(projected, bank, proof, placement)
    audit['assessment'] = copy.deepcopy(raw)
    audit['goal_coverage'] = recall.summarize(groups, audit, answered_units)
    return audit


def _answered_units(proof, groups):
    """R5 (review rule): a claim on a goal split into recall units keeps the units the question answers a component
    of; only when it answers none of that goal's units does it keep them all. Returns the answered (question, unit)
    pairs, which alone count as confirmed. `proof` is the projected assessment and is narrowed in place."""
    a = proof['assessment']
    answered_units = {(e['question_id'], e['direction_id']) for e in a['direction_evidence'] if answered(e)}
    parent = {u: g['direction_id'] for g in groups for u in g['unit_direction_ids']}
    # The units a question answers, per goal: taken over all its claims, so a unit another relation reaches is still
    # dropped when the question answers a different unit of that goal (review 2026-11-11).
    by_goal = {}
    for qid, unit in answered_units:
        by_goal.setdefault((qid, parent.get(unit, unit)), set()).add(unit)
    for row in a['question_reviews']:
        qid = row['question_id']
        for claim in row['relations']:
            claim['direction_ids'] = [d for d in claim['direction_ids']
                                      if not by_goal.get((qid, parent.get(d, d))) or d in by_goal[(qid, parent.get(d, d))]]
    return answered_units


def _compile(brief, bank, raw, placement):
    """v2._compile_assessment with the /4 acceptance predicate (kept apart so /2 and /3 stay byte-identical)."""
    from .source_assessment import compile_source_assessment as compile1
    v2.validate_brief(brief)
    v2.validate_images(bank, brief['sources'])
    require(type(raw) is dict and set(raw) == {'briefHash', 'bankHash', 'assessment'}, 'assessment4: malformed input envelope')
    a = raw['assessment']
    dirs = {d['direction_id']: (t, d) for t in brief['targets'] for d in t['directions']}
    qs = index_by(bank['questions'], 'question_id')
    rels = index_by(a['relation_checks'], 'relation_id')
    targets = index_by(a['target_checks'], 'target_id')
    question_reviews = index_by(a['question_reviews'], 'question_id')
    require(set(question_reviews) == set(qs), 'assessment4: every question needs one review')
    direction_checks = index_by(a['direction_checks'], 'direction_id')
    require(set(direction_checks) == set(dirs), 'assessment4: missing direction checks')
    require(set(rels) == {r['relation_id'] for r in brief['relations']}, 'assessment4: missing relation checks')
    require(set(targets) == {t['target_id'] for t in brief['targets']}, 'assessment4: missing target checks')
    pres = {(q['question_id'], p) for q in bank['questions'] for p in q.get('prerequisites', [])}
    pre_checks = {(r['question_id'], r['prerequisite_id']): r for r in a['prerequisite_checks']}
    require(len(pre_checks) == len(a['prerequisite_checks']) and set(pre_checks) == pres, 'assessment4: every prerequisite needs one check')
    evid, asks = {}, set()
    for row in a['direction_evidence']:
        key = (row['question_id'], row['direction_id'])
        require(key not in evid, 'assessment4: duplicate evidence')
        qid, did = key
        require(qid in qs and did in dirs, 'assessment4: unknown evidence reference')
        _, d = dirs[did]
        parts = index_by(row['components'], 'component_id')
        require(set(parts) == {c['component_id'] for c in d['components']}, 'assessment4: each component needs explicit evidence')
        for part in parts.values():
            ix = part['answer_unit_indices']
            # The coverage judge reads the shown front (v3._front): an inline cloze counts one unit per blank there, which can be
            # more than the stored answer_units (a table row of two blanks stored as one). Count what the judge was shown.
            require(len(ix) == len(set(ix)) and all(i < len(v3.normalize_cloze(qs[qid])['answer_units']) for i in ix), 'assessment4: nonexistent answer unit')
            require(bool(ix) == (part['location'] == 'answer'), 'assessment4: only actual answer units are recalled evidence')
        # Placement follows the evidence row (2026-11-11-place-by-evidence), not the answered parts; the older
        # rule kept only the rows that answer some component (a unit of a recall goal included).
        if placement == 'evidence' or placement == 'answered' and any(p['location'] == 'answer' for p in parts.values()):
            asks.add(key)
        evid[key] = row
    if placement in REVIEW_RULES:
        # The review rule places by the claims themselves; coverage evidence rows only report completeness.
        asks = {(row['question_id'], did) for row in a['question_reviews'] for claim in row['relations']
                if claim['role'] == 'tested' for did in claim['direction_ids'] if did in dirs}
    for row in a['issues']:
        require(set(row['question_ids']) <= set(qs) and set(row['direction_ids']) <= set(dirs), 'assessment4: issue references missing objects')
        if row['kind'] == 'required_gap':
            require(row['direction_ids'] and all(dirs[d][1]['requirement'] == 'required' for d in row['direction_ids']),
                    'assessment4: required gaps must reference required directions; unmapped goals need map_fix')
    index_by(a['issues'], 'issue_id')
    projected = v2.legacy_brief(brief)
    # serve: a relation some question stands on although the map check did not support it (see REVIEW_PLACEMENT3)
    stood_on = {claim['relation_id'] for row in a['question_reviews'] for claim in row['relations']
                if placement == 'serve' and claim['reason'].endswith(UNCHECKED)}
    for r in projected['relations']:
        r['review_status'] = ('reviewed' if rels[r['relation_id']]['status'] == 'supported' or r['relation_id'] in stood_on
                              else 'unreviewed')
    # A prerequisite edge stands only on a relation the map check supported, as the task order keeps it (assemble).
    # normalize may propose one on an unreviewed relation; one left unconfirmed is not an order the review adopted
    # (docs/changes/2026-11-19-v4-unreviewed-prereq: 261109_02 stopped here after every stage had completed).
    projected['prerequisites'] = [e for e in projected['prerequisites'] if rels[e['relation_id']]['status'] == 'supported']
    rows = copy.deepcopy(a['question_reviews'])
    for row in rows:
        qid, kept = row['question_id'], []
        for claim in row['relations']:
            if claim['role'] == 'tested':
                if rels[claim['relation_id']]['status'] != 'supported' and not (
                        placement == 'serve' and claim['reason'].endswith(UNCHECKED)):
                    continue                     # learning_links: an unreviewed relation cannot be tested
                # serve: a remark on the answer or the design does not take the question off its goal
                claim['direction_ids'] = [d for d in claim['direction_ids']
                                          if (qid, d) in asks and (placement == 'serve' or row['verdict'] == 'ok')]
            kept.append(claim)
        row['relations'] = kept
    projected_checks = [{'direction_id': c['direction_id'], 'status': c['status'], 'reason': c['reason']} for c in a['direction_checks']]
    old = {'schema_version': 'source-assessment/1', 'summary': a['summary'], 'question_reviews': rows,
           'direction_checks': projected_checks, 'input_issues': list(dict.fromkeys(i['text'] for i in a['issues']))}
    audit = compile1(projected, bank, v2.envelope(projected, bank, old))
    audit['review']['schema_version'] = 'learning-links/2'
    audit['review']['targets'] = copy.deepcopy(brief['targets'])
    audit['review']['provenance']['method'] = POLICY + '; ' + v2.VERSION + '; deterministic reference adapter; ' + brief['provenance']['method']
    labels = {'provided': '발문에서 제공', 'explanation': '해설에만 있음', 'missing': '직접 회상 없음', 'unknown': '판단 보류'}
    for coverage in audit['review']['coverage']:
        relevant = set(coverage['confirmed_direction_ids'] + coverage['partial_direction_ids'] + coverage['missing_direction_ids']
                       + coverage['unknown_direction_ids'])
        notes = []
        for row in a['direction_evidence']:
            if row['direction_id'] not in relevant:
                continue
            if row['visual_verdict'] in ('doubt', 'wrong'):
                notes.append(row['direction_id'] + ': 그림 확인 필요 · ' + row['reason'])
        for did in sorted(relevant):
            if direction_checks[did]['scope_status'] != 'consistent':
                notes.append(did + ': ' + direction_checks[did]['reason'])
            target = dirs[did][0]
            if targets[target['target_id']]['status'] != 'consistent':
                notes.append(did + ': ' + targets[target['target_id']]['reason'])
        if notes:
            coverage['reason'] += '; ' + '; '.join(dict.fromkeys(notes))
    audit.update(schema_version='source-audit/2', assessment=copy.deepcopy(raw))
    return audit


def validate_audit(brief, bank, audit):
    """The audit is the compile of its raw judgments by the current placement rule or the one before it; which
    rule pairs with which assembly is checked by the result check (_judgments4)."""
    require(any(v2.equivalent_audit(audit, compile_assessment(brief, bank, audit['assessment'], p)) for p in PLACEMENTS),
            'audit4: derived result differs from raw judgments')
    return audit


# ---------------------------------------------------------------- tasks (R6, R7)
def merged_duplicates(coverage_rows, bank, verdict, placeable=None, held=frozenset(), clean=None):
    """One task per true-duplicate group. The kept member is an ok, placeable question: one already kept for
    another group if the group has one (a keeper is never merged away), else the highest importance, then
    bank order. The others stay in the bank and are recorded (question_id, kept, direction_id, reason).

    `held` (presuppose-only/1: the questions the published revision has tasks of) are never merged away, and one of
    them is the keeper of a group no earlier group has decided. A goal added to a published revision is judged for
    duplicates like any other, and its judgment may name two published questions, or a published and an added one;
    merging the published one away would end its learning history, so the run was refused instead.
    2026-11-17 job 655 / 261105_03: the new goal DQ017 named published Q025 and Q075 duplicates and Q075 lost its task.

    `clean` (serve): the questions without a review remark. Every question can be a task there, so a group keeps a
    clean member before one served with a remark."""
    order = {q['question_id']: i for i, q in enumerate(bank['questions'])}
    importance = {q['question_id']: q['importance'] for q in bank['questions']}
    merged, keepers = {}, set()
    for row in coverage_rows:
        if row['status'] == 'unknown':
            continue
        for g in row.get('duplicates', []):
            ok = [q for q in g['question_ids'] if q in order and q not in merged and verdict.get(q) == 'ok'
                  and (placeable is None or q in placeable)]
            if len(ok) < 2:
                continue
            kept = [q for q in ok if q in keepers] or [q for q in ok if q in held]
            keep = min(kept or ok, key=lambda q: (clean is not None and q not in clean, -importance[q], order[q]))
            keepers.add(keep)
            for q in ok:
                if q != keep and q not in keepers and q not in held:
                    merged[q] = {'question_id': q, 'kept': keep, 'direction_id': row['direction_id'], 'reason': g['reason']}
    return [merged[q] for q in sorted(merged, key=order.get)]


def unit_parents(brief):
    """Recall-unit direction id -> its parent direction id (identity without recall units)."""
    if not recall.enabled(brief):
        return {d['direction_id']: d['direction_id'] for t in brief['targets'] for d in t['directions']}
    _, groups = recall.project_brief(brief)
    return {u: g['direction_id'] for g in groups for u in g['unit_direction_ids']}


def place(brief, review, raw, parents=None, placement='evidence', prefer=frozenset()):
    """The direction of each mapped question: most components answered there, then map order.
    `parents`: recall-unit id -> the parent id the raw evidence uses (identity without recall units).
    Review rule: a goal the question recalls a relation of whole comes before one it recalls only part of.
    `prefer` (presuppose/1): (question, goal) pairs where the question asks an existence goal whole; that goal first."""
    order = {d['direction_id']: i for i, d in enumerate(d for t in brief['targets'] for d in t['directions'])}
    count = {(e['question_id'], e['direction_id']): len(answered(e)) for e in raw['direction_evidence']}
    whole = {(r['question_id'], c['relation_id']) for r in raw['question_reviews'] for c in r['relations']
             if placement in REVIEW_RULES and c['reason'].startswith('v4 item review (whole)')}
    parents = parents or {}
    best = {}
    for m in review['mappings']:
        if not m['tested_relation_ids']:
            continue
        first = 0 if placement not in REVIEW_RULES or any((m['question_id'], rid) in whole for rid in m['tested_relation_ids']) else 1
        parent = parents.get(m['direction_id'], m['direction_id'])
        key = (0 if (m['question_id'], parent) in prefer else 1, first, -count.get((m['question_id'], parent), 0), order[m['direction_id']])
        if m['question_id'] not in best or key < best[m['question_id']][0]:
            best[m['question_id']] = (key, m['direction_id'])
    return {q: did for q, (_, did) in best.items()}


def last_resort(brief, bank, review, audit, coverage_rows, parents, where, gone):
    """serve: a place for every question the compile left without one, so that none is off the learner's screen for a
    reason of the map (a claim lost when its goal was split into recall units, a question judged for no goal).

    In order: a unit of a goal its claims name, of a goal the coverage judgment looked at it for, a goal of the
    targets of its own exam points; else the goal of the nearest placed question before it in the bank (the bank
    follows the slides), else of the first placed one. The mapping is added to the review as recorded
    (`reason`) and leaves every goal's coverage as compiled: on a goal already asked whole it tests that goal's
    relations, on one asked in part the relations already tested there, and a goal not asked at all is not taken.
    Returns (review, where, [{question_id, direction_id, by}]); `brief` is the projected one (recall units)."""
    left = [q['question_id'] for q in bank['questions'] if q['question_id'] not in where and q['question_id'] not in gone]
    if not left or not where:
        return review, where, []
    from studyez_contracts.learning_links.validate import question_hash
    review, where = copy.deepcopy(review), dict(where)
    dirs = {d['direction_id']: (t['target_id'], d) for t in brief['targets'] for d in t['directions']}
    units, of_target = {}, {}
    for did, (tid, _) in dirs.items():
        units.setdefault(parents.get(did, did), []).append(did)
        of_target.setdefault(tid, []).append(did)

    whole = {did for c in review['coverage'] for did in c['confirmed_direction_ids']}
    part = {did for c in review['coverage'] for did in c['partial_direction_ids']}
    asked = {}
    for m in review['mappings']:
        asked.setdefault(m['direction_id'], []).extend(r for r in m['tested_relation_ids'] if r not in asked.get(m['direction_id'], []))

    def usable(did):
        if did in whole:
            return list(dirs[did][1]['relation_ids'])
        return [rid for rid in dirs[did][1]['relation_ids'] if rid in asked.get(did, [])] if did in part else []
    claimed = {r['question_id']: [d for c in r['relations'] for d in c['direction_ids']]
               for r in audit['assessment']['assessment']['question_reviews']}
    judged = {}
    for row in coverage_rows:
        if row['status'] != 'unknown':
            for e in row['evidence']:
                judged.setdefault(e['question_id'], []).append(row['direction_id'])
    by_point = {pt['point_id']: pt['target_ids'] for pt in brief['points']}
    tested = {(m['question_id'], m['direction_id']): m['tested_relation_ids'] for m in review['mappings']}
    first = next(q['question_id'] for q in bank['questions'] if q['question_id'] in where)
    out, previous = [], None
    for q in bank['questions']:
        qid = q['question_id']
        if qid in where:
            previous = qid
        if qid not in left:
            continue
        options = ([('claim', u) for g in claimed.get(qid, []) for u in units.get(g, [])]
                   + [('coverage', u) for g in judged.get(qid, []) for u in units.get(g, [])]
                   + [('point', d) for pid in q.get('point_ids', []) for t in by_point.get(pid, []) for d in of_target.get(t, [])])
        pick = next(((by, did, usable(did)) for by, did in options if usable(did)), None)
        if pick is None:
            near = previous or first
            pick = ('neighbor', where[near], list(tested[(near, where[near])]))
        by, did, rids = pick
        review['mappings'].append({'question_id': qid, 'question_sha256': question_hash(q, bank), 'target_id': dirs[did][0],
                                   'direction_id': did, 'tested_relation_ids': rids, 'provided_relation_ids': [],
                                   'explanation_relation_ids': [], 'reason': f'{REVIEW_PLACEMENT3}: last resort ({by})'})
        tested[(qid, did)] = rids
        where[qid] = did
        previous = qid
        out.append({'question_id': qid, 'direction_id': did, 'by': by})
    return review, where, out


def keep_published(where, settled_places):
    """The placement with every published question back on the goal it was published on.

    Adding goals to a published revision gives the placement rule new candidates: a question whose review names one
    relation `whole` and another `part` goes to the goal of the `whole` one, and a new goal may be the first to use
    that relation. The question then moves, and a moved question cannot carry its learning history — `carry_links`
    matches (direction, fingerprint) — so presuppose-only/1 refuses the whole lecture rather than resetting it.
    2026-11-16 job 646 / 261102_02: Q070 moved D061 → DQ011 with its content unchanged, and the run was refused;
    replaying that run with this pin finished (과제 145 → 183).

    Only questions the placement still holds are pinned: one dropped as a duplicate stays dropped."""
    if not settled_places:
        return where
    return {q: settled_places.get(q, did) for q, did in where.items()}


def make_document(brief, bank, audit, coverage_rows, *, revision, title, exam_date, snapshot=None, importance=None,
                  placement='evidence', presuppositions=None, discriminations=None, settled=(), settled_places=None):
    """roots/1 document of a /4 run and its placement record {mergedDuplicates, unplacedQuestions}.

    `snapshot`/`importance` as in /2 (container concepts, question-basis importance). `presuppositions` (presuppose/1
    records) add the study-order prerequisites of existence goals (docs/changes/2026-11-15-tree-edge-goals), and
    `discriminations` (discriminate/1 records) those of reverse goals, each after the forward question's goal
    (docs/changes/2026-11-16-reverse-discriminating). `settled_places` (question_id → direction_id) pins the
    questions a published revision already placed, so new goals cannot move them away from their learning history,
    and keeps them from being merged away as duplicates (`merged_duplicates` `held`)."""
    validate_audit(brief, bank, audit)
    # `settled`: questions whose placement stays as published (presuppose-only/1 keeps each published task on its goal,
    # so its learning history carries over); only the others may be drawn to an existence goal they ask whole.
    prefer = ({(q, d) for q, d in pre.whole_answers(coverage_rows, brief, presuppositions) if q not in set(settled)}
              if presuppositions else frozenset())
    parents = unit_parents(brief)
    if recall.enabled(brief):
        brief = recall.project_brief(brief)[0]
    review = audit['review']
    verdict = {r['question_id']: r['verdict'] for r in audit['question_checks']['reviews']}
    clean = None
    if placement == 'serve':
        clean = {q for q, v in verdict.items() if v == 'ok'}
        verdict = dict.fromkeys(verdict, 'ok')   # every question is a task; the remarks are recorded below
    where = keep_published(place(brief, review, audit['assessment']['assessment'], parents, placement, prefer),
                           settled_places)
    weighed = snapshot if snapshot is not None else bank
    # A published task is not merged away either: the same pin, for the duplicate judgments of the new goals.
    held = frozenset(settled_places or ())
    if placement == 'serve':
        # a question another one names as its prerequisite is not merged away (its dependant would lose its task)
        held |= {p for q in bank['questions'] for p in q.get('prerequisites', [])}
    merged = merged_duplicates(coverage_rows, weighed, verdict, set(where), held=held, clean=clean)
    gone = {m['question_id'] for m in merged}
    resorted = []
    if placement == 'serve':
        review, where, resorted = last_resort(brief, bank, review, audit, coverage_rows, parents, where, gone)
    candidates, unplaced = [], []
    for q in bank['questions']:
        qid = q['question_id']
        if verdict[qid] != 'ok' or qid in gone:
            continue
        if qid not in where:
            unplaced.append({'question_id': qid, 'reason': 'no-relation: 문항 검토가 이 문항이 묻는 지도 관계를 적지 않았다'
                             if placement in REVIEW_RULES else 'no-goal: 어느 목표의 component도 답으로 묻지 않거나 그 관계가 검토되지 않았다'})
            continue
        candidates.append({'task_id': 'task-' + document_hash([qid, where[qid]])[:24], 'question_id': qid, 'direction_id': where[qid]})
    order = v2.graph_order(bank)
    qs = {q['question_id']: q for q in bank['questions']}
    owners = {d['direction_id']: t['target_id'] for t in brief['targets'] for d in t['directions']}
    reviewed_relations = {r['relation_id'] for r in review['relations'] if r['review_status'] == 'reviewed'}
    if placement == 'serve':
        # no study order is taken from a relation the map check did not support
        checks = audit['assessment']['assessment']['relation_checks']
        reviewed_relations -= {r['relation_id'] for r in checks if r['status'] != 'supported'}
    while True:
        prepared = {t['question_id'] for t in candidates}
        kept = [t for t in candidates if set(qs[t['question_id']].get('prerequisites', [])) <= prepared]
        if kept == candidates:
            break
        for t in candidates:
            if t not in kept:
                unplaced.append({'question_id': t['question_id'], 'reason': 'dependency: 선행 문항이 과제가 아니다'})
        candidates = kept
    prepared_targets = {owners[t['direction_id']] for t in candidates}
    edges = [e for e in brief['prerequisites'] if e['relation_id'] in reviewed_relations and e['before_target'] in prepared_targets]
    # The new target edges may not cross a question prerequisite the other way (presuppose.closes_task_cycle).
    question_deps = {t['question_id']: list(qs[t['question_id']].get('prerequisites', [])) for t in candidates}
    if presuppositions:
        extra_relations, extra_edges = pre.order_edges(brief, candidates, presuppositions, review['relations'], edges,
                                                       question_deps)
        if extra_edges:
            review = {**review, 'relations': [*review['relations'], *extra_relations]}
            edges = [*edges, *extra_edges]
    if discriminations:
        # After the existence edges: a reverse goal waits for the forward question's goal, which may itself wait for
        # an existence goal. The cycle guard reads the edges already made, so the order of these two blocks is fixed.
        extra_relations, extra_edges = dis.order_edges(brief, candidates, discriminations, review['relations'], edges,
                                                       question_deps)
        if extra_edges:
            review = {**review, 'relations': [*review['relations'], *extra_relations]}
            edges = [*edges, *extra_edges]
    candidates.sort(key=lambda t: order.index(t['question_id']))
    doc = {'schema_version': 'roots/1', 'generation_policy': POLICY, 'revision': revision, 'title': title,
           'review': review, 'bank_snapshot': bank, 'bank_source': 'standalone', 'bank_build_id': None,
           'adopted_target_ids': [t['target_id'] for t in brief['targets']], 'tasks': candidates, 'exam_date': exam_date,
           'equivalences': [], 'prerequisites': edges}
    doc['tasks'] = [{k: t[k] for k in ('task_id', 'question_id', 'direction_id')}
                    for t in v2.order_plan(doc, candidates, {t['task_id'] for t in candidates}, set())]
    if snapshot is not None:
        strip = lambda rows: [{k: v for k, v in q.items() if k not in ('tier', 'importance')} for q in rows]
        require(snapshot['questions'] == bank['questions'] or (importance is not None and strip(snapshot['questions']) == strip(bank['questions'])),
                'container projection changed questions')
        from studyez_contracts.learning_links.validate import question_hash
        review = copy.deepcopy(review)
        qmap = {q['question_id']: q for q in snapshot['questions']}
        review['bank_sha256'] = document_hash(snapshot)
        for m in review['mappings']:
            m['question_sha256'] = question_hash(qmap[m['question_id']], snapshot)
        doc.update(review=review, bank_snapshot=snapshot)
    if importance is not None:
        review = copy.deepcopy(doc['review'])
        for t in review['targets']:
            if t['target_id'] in importance:
                t['importance'] = copy.deepcopy(importance[t['target_id']])
        doc['review'] = review
    unplaced.sort(key=lambda r: order.index(r['question_id']))
    placed = {'mergedDuplicates': merged, 'unplacedQuestions': unplaced}
    if placement in COVERAGE_RULES:
        # B record: tasks placed by the coverage judgment because the item review named no relation for them.
        claims = {r['question_id']: r['relations'] for r in audit['assessment']['assessment']['question_reviews']}
        wanted = FALLBACK_BY if placement == 'serve' else (COVERAGE_FALLBACK,)
        placed['coverageFallback'] = [{'question_id': t['question_id'], 'direction_id': t['direction_id'],
                                       **({'by': FALLBACK_BY[claims[t['question_id']][0]['reason']]} if placement == 'serve' else {})}
                                      for t in doc['tasks']
                                      if claims[t['question_id']] and all(c['reason'] in wanted for c in claims[t['question_id']])]
    if placement == 'serve':
        placed['lastResortPlacements'] = [r for r in resorted if r['question_id'] in {t['question_id'] for t in doc['tasks']}]
        judged = audit['assessment']['assessment']
        doubted = {r['relation_id']: r['status'] for r in judged['relation_checks'] if r['status'] != 'supported'}
        stood = {r['question_id']: sorted(c['relation_id'] for c in r['relations'] if c['reason'].endswith(UNCHECKED))
                 for r in judged['question_reviews']}
        placed['uncheckedPlacements'] = [{'question_id': t['question_id'], 'direction_id': t['direction_id'],
                                          'relations': [{'relation_id': rid, 'map_check': doubted[rid]} for rid in stood[t['question_id']]]}
                                         for t in doc['tasks'] if stood[t['question_id']]]
        # Tasks the item review left a remark on: served with it (answer: shown to the learner; design: admin only).
        judged = audit['assessment']['assessment']
        answer = {r['question_id']: r['verdict'] for r in judged['question_reviews']}
        design = {r['question_id']: r['verdict'] for r in judged.get('design_checks', [])}
        placed['flagged'] = [{'question_id': t['question_id'], 'answer': answer[t['question_id']],
                              'design': design.get(t['question_id'], 'ok')} for t in doc['tasks']
                             if answer[t['question_id']] != 'ok' or design.get(t['question_id'], 'ok') != 'ok']
    return validate_document(doc), placed


def notebook_profile(packet, meta):
    """The lecture-level notebook profile stays with the exam points (R1); a /4 packet must carry it."""
    import json
    try:
        points = json.loads(packet.get('points') or 'null')
    except (TypeError, ValueError):
        points = None
    require(type(points) is dict and type(points.get('notebook_profile')) is dict, 'result4: the exam points carry no notebook profile')
    if meta['supplementPoints'] is not None:
        extended = meta['supplementPoints']
        require(extended['points'][:len(points['points'])] == points['points']
                and added_profile(points['notebook_profile'], extended['notebook_profile']),
                'result4: supplement changed the exam points')
        require(all(p.get('origin') in ('question', pre.ORIGIN, dis.ORIGIN, MARKED_ORIGIN) and 'importance_basis' not in p
                    for p in extended['points'][len(points['points']):]),
                'result4: unmarked supplement point or a point with importance')
        require('marked_pages' in extended['notebook_profile'] or not any(p.get('origin') == MARKED_ORIGIN for p in extended['points']),
                'result4: marked-page supplement points without marked pages')
        made = [p['point_id'] for p in extended['points'] if p.get('origin') == pre.ORIGIN]
        require(made == sorted({r['point_id'] for r in meta.get('presuppositions') or [] if r['point_id']}),
                'result4: presupposition points differ from the presupposition records')
        made = [p['point_id'] for p in extended['points'] if p.get('origin') == dis.ORIGIN]
        require(made == sorted({r['point_id'] for r in meta.get('discriminations') or [] if r['point_id']}),
                'result4: discrimination points differ from the discrimination records')
    else:
        require(not meta['supplement'] and not any(r['point_id'] for r in meta.get('presuppositions') or [])
                and not any(r['point_id'] for r in meta.get('discriminations') or []),
                'result4: supplement decisions without points')
    require(all('importance_basis' not in p for p in points['points']), 'result4: /4 exam points carry no importance (R1)')
    if meta['supplementPoints'] is not None:
        return meta['supplementPoints']['notebook_profile']
    return points['notebook_profile']


def added_profile(original, extended):
    """A supplement keeps the notebook profile, except that it may add the admin's marked pages to a profile that had
    none (2026-11-25-professor-marked-pages: filling a published lecture the professor marked pages of)."""
    if extended == original:
        return True
    rest = {k: v for k, v in extended.items() if k != 'marked_pages'}
    return ('marked_pages' not in original and rest == original
            and check_marked_pages(extended['marked_pages'])['instruction']['source'] == 'admin')


def assemble(brief, reviewed, audit, coverage_rows, basis, profile, *, revision, title, exam_date, placement='evidence',
             presuppositions=None, discriminations=None, settled=(), settled_places=None, item_reviews=None,
             evidence_source=None, answer_level=False, reasons_only=None, exam_floor=None):
    """Importance from the question basis, container concepts, then the /4 document (one function for the
    generator and the consumer, so both build the same thing).

    With marked pages (importance-basis/2) the questions answering them are at least Core.
    `answer_level` (answer-level/1, importance-basis/3): exam rows the item review found off level do not count,
    and a question asking a link is at least as important as the questions whose stems give that link.
    `reasons_only` (added-tier/1, importance-basis/4): the questions an add stage wrote; their clinical and structural
    rows do not count.
    `exam_floor` (exam-floor/1, importance-basis/5): {exam source: this year's professor's pages}; the ones of them on
    a point that cites such a page are at least Important."""
    pages = marked_pages(profile, exam_date)
    if pages:
        marked = set(marked_questions(brief, coverage_rows, pages, item_reviews, evidence_source))
        marked &= {q['question_id'] for q in reviewed['questions']}
    level = {'carries': carried_by(brief, reviewed, coverage_rows, presuppositions),
             'off_level': off_level_years(item_reviews, basis)} if answer_level else {}
    table = question_table(basis, profile, reviewed, sorted(marked) if pages else None, **level, reasons_only=reasons_only,
                           exam_floor=None if exam_floor is None else exam_floor_questions(brief, reviewed, reasons_only, exam_floor))
    snapshot, projection = v2.project_container_concepts(reviewed)
    snapshot, proof = project_importance(snapshot, table)
    doc, placed = make_document(brief, reviewed, audit, coverage_rows, revision=revision, title=title, exam_date=exam_date,
                                snapshot=snapshot, importance=target_importance(brief, audit['review'], reviewed, table),
                                placement=placement, presuppositions=presuppositions,
                                discriminations=discriminations, settled=settled, settled_places=settled_places)
    warnings = importance_warnings(table)
    if answer_level:
        # A trunk the carry raised but no goal took: the learner meets the questions standing on it without it
        # (2026-11-26 피부근염 2회: 「MSA 세 계열」 sat on a relation the map check called a conflict). Reported only.
        # A trunk merged into a duplicate that has a task is learned through that one (3회: Q001 → DM-Q001).
        tasked = {t['question_id'] for t in doc['tasks']}
        tasked |= {m['question_id'] for m in placed['mergedDuplicates'] if m['kept'] in tasked}
        warnings['carriedUnplaced'] = sorted(q for q in level['carries'] if q not in tasked)
    if pages:
        warnings['markedPages'] = marked_report(brief, coverage_rows, pages, table, item_reviews, evidence_source)
    elif (profile or {}).get('marked_pages'):
        warnings['markedPagesNotApplied'] = '이전 해 필기의 말씀이라 적용하지 않음 — 관리자 확인 필요(content/prompts/bank/markedPages.json)'
    return doc, placed, {'bankProjection': projection, 'importanceProjection': proof, 'importanceWarnings': warnings}


def _placement4(value, brief, reviewed, meta):
    """The placement rule the result was made with: its assessment is the gathering of the recorded judgments and
    its audit the compile of that assessment, both by one rule. A result made before 2026-11-11-place-by-evidence
    (Rickettsia 261110_03, published that morning) keeps validating by its own rule; each rule is one deterministic
    assembly of the same judgments, and everything after it is re-derived from it."""
    args = (brief, reviewed, meta['coverage'], meta['mapCheck'], meta['itemReviews'],
            v3.context_summary(meta['clinicalContext']), meta['sourceAssessment']['summary'])
    if 'placement' in meta:
        # review-relations/1: the run names its rule; the relations it placed by are recorded review judgments.
        require(meta['placement'] in [{'policy': p} for p in PLACEMENT_RULE], 'result4: unknown placement policy')
        judged = {}
        for e in meta['verdictLedger']:
            if e['kind'] == 'item':
                judged.setdefault(e['key'], []).append(e['value'])
        for r in meta['itemReviews']:
            require('relations' in r, f"result4: {r['question_id']} item review names no map relations")
            require(r in judged.get(r['question_id'], []), f"result4: {r['question_id']} item review is not a recorded judgment")
        rules = [PLACEMENT_RULE[meta['placement']['policy']]]
    else:
        rules = [p for p in PLACEMENTS if p not in REVIEW_RULES]
    gathered = [p for p in rules if assessment_raw(*args, placement=p) == meta['sourceAssessment']]
    require(gathered, 'result4: assessment is not the gathered judgments')
    envelope = v2.envelope(brief, reviewed, meta['sourceAssessment'])
    compiled = [p for p in gathered if value['sourceAudit'] == compile_assessment(brief, reviewed, envelope, p)]
    require(compiled, 'result4: audit is not the compile')
    return compiled[0]


CARRY_REASON = '못 붙은 문항 재배치: 같은 방향·같은 문항 지문의 학습 기록을 잇는다'


NOTES_UPDATE = 'notes-update/1'


def apply_source_update(doc, brief, packet, update):
    """notes-update/1 (docs/changes/2026-11-16-replace-updated-notes): a replacement run took corrected notes of the same
    pages. The brief and every judgment stay those of the earlier file; the document names the corrected file (its
    answer evidence is rendered from it) and lists the earlier one, which only figures cropped from it still name."""
    require(type(update) is dict and update.get('policy') == NOTES_UPDATE and type(update.get('sources')) is list
            and update['sources'], 'notes update: malformed record')
    files = {s['id']: s for s in packet['sources']}
    before = {s['source_id']: s for s in brief['sources']}
    changed = {}
    for r in update['sources']:
        sid = r.get('source_id')
        require(sid in before and sid in files and sid not in changed and before[sid]['kind'] == 'notes'
                and type(before[sid]['page_count']) is int, 'notes update: only a notes PDF of the brief is replaced')
        require(r.get('fromSha256') == before[sid]['sha256'] and r.get('toSha256') == files[sid]['sha256'] != before[sid]['sha256'],
                'notes update: the record names other files')
        changed[sid] = files[sid]
    doc = copy.deepcopy(doc)
    doc['review']['sources'] = [{**s, 'label': changed[s['source_id']]['filename'], 'sha256': changed[s['source_id']]['sha256']}
                                if s['source_id'] in changed else s for s in doc['review']['sources']]
    doc['replaced_sources'] = [{'source_id': sid, 'sha256': before[sid]['sha256']} for sid in changed]
    return validate_document(doc)


def carry_links(doc, sources):
    """docs/changes/2026-11-15-replace-carry-records R1: one equivalence per (earlier revision, direction) that keeps at
    least one of that revision's questions unchanged on the same direction. The server replays an earlier event only for
    the task whose question fingerprint equals the one the event recorded, so a changed question starts fresh.
    `sources`: the packet's `carrySources`. Returns (links, per-revision record for the manifest)."""
    from .validate import task_fingerprints
    prints = task_fingerprints(doc)
    mine = {(t['direction_id'], prints[t['task_id']]) for t in doc['tasks']}
    links, record = [], []
    for source in sources:
        if source['revision'] == doc['revision']:
            continue
        same = [t for t in source['tasks'] if (t['direction_id'], t['fingerprint']) in mine]
        directions = sorted({t['direction_id'] for t in same})
        links += [{'revision': source['revision'], 'from_direction': d, 'to_direction': d, 'reason': CARRY_REASON}
                  for d in directions]
        record.append({'revision': source['revision'], 'links': len(directions), 'tasks': len(same), 'of': len(source['tasks'])})
    return links, record


def _settled(meta):
    """presuppose-only/1: the published questions (all but the ones the run added) keep their placement."""
    record = meta.get('presupposeOnly')
    if not record:
        return ()
    added = set(record['addedQuestions'])
    return tuple(q for q in meta['questionImportance'] if q not in added)


def _settled_places(meta):
    """The goals a published revision placed its questions on, as the run recorded them. The consumer pins the same
    ones, so its re-derivation matches the generator's (2026-11-16)."""
    return (meta.get('presupposeOnly') or {}).get('settledPlaces') or None


def _judgments4(value, packet, brief, reviewed, meta, doc):
    placement = _placement4(value, brief, reviewed, meta)
    require(meta['notReady'] == not_ready(brief, meta['coverage'], meta['itemReviews']), 'result4: not-ready goals differ')
    profile = notebook_profile(packet, meta)
    again, placed, proofs = assemble(brief, reviewed, value['sourceAudit'], meta['coverage'], meta['questionImportance'], profile,
                                     revision=packet['revision'], title=packet['title'], exam_date=packet['examDate'],
                                     placement=placement, presuppositions=meta.get('presuppositions'),
                                     discriminations=meta.get('discriminations'), settled=_settled(meta),
                                     settled_places=_settled_places(meta), item_reviews=meta['itemReviews'],
                                     evidence_source=(meta.get('reviewEvidence') or {}).get('sourceId'),
                                     answer_level=answer_level_on(meta), reasons_only=added_questions(meta, packet),
                                     exam_floor=exam_floor_pages(meta, brief))
    require(proofs['bankProjection'] == meta.get('bankProjection') and proofs['importanceProjection'] == meta.get('importanceProjection'),
            'result4: projections differ')
    if (meta.get('unplacedOnly') or meta.get('presupposeOnly')) and packet.get('carrySources'):
        # A replacement continues the history of the earlier revisions it keeps questions of (replace-carry-records).
        again['equivalences'] = carry_links(again, packet['carrySources'])[0]
    if (meta.get('unplacedOnly') or {}).get('sourceUpdate'):
        again = apply_source_update(again, brief, packet, meta['unplacedOnly']['sourceUpdate'])
    require(again == doc, 'result4: the document is not the assembly of the reviewed judgments')
    require(placed == {k: meta[k] for k in placed}, 'result4: merged duplicates or unplaced questions differ')
    require(meta['readiness'] == readiness(brief, meta['coverage'], doc), 'result4: the readiness table is not of these judgments')
    require(meta['importanceNotes'] == importance_notes(meta['itemReviews']), 'result4: importance notes differ from the item reviews')
    # The basis of an intake question nobody fixed is the intake bank's (added/fixed ones come from their stages).
    # A question rejected at intake is not in the bank; an add round may reuse its id for a new question (next ids start
    # after the surviving bank), so its basis is not this id's basis.
    gone = {r['question_id'] for r in meta['rejectedAtIntake']}
    intake = {r['question_id']: r['importance_basis'] for r in packet['intakeBank'].get('question_importance', [])
              if r['question_id'] not in gone}
    fixed = {f['question_id'] for f in meta['fixes'] if not f['reverted']}
    for qid, b in meta['questionImportance'].items():
        if qid in intake and qid not in fixed:
            require(b == intake[qid], f'result4: {qid} importance basis differs from the intake bank')


def added_questions(meta, packet=None):
    """added-tier/1 runs name the policy and list the questions their add stage wrote; None for a result without it.
    With the packet: none of them is a question of the intake bank (a wrong list would lower a question the lecture's
    own evidence graded)."""
    if 'addedTier' not in meta:
        require('addedQuestions' not in meta, 'result4: added questions without the added-tier policy')
        return None
    require(meta['addedTier'] == {'policy': ADDED_TIER}, 'result4: unknown added-tier policy')
    ids = meta.get('addedQuestions')
    require(type(ids) is list and all(type(q) is str for q in ids) and len(ids) == len(set(ids)),
            'result4: added questions must be a list of distinct question ids')
    if packet is not None:
        gone = {r['question_id'] for r in meta['rejectedAtIntake']}
        intake = {r['question_id'] for r in packet['intakeBank'].get('question_importance', [])} - gone
        require(not set(ids) & intake, 'result4: an intake question is listed as written by the add stage')
    return ids


def exam_floor_pages(meta, brief=None):
    """exam-floor/1 runs name the policy and this year's professor's exam pages in the manifest ({source: {pages}});
    None for a result without it. It stands on the list of added questions (added-tier/1)."""
    if 'examFloor' not in meta:
        return None
    value = meta['examFloor']
    require('addedTier' in meta and type(value) is dict and set(value) == {'policy', 'pages'} and value['policy'] == EXAM_FLOOR,
            'result4: unknown exam-floor policy')
    return check_exam_pages(value['pages'], brief)


def answer_level_on(meta):
    """answer-level/1 runs name the policy in the manifest; a result without it is assembled as before."""
    if 'answerLevel' not in meta:
        require(not any(OFF_LEVEL in r for r in meta['itemReviews']), 'result4: off-level exam years without the answer-level policy')
        return False
    require(meta['answerLevel'] == {'policy': ANSWER_LEVEL}, 'result4: unknown answer-level policy')
    require(all(OFF_LEVEL in r for r in meta['itemReviews']), 'result4: an item review names no off-level exam years')
    return True


def _unalign4(meta, final):
    """review-evidence/1 runs: the questions before the citation alignment (R2). Older runs carry neither key."""
    if 'reviewEvidence' not in meta:
        require('citationAlignments' not in meta, 'result4: citation alignments without review evidence')
        return final
    require(meta['reviewEvidence'].get('policy') == REVIEW_EVIDENCE and type(meta['reviewEvidence'].get('sourceId')) is str,
            'result4: unknown review evidence policy')
    judged = {}
    for e in meta['verdictLedger']:
        if e['kind'] == 'item':
            judged.setdefault(e['key'], []).append(e['value'])
    for r in meta['itemReviews']:
        require('evidence' in r, f"result4: {r['question_id']} item review has no evidence pages")
        # The evidence an alignment follows is a recorded review judgment, not a row written beside it.
        require(r in judged.get(r['question_id'], []), f"result4: {r['question_id']} item review is not a recorded judgment")
        validate_shape(r['evidence'], EVIDENCE, 'result4 review evidence')
        pages = [s['page'] for s in r['evidence']['slides']]
        require({'single': len(pages) == 1, 'linked': len(pages) >= 2, 'unresolved': not pages}[r['evidence']['mode']]
                and len(set(pages)) == len(pages), f"result4: {r['question_id']} evidence pages do not fit their mode")
    return check_alignments(meta, final)


MANIFEST_KEYS = v3.MANIFEST_KEYS | {'questionImportance', 'mergedDuplicates', 'unplacedQuestions', 'importanceNotes'}
FLAVOR = {'policy': POLICY, 'keys': MANIFEST_KEYS, 'judgments': _judgments4, 'prefix': 'v4-', 'unalign': _unalign4}


def validate_result(value, packet):
    """A /4 result: the /3 checks (artifacts, add-only, stages, context, medical) with the /4 judgments."""
    return v3.check_result(value, packet, FLAVOR)


def readiness(brief, coverage_rows, doc):
    """Per goal: does it have a task, is it fully asked, and why not (a coverage report, never a gate)."""
    rows = index_by(coverage_rows, 'direction_id')
    parents = unit_parents(brief)
    tasks = {}
    for t in doc['tasks']:
        did = parents.get(t['direction_id'], t['direction_id'])
        tasks[did] = tasks.get(did, 0) + 1
    out = []
    for t in brief['targets']:
        for d in t['directions']:
            did = d['direction_id']
            row = rows[did]
            reasons = []
            if row['status'] == 'unknown':
                reasons.append('coverage-unknown')
            elif row['status'] != 'covered':
                reasons.append('partial' if missing_components(row, d) else 'visual')
            out.append({'direction_id': did, 'tasks': tasks.get(did, 0), 'covered': row['status'] == 'covered', 'reasons': reasons})
    return out
