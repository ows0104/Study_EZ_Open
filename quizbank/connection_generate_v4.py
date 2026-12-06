"""root-generation/4: exam points are a coverage checklist (docs/changes/2026-11-10-importance-at-authoring).

The /3 run (connection_generate_v3) with these differences (spec R1-R7):
- each authoring output (intake bank, add, fix) names its questions' importance basis (`question_importance`);
  tiers are computed from it at assembly, and the exam points carry none;
- coverage is the union of answered components; an add stage receives only the components nobody asks;
- the coverage judgment names true duplicates; every source-ok question becomes a task except merged duplicates;
- the map check sees no importance, and the item review may leave an importance note that decides nothing.
goal-duplicates/1 (docs/changes/2026-11-12-goal-dedupe, new ledgers): an add stage sees which questions already ask
each gap goal and may write nothing; the coverage re-check after it reads those questions beside the new ones, so a
question written again for a goal is named a duplicate of the one that was there.
Stage names are `v4-<kind>…` so the runner uses the /4 schemas, checks and prompts (content/prompts/learning-links/v4,
falling back to v3/ for prompts that did not change). The /3 module is not changed in behaviour.
"""
import copy
import json
from pathlib import Path
from . import material_links

from studyez_llm import codex
from studyez_contracts.roots import document_hash
from studyez_contracts.roots import generation_v2 as v2
from studyez_contracts.roots import generation_v3 as v3
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots import map_tree
from studyez_contracts.roots import presuppose as pre
from studyez_contracts.roots import discriminate as dis
from studyez_contracts.roots.automation import validate_checks
from studyez_contracts.bank.validate import validate_bank
from . import connection_batches as batches
from . import connection_visuals as visual
from .connection_generate_v3 import (Stages, chunks, _bank_findings, _join_points, _medical_batches, _state,
                                     intake_rejections,
                                     COVERAGE_CHUNK, REVIEW_BATCH, ADD_PER_GOAL)

POLICY = v4.POLICY
X = 'v4-'


# ---------------------------------------------------------------- helpers
def _goals(brief):
    return {d['direction_id']: d for t in brief['targets'] for d in t['directions']}


def _merge_row(old, new, goal, replaced=(), by_evidence=False):
    """Coverage of one goal after a narrower judgment (union rule, R5): evidence and duplicate groups of the
    replaced/newly judged questions come from `new`; the status follows from the merged evidence.

    `by_evidence` (goal-duplicates/1): a duplicate group keeps every member the goal has an evidence row for, as
    check_coverage accepts it. Without it only members that answer a whole component stay, which dropped the group
    of three questions that each asked the same part of one component (261111_02 D077)."""
    if old is None:
        return new
    renewed = set(replaced) | {e['question_id'] for e in new['evidence']}
    keep = [e for e in old['evidence'] if e['question_id'] not in renewed]
    row = {'direction_id': new['direction_id'], 'evidence': keep + copy.deepcopy(new['evidence'])}
    asking = {e['question_id'] for e in row['evidence'] if by_evidence or v4.answered(e)}
    if by_evidence:
        # A new group takes in the old group it meets: the judgment that read a third copy beside the first two
        # names all three, and the pair recorded before must not shut the third one out. A group of re-judged
        # questions (`replaced`) is decided anew, as before.
        groups, apart = copy.deepcopy(new['duplicates']), []
        for g in old.get('duplicates', []):
            if set(g['question_ids']) & set(replaced):
                continue
            met = next((n for n in groups if set(n['question_ids']) & set(g['question_ids'])), None)
            if met is None:
                apart.append(g)
            else:
                met['question_ids'] = [*met['question_ids'], *(q for q in g['question_ids'] if q not in met['question_ids'])]
        groups = groups + apart
    else:
        groups = [g for g in old.get('duplicates', []) if not set(g['question_ids']) & renewed] + copy.deepcopy(new['duplicates'])
    seen, kept_groups = set(), []
    for g in groups:
        ids = [q for q in g['question_ids'] if q in asking and q not in seen]
        if len(ids) >= 2:
            kept_groups.append({**g, 'question_ids': ids})
            seen |= set(ids)
    row['duplicates'] = kept_groups
    if new['status'] == 'unknown' and old['status'] == 'unknown':
        row['status'] = 'unknown'
    else:
        row['status'] = 'covered' if v4.full(row, goal) else 'missing'
    row['reason'] = new['reason'] if new['status'] != 'unknown' else old['reason']
    return row


INTEGRATION_WITHOUT_BASE = ': integration의 기초 문항 필요'


def _origin_questions(bank, points):
    """answer-level/1: the questions a supplement point was made from, as the learner sees them with the scored answer.
    The goal made from the point must be one the question answers (2026-11-26 피부근염: four goals took two facts in
    one component and the coverage judgment found their own question answering none of it)."""
    wanted = {p.get('origin_question_id') for p in points}
    return [v3._front(q) for q in bank['questions'] if q['question_id'] in wanted]


def _first_evidence(old, new):
    """goal-duplicates/1: a re-check that reads questions already judged for the goal keeps their first evidence
    (the same question is not judged twice); it adds the evidence of the others and its duplicate groups."""
    had = {e['question_id'] for e in old['evidence']}
    return {**new, 'evidence': [e for e in new['evidence'] if e['question_id'] not in had]}


def _intake(packet, out, keep_integration=False):
    """The independent bank with each question's basis; questions with format errors are left out (as /3).

    `keep_integration` (answer-level/1): an integration question is not left out only because it names no prerequisite.
    The intake bank never has prerequisites (the authoring prompt writes none; the order comes from later stages), so
    this check dropped every case→judgment question of the first bank: 193 in 116 runs on this PC, and on the 피부근염
    replay of 2026-11-26 the steroid-myopathy and AST/ALT judgments. The final validation still lists them."""
    intake = copy.deepcopy(packet['intakeBank'])
    basis = v4.check_intake(intake)
    bank, projection = v3.intake_projection(intake['bank'])
    sources = [s['id'] for s in packet['sources']]
    report = validate_bank(bank, sources)
    errors = report['errors']
    if keep_integration:
        kept = [e for e in errors if e.endswith(INTEGRATION_WITHOUT_BASE)]
        errors = [e for e in errors if not e.endswith(INTEGRATION_WITHOUT_BASE)]
        if kept:
            print(f"── 접수: 선행 문항이 아직 없는 통합 문항 {len(kept)}개를 빼지 않고 받음", flush=True)
    rejected = intake_rejections(errors, question_ids={q['question_id'] for q in bank['questions']})
    bad = {r['question_id'] for r in rejected}
    if bad:
        bank['questions'] = [q for q in bank['questions'] if q['question_id'] not in bad]
        for q in bank['questions']:
            q['prerequisites'] = [p for p in q.get('prerequisites', []) if p not in bad]
        intake['visual_stimuli'] = [s for s in intake['visual_stimuli'] if s['question_id'] not in bad]
        basis = {q: b for q, b in basis.items() if q not in bad}
    cloze = v3.cloze_units(bank)   # answer_units = the stem's blanks (not intake_projection: the server re-derives that)
    rendered = visual.render(bank, intake['visual_stimuli'], packet, out / 'material')
    return rendered, intake['visual_stimuli'], intake['clinical_conflicts'], rejected, projection, basis, cloze


def check_stage(kind, value, ctx, state, scratch):
    """/4 version of connection_generate_v3.check_stage: the same merge and render, with the /4 output shapes."""
    if kind == 'presuppose-normalize':
        return pre.check_normalize(value, ctx, state)
    if kind == 'discriminate-normalize':
        return dis.check_normalize(value, ctx, state)
    if kind == 'supplement-normalize':
        return v3.check_supplement_normalize(value, ctx, state)
    if kind == 'supplement':
        # A duplicate names a point the model was shown: the late round is shown none (late-new-points), and this check
        # also runs inside the model session, so such an answer goes back to the model.
        shown = {p['point_id'] for p in ctx.get('points', [])}
        v3.require(type(value) is not dict or type(value.get('rows')) is not list
                   or all(type(r) is not dict or r.get('decision') != 'duplicate_of' or r.get('duplicate_of') in shown for r in value['rows']),
                   'late supplement: input.points is empty; decide point or out_of_scope, not duplicate_of' if not shown
                   else 'supplement: duplicate_of names a point of input.points')
        return v4.check_supplement(value, ctx, state)
    scratch = Path(scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    if kind == 'split':
        merged, _, _ = v4.apply_split(state['bank'], state['clinical_conflicts'], value, ctx)
        visual.render(merged, state['stimuli'], {'sources': state['sources']}, scratch)
        return value
    if kind == 'add':
        v4.check_added(value, ctx)
        if v4.empty_added(value):
            return value
        merged, _ = v3.merge_added(state['bank'], state['clinical_conflicts'], v4.without_basis(value), ctx['allowed_question_ids'])
        stimuli = [*state['stimuli'], *value['visual_stimuli']]
    else:
        v4.check_fixed(value, ctx)
        merged, _, changed = v3.merge_fixes(state['bank'], state['clinical_conflicts'], v4.without_basis(value),
                                            [q['question_id'] for q in ctx['questions']])
        stimuli = [s for s in state['stimuli'] if s['question_id'] not in set(changed)] + value['visual_stimuli']
    visual.render(merged, stimuli, {'sources': state['sources']}, scratch)
    return value


def normalize_input(packet, sources):
    """The input of the `normalize` stage. It reads the Map, the points and the sources only, so the front stages
    can start it as soon as the points are final (runner.root_front.Front.early_normalize) with these same values."""
    from . import connection_generate as g
    base = {k: packet[k] for k in ('title', 'scope', 'conceptMap', 'points', 'examDate')}
    base.update(lecture_id=packet['subject'] + '/' + packet['runId'], sources=sources,
                preserved_scope=g.lecture_scope(packet['title'], packet['sources']))
    return base


# ---------------------------------------------------------------- run
OPERATOR_EXCLUSIONS = 'operator-exclusions.json'


def operator_exclusions(out):
    """operator-exclusions/1 (docs/changes/2026-11-15-operator-exclusions): questions a person took out of one run.

    The file sits beside the generation folder (`<generation id>/operator-exclusions.json`), like operator-resumes.json.
    A listed question gets no further fix round and leaves the bank after the item review; the manifest lists it with
    the reason. Fix rounds already completed in the ledger keep their recorded targets, so a resumed run replays them."""
    path = Path(out).parent / OPERATOR_EXCLUSIONS
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding='utf-8'))
    v3.require(doc.get('version') == 1 and isinstance(doc.get('questions'), list) and doc['questions']
               and all(isinstance(q, str) and q for q in doc['questions'])
               and all(isinstance(doc.get(k), str) and doc[k].strip() for k in ('reason', 'approval', 'at')),
               f'{OPERATOR_EXCLUSIONS}: version 1 with questions, reason, approval and at is required')
    return doc


def remove_questions(bank, stimuli, basis, reviews, rows, goals, gone):
    """Take questions out of the bank and of everything that names them; a goal's status follows its evidence."""
    bank = {**bank, 'questions': [dict(q) for q in bank['questions'] if q['question_id'] not in gone]}
    for q in bank['questions']:
        if set(q.get('prerequisites', [])) & gone:
            q['prerequisites'] = [p for p in q['prerequisites'] if p not in gone]
    stimuli = [s for s in stimuli if s['question_id'] not in gone]
    basis = {q: b for q, b in basis.items() if q not in gone}
    reviews = {q: r for q, r in reviews.items() if q not in gone}
    forget_in_rows(rows, goals, gone)
    return bank, stimuli, basis, reviews


def forget_in_rows(rows, goals, gone):
    """Take questions that left the bank out of the coverage rows that name them, in place; a goal's status follows
    the evidence it has left."""
    for did, r in list(rows.items()):
        if not any(e['question_id'] in gone for e in r['evidence']) and not any(set(g['question_ids']) & gone for g in r.get('duplicates', [])):
            continue
        row = {**r, 'evidence': [e for e in r['evidence'] if e['question_id'] not in gone]}
        groups = [{**g, 'question_ids': [q for q in g['question_ids'] if q not in gone]} for g in r.get('duplicates', [])]
        row['duplicates'] = [g for g in groups if len(g['question_ids']) >= 2]
        if row['status'] != 'unknown':
            row['status'] = 'covered' if v4.full(row, goals[did]) else 'missing'
        rows[did] = row


def report_marked(warnings):
    """Marked pages (docs/changes/2026-11-25-professor-marked-pages): per page, its goals and Core+ questions. Reported
    in the log and readiness.json (importanceWarnings), never a gate; a page with no goal is a warning."""
    if warnings.get('markedPagesNotApplied'):
        print('── 짚은 쪽: ' + warnings['markedPagesNotApplied'], flush=True)
    rows = warnings.get('markedPages')
    if not rows:
        return
    print(f"── 짚은 쪽 {len(rows)}쪽 · 바닥 등급으로 올린 문항 {len(warnings['markedFloor'])}개: "
          + ' · '.join(f"{r['source_id']} p{r['page']} 목표 {r['covered']}/{r['goals']} 문항 {r['coreOrAbove']}" for r in rows), flush=True)
    empty = [f"{r['source_id']} p{r['page']}" for r in rows if not r['goals']]
    if empty:
        print('── 경고: 목표가 없는 짚은 쪽 ' + ', '.join(empty) + ' (게시는 막지 않습니다)', flush=True)


def exam_pages(sources, material):
    """exam-floor/1: per exam PDF, the pages of this year's professor's exam questions, read from the page heads of
    its material text."""
    rows = []
    for s in sources:
        text = Path(material) / f"{s['source_id']}.md"
        if s['kind'] == 'exam' and s['page_count'] and text.is_file():
            rows.append({'source_id': s['source_id'], 'pages': v4.own_exam_pages(text.read_text(encoding='utf-8'))})
    return rows


def run(packet, out, model, invoke, resume=None):
    from . import connection_generate as g
    out = Path(out)
    v3.require(packet.get('generationPolicy') == POLICY, 'root-generation/4 packet required')
    sources = g.prepare(packet, out / 'material')
    page_counts = {s['source_id']: s['page_count'] for s in sources}
    # review-evidence/1 (docs/changes/2026-11-11-evidence-from-citations): a new run's item review names the notes
    # pages of each answer; an older ledger keeps reviewing without them.
    evidence_notes = v4.evidence_source(sources)
    # review-relations/1 (docs/changes/2026-11-11-place-by-review): a new run places each question by the map relations
    # its item review names; the goal coverage judgment only finds what is not asked yet.
    # review-relations/2 (docs/changes/2026-11-14-map-relation-guard): a new run also checks the map's content relations
    # after normalize (A), places a question its review ties to nothing by its coverage evidence (B), sends what is
    # still unplaced to the supplement once more after the review (C) and reports what is left (D).
    # presuppose/1 (docs/changes/2026-11-15-tree-edge-goals): a new run judges what each question's stem gives as known,
    # makes an existence goal for a link no question recalls and orders it before the goals that presuppose it.
    # discriminate/1 (docs/changes/2026-11-16-reverse-discriminating): a new run also judges which named elements a
    # cue alone has to pick out, makes a reverse goal for the ones no question asks that way and orders each after
    # the forward question's goal.
    # answer-level/1 (docs/changes/2026-11-26-answer-holds-the-link): a new run's item review also names the exam years
    # a question is off the level of, and the assembly computes importance-basis/3 (off-level exam rows out, a question
    # asking a link at least as important as the questions whose stems give it).
    # review-relations/3 (docs/changes/2026-11-29-points-never-dropped): a new run serves every question (a remark of
    # the item review is recorded, not a gate) and places what the review ties to nothing on a goal its coverage
    # judgment looked at it for. The late supplement (C) is not run: it gave such questions new points and they
    # still stayed off the map (53 of 53 Important-or-higher ones in the 21 runs of 261123~261126).
    fresh = {'placement': {'policy': v4.REVIEW_PLACEMENT3}, 'goalDuplicates': {'policy': v4.GOAL_DUPLICATES},
             'presuppositions': {'policy': pre.PRESUPPOSE}, 'discriminations': {'policy': dis.DISCRIMINATE},
             'answerLevel': {'policy': v4.ANSWER_LEVEL},
             # fix-kind/1, split/1 (docs/changes/2026-11-29-points-never-dropped R5, R6-2): a new run's item review
             # names the kind of change a design remark asks for, and a question asked to be split is split by its
             # own stage after the review batches instead of going to the fix stage (which cannot split).
             'fixKind': {'policy': v4.FIX_KIND}, 'split': {'policy': v4.SPLIT},
             # provisional-tier/1, fix-scope/1 (R1, R6): the tier is computed before the review, and the fix stage takes
             # one round, questions that are Important or higher, and remarks it can act on; a fix that changes what
             # its kind may not touch is not kept.
             'provisionalTier': {'policy': v4.PROVISIONAL_TIER}, 'fixScope': {'policy': v4.FIX_SCOPE},
             # goal-scope/1, add-scope/1 (R3, R4): existence and reverse goals only where a question that is Important or
             # higher stands; one add round, which keeps a new question only when its own basis makes it Important or
             # higher or it was written for an existence goal, a reverse goal or a marked page.
             'goalScope': {'policy': v4.GOAL_SCOPE}, 'addScope': {'policy': v4.ADD_SCOPE},
             # added-tier/1 (사용자 결정 2026-11-30): a clinical or a structural reason lets an added question into
             # the bank and does not raise its tier.
             'addedTier': {'policy': v4.ADDED_TIER},
             # exam-floor/1 (사용자 결정 2026-11-30): an added question on a point that cites this year's professor's
             # exam enters the bank and is at least Important. The pages are read once, from the heads of the exam PDF.
             'examFloor': {'policy': v4.EXAM_FLOOR, 'pages': exam_pages(sources, out / 'material')},
             # prerequisite-moves/1 (R6-3): before the review, a prerequisite the duplicate judgments would merge away
             # is moved to the question kept for it.
             'prerequisiteMoves': {'policy': v4.PREREQUISITE_MOVES}}
    if evidence_notes:
        fresh['reviewEvidence'] = {'policy': v4.REVIEW_EVIDENCE, 'sourceId': evidence_notes['source_id']}
    st = Stages(packet, out, model, invoke, resume, policy=POLICY, prompts=('v3', 'v4'), fresh=fresh)
    ledger = st.ledger
    exclusions = operator_exclusions(out)
    excluded = set(exclusions['questions']) if exclusions else set()
    evidence_on = ledger.get('reviewEvidence', {}).get('policy') == v4.REVIEW_EVIDENCE
    placement = v4.PLACEMENT_RULE.get((ledger.get('placement') or {}).get('policy'), 'evidence')
    guarded = placement in v4.COVERAGE_RULES
    serve = placement == 'serve'
    # goal-duplicates/1 (docs/changes/2026-11-12-goal-dedupe): a ledger made without it keeps its add and re-check inputs.
    goal_dups = ledger.get('goalDuplicates') == {'policy': v4.GOAL_DUPLICATES}
    presuppose_on = ledger.get('presuppositions') == {'policy': pre.PRESUPPOSE}
    discriminate_on = ledger.get('discriminations') == {'policy': dis.DISCRIMINATE}
    level_on = ledger.get('answerLevel') == {'policy': v4.ANSWER_LEVEL}
    kinds_on = ledger.get('fixKind') == {'policy': v4.FIX_KIND}
    split_on = kinds_on and ledger.get('split') == {'policy': v4.SPLIT}
    tiers_on = ledger.get('provisionalTier') == {'policy': v4.PROVISIONAL_TIER}
    scope_on = kinds_on and tiers_on and ledger.get('fixScope') == {'policy': v4.FIX_SCOPE}
    fix_limit = v4.SCOPED_FIX_LIMIT if scope_on else v3.FIX_LIMIT
    goal_scope = tiers_on and ledger.get('goalScope') == {'policy': v4.GOAL_SCOPE}
    add_scope = tiers_on and ledger.get('addScope') == {'policy': v4.ADD_SCOPE}
    added_tier = add_scope and ledger.get('addedTier') == {'policy': v4.ADDED_TIER}
    written = [] if added_tier else None   # added-tier/1: the questions the add stage wrote, then the parts split of them
    # exam-floor/1: {exam source: this year's professor's pages}, None for a ledger made without it
    exam_floor = (v4.check_exam_pages(ledger['examFloor'].get('pages'))
                  if added_tier and (ledger.get('examFloor') or {}).get('policy') == v4.EXAM_FLOOR else None)

    def merge_row(old, new, goal, replaced=()):
        return _merge_row(old, new, goal, replaced, by_evidence=goal_dups)
    base = normalize_input(packet, sources)
    points_doc = v4.check_points(json.loads(packet['points']))
    profile = points_doc['notebook_profile']

    # 1c: intake bank and its basis ------------------------------------------
    bank, stimuli, conflicts, rejected, intake_changes, basis, intake_cloze = _intake(packet, out, keep_integration=level_on)
    initial_bank = copy.deepcopy(bank)
    intake_conflict_ids = {c['conflict_id'] for c in [*bank.get('source_conflicts', []), *conflicts]}

    # normalize (+ one structural correction); target importance is computed at assembly -------------
    def accept_brief(raw):
        v2.validate_shape(raw, v2.BRIEF, 'initial brief2')
        value = v2.blank_target_importance(raw)
        if value['scope']['label'] != packet['title']:
            value = {**value, 'scope': {**value['scope'], 'label': packet['title']}}
        v3.require(raw['sources'] == sources and raw['lecture_id'] == base['lecture_id'], 'Different initial source/lecture')
        return value
    brief = st.run('normalize', base, accept_brief)
    initial_brief = brief
    findings = v2.brief_findings(brief)
    if guarded:
        findings = [*findings, *v4.relation_findings(brief)]
    if findings:
        fixed = st.run(X + 'brief-fix', {'brief': brief, 'errors': findings, 'pages': []},
                       lambda raw: v3.check_brief_fix(raw, {'brief': brief}))
        brief = v2.blank_target_importance(fixed['brief'])
    if guarded:
        share = v4.relation_defect_share(brief)
        left = v4.relation_findings(brief)
        print(f"── 지도 관계 검사: 결함 방향 {len(left)}개 ({share:.0%})", flush=True)
        v3.require(share <= v4.RELATION_DEFECT_LIMIT,
                   f'지도 관계 검사: 지도 교정 뒤에도 방향 {share:.0%}({len(left)}개)에 내용 관계가 없거나 여러 방향이 같은 관계 묶음을 씁니다. '
                   f'문항을 지도에 붙일 수 없어 범위 점검 전에 멈춥니다. 예: {"; ".join(left[:3])}')

    def judge(name, ctx, stages=None):
        return (stages or st).judged(name, ctx, lambda raw, ctx=ctx: v4.check_coverage(raw, ctx['goals'], ctx['questions']))

    def ahead(name, ctx, state=None):
        """Start a stage whose input is already final while the stages before it still run (early-call/1,
        docs/changes/2026-11-24-main-quiz-speed-2). The stage keeps its turn, its name and its input: st.run takes
        this answer there if the input is the same, and calls normally otherwise. A ledger made before the
        side-by-side order (no batchMode) keeps running one stage after another."""
        if st.parallel:
            st.start_early(name, ctx, state)

    # 문항을 쓰기 전의 은행. 그 문항들은 어느 새 목표를 위해 쓰인 것이 아니므로, 범위 점검이 근거로 적어
    # 포인트가 붙어도 「이미 쓴 목표」로 세지 않는다(2026-11-16 261116_06).
    intake_ids = {q['question_id'] for q in bank['questions']}

    # 2: coverage (union rule, duplicates), 2m: map check without importance -------------------------
    # Independent judgments: side by side in a new run (docs/changes/2026-11-11-root-batch-parallel).
    rows = {}
    dids = [d['direction_id'] for t in brief['targets'] for d in t['directions']]
    calls = [(f'{X}coverage-0-{k}', ctx, lambda raw, ctx=ctx: v4.check_coverage(raw, ctx['goals'], ctx['questions']))
             for k, ctx in enumerate(v3.coverage_input(brief, bank, part) for part in chunks(dids, COVERAGE_CHUNK))]
    covered_calls = len(calls)
    if presuppose_on:
        qids = [q['question_id'] for q in bank['questions']]
        calls += [(f'{X}presuppose-{k}', ctx, lambda raw, ctx=ctx: pre.check(raw, ctx))
                  for k, ctx in enumerate(pre.stage_input(bank, part, page_counts) for part in chunks(qids, pre.CHUNK))]
    presuppose_calls = len(calls) - covered_calls
    if discriminate_on:
        rdids = dis.goals(brief)
        calls += [(f'{X}discriminate-{k}', ctx, lambda raw, ctx=ctx: dis.check(raw, ctx))
                  for k, ctx in enumerate(dis.stage_input(brief, bank, part, page_counts) for part in chunks(rdids, dis.CHUNK))
                  if rdids]
    discriminate_calls = len(calls) - covered_calls - presuppose_calls
    ctx = v4.map_check_input(brief)
    calls.append((X + 'map-check-0', ctx, lambda raw, ctx=ctx: v3.check_map_input(raw, ctx)))
    values = batches.judgments(st, calls)
    for value in values[:covered_calls]:
        rows.update({r['direction_id']: r for r in value['rows']})
    presupposed = values[covered_calls:covered_calls + presuppose_calls]
    discriminated = values[covered_calls + presuppose_calls:covered_calls + presuppose_calls + discriminate_calls]
    map_checks = [values[-1]]

    # 2a: off-goal questions → supplement points (no basis) ------------------
    supplement, out_of_scope, off_questions = [], [], []

    def supplement_round(off_ids, tag=''):
        """Off-map questions → new points and goals, duplicates of a point, or out of scope (2a; again after the
        review as C with tag '-late'). Updates the brief, points, coverage rows and map checks in place."""
        nonlocal brief, points_doc, bank, stimuli, basis
        ctx = v3.supplement_input(bank, off_ids, points_doc, page_counts)
        # late-new-points (docs/changes/2026-11-15-unplaced-replace): after the review a question no goal took cannot
        # be placed as a duplicate of an existing point (261111_02: 12 of 13 named a point, none was placed), so the
        # late round sees no existing point and decides a new point or out of scope.
        fresh_only = tag == '-late'
        if fresh_only:
            ctx['points'] = []
        state = {'points_doc': points_doc}

        def accept(raw):
            rows_ = raw.get('rows') if type(raw) is dict else None
            v3.require(not fresh_only or type(rows_) is not list
                       or all(type(r) is not dict or r.get('decision') != 'duplicate_of' for r in rows_),
                       'late supplement: input.points is empty; decide point or out_of_scope, not duplicate_of')
            return check_stage('supplement', raw, ctx, state, None)
        value = st.run(X + 'supplement' + tag, ctx, accept, state)
        points_doc, decided = v4.attach_points(points_doc, value, off_ids, page_counts,
                                               [p['point_id'] for p in brief['points']])
        supplement.extend(decided)
        new_points = [p for p in points_doc['points'] if p['point_id'] in {d['point_id'] for d in decided if d['decision'] == 'point'}]
        dup = [d for d in decided if d['decision'] == 'duplicate_of']
        gone_now = [d for d in decided if d['decision'] == 'out_of_scope']
        out_of_scope.extend(gone_now)
        if new_points:
            allowed = v3.supplement_ids(brief, len(new_points))
            ctx = v3.supplement_normalize_input(brief, new_points, allowed)
            if level_on:
                ctx['origin_questions'] = _origin_questions(bank, new_points)
            state = {'brief': brief, 'blank': True}
            addition = st.run(X + 'supplement-normalize' + tag, ctx, lambda raw: check_stage('supplement-normalize', raw, ctx, state, None), state)
            brief, new_tids = v3.extend_brief(brief, v3.supplement_addition(brief, addition, True), [p['point_id'] for p in new_points])
            new_dids = [d['direction_id'] for t in brief['targets'] if t['target_id'] in new_tids for d in t['directions']]
            origins = [p['origin_question_id'] for p in new_points]
            # Both read the extended map and neither reads the other's answer: the map check starts beside the
            # coverage judgment (they ran one after the other, 0.7 + 1.7 minutes in the late round of 261123_03).
            map_name, map_ctx = X + ('map-check-1' if not tag else 'map-check' + tag), v4.map_check_input(brief, new_tids)
            ahead(map_name, map_ctx)
            value = judge(X + 'coverage-supplement' + tag, v3.coverage_input(brief, bank, new_dids, origins))
            rows.update({r['direction_id']: r for r in value['rows']})
            map_checks.append(st.judged(map_name, map_ctx, lambda raw, ctx=map_ctx: v3.check_map_input(raw, ctx)))
        if dup:
            owner = {d['direction_id']: t for t in brief['targets'] for d in t['directions']}
            goal_ids = sorted({did for d in dup for did, t in owner.items()
                               if any(d['point_id'] in p['point_id'] and t['target_id'] in p['target_ids'] for p in brief['points'])})
            if goal_ids:
                value = judge(X + 'coverage-duplicate' + tag, v3.coverage_input(brief, bank, goal_ids, [d['question_id'] for d in dup]))
                for r in value['rows']:
                    rows[r['direction_id']] = merge_row(rows.get(r['direction_id']), r, _goals(brief)[r['direction_id']])
        gone = {d['question_id'] for d in gone_now}
        off_questions.extend(q for q in bank['questions'] if q['question_id'] in gone)
        bank['questions'] = [q for q in bank['questions'] if q['question_id'] not in gone]
        for q in bank['questions']:
            if set(q.get('prerequisites', [])) & gone:
                q['prerequisites'] = [p for p in q['prerequisites'] if p not in gone]
        stimuli = [s for s in stimuli if s['question_id'] not in gone]
        basis = {q: b for q, b in basis.items() if q not in gone}
        # A question the late round puts out of scope can be evidence in a goal's coverage row (it answers a component
        # but names no relation, so no goal took it). The row must not keep naming it (261125_06 Q064: the assembly
        # stopped on "coverage names a missing question"). The first round's questions are in no row.
        forget_in_rows(rows, _goals(brief), gone)
        return gone

    off_goal = v4.off_goal(bank, rows.values(), placement)
    if off_goal:
        supplement_round(off_goal)

    # 2p: links a stem gives as known that no question recalls → existence goals (presuppose/1) ---------------
    # The five stages below ran one after another (6.9 minutes in 261123_03). Their inputs allow more: once the
    # existence goals are in the map, their coverage judgment, their map check and the reverse goals' normalize all
    # read that same map. So the last two start as soon as their input is final and are taken in the old order.
    presuppositions, made_points, pre_turn = None, [], None
    wanted = wanted_any = None
    if goal_scope and (presuppose_on or discriminate_on):
        # goal-scope/1: the tier of each question as it stands now (its basis, a marked page). A question the
        # judgment found others standing on takes their tier first, as the assembly will (answer-level/1): a trunk
        # raised to Important gives the links of its own stem as known to the same learners (2026-11-30 RA 재생:
        # four such trunks left seven links without a goal).
        stood = ([{**r, 'point_id': None} for r in pre.records(presupposed, bank, points_doc)[1]]
                 if presuppose_on and level_on else None)
        tier0 = v4.provisional_tiers(brief, bank, list(rows.values()), basis, profile, stood, packet['examDate'], bool(stood))
        wanted = lambda qid: tier0.get(qid, 'Optional') != 'Optional'   # noqa: E731
        wanted_any = lambda qids: any(wanted(q) for q in qids)          # noqa: E731
    if presuppose_on:
        points_doc, presuppositions, made_points = pre.records(presupposed, bank, points_doc,
                                                               [p['point_id'] for p in brief['points']], wanted=wanted)
        print(f"── 전제 판정: 발문이 전제로 준 연결 {len(presuppositions)}개 · 답으로 묻는 문항 없음 {len(made_points)}개 → 존재 목표", flush=True)
        if made_points:
            allowed = pre.new_goal_ids(brief, made_points)
            ctx = pre.normalize_input(brief, made_points, allowed)
            state = {'brief': brief, 'blank': True}
            addition = st.run(X + 'supplement-normalize-presuppose', ctx,
                              lambda raw: check_stage('presuppose-normalize', raw, ctx, state, None), state)
            brief, new_tids = pre.extend(brief, addition, [p['point_id'] for p in made_points])
            new_dids = [d['direction_id'] for t in brief['targets'] if t['target_id'] in new_tids for d in t['directions']]
            origins = sorted({p['origin_question_id'] for p in made_points})
            pre_turn = (v3.coverage_input(brief, bank, new_dids, origins), v4.map_check_input(brief, new_tids))
            ahead(X + 'map-check-presuppose', pre_turn[1])

    # 2d: named elements a cue alone has to pick out, that no question asks that way → reverse goals (discriminate/1)
    # Its records read the bank, the points and the map as the existence goals left them, not their judgments.
    discriminations, made_reverse, dis_turn = None, [], None
    if discriminate_on:
        points_doc, discriminations, made_reverse = dis.records(discriminated, bank, points_doc, brief,
                                                                [p['point_id'] for p in brief['points']], wanted=wanted_any)
        print(f"── 역방향 판정: 거꾸로 물을 목표 {len(discriminations)}개 · 그렇게 묻는 문항 없음 {len(made_reverse)}개 → 역방향 목표", flush=True)
        if made_reverse:
            allowed = v3.supplement_ids(brief, len(made_reverse))
            dis_turn = (dis.normalize_input(brief, made_reverse, allowed), {'brief': brief, 'blank': True})
            ahead(X + 'supplement-normalize-discriminate', *dis_turn)
    if pre_turn:
        coverage_ctx, map_ctx = pre_turn
        value = judge(X + 'coverage-presuppose', coverage_ctx)
        rows.update({r['direction_id']: r for r in value['rows']})
        map_checks.append(st.judged(X + 'map-check-presuppose', map_ctx, lambda raw, ctx=map_ctx: v3.check_map_input(raw, ctx)))
    if dis_turn:
        ctx, state = dis_turn
        addition = st.run(X + 'supplement-normalize-discriminate', ctx,
                          lambda raw: check_stage('discriminate-normalize', raw, ctx, state, None), state)
        brief, new_tids = dis.extend(brief, addition, [p['point_id'] for p in made_reverse])
        new_dids = [d['direction_id'] for t in brief['targets'] if t['target_id'] in new_tids for d in t['directions']]
        rows.update(dis.blank_rows(new_dids))   # judged after the add round, not before (spec R4)
        ctx = v4.map_check_input(brief, new_tids)
        map_checks.append(st.judged(X + 'map-check-discriminate', ctx, lambda raw, ctx=ctx: v3.check_map_input(raw, ctx)))
    bank = _join_points(bank, brief, rows)

    def review_ctx(bank_, conflicts_, basis_, qids):
        """The input of one item review call (review_batch below and the early start here build it the same way)."""
        ctx = v4.with_importance(v3.review_input(bank_, qids, conflicts_), basis_)
        if evidence_on:
            ctx['evidence_source'] = evidence_notes
        if placement in v4.REVIEW_RULES:
            ctx['map_relations'] = v4.map_relations(brief, map_checks)
        if level_on:
            ctx['exam_level'] = True
        if kinds_on:
            ctx['fix_kinds'] = True
        if presuppositions:
            # existence questions are judged as such (2026-11-16); the intake bank is not written for them (2026-11-17)
            pre.mark_review(ctx, brief, presuppositions, bank_, exclude=intake_ids)
        if discriminations:
            dis.mark_review(ctx, brief, discriminations, bank_, exclude=intake_ids)   # ... and reverse ones too
        return ctx

    # The first review of a batch reads its questions, their conflicts and the map relations. Once a batch is
    # full all of that is final, because an add round only appends: questions, conflicts and facts already there
    # stay byte-identical (generation_v3.merge_added). A new run starts those calls as soon as a batch fills,
    # before the add rounds and after each of them, beside what is still running (early-call/1); each batch
    # takes its answer when its turn comes, if its input is still the same. On the real runs of 2026-11-11 about
    # half of the questions came from the add rounds, nearly all from the first: after it every batch but the
    # last is full.
    def start_full_batches():
        if not st.parallel:
            return
        for b, part in enumerate(chunks([q['question_id'] for q in bank['questions']], REVIEW_BATCH)):
            if len(part) < REVIEW_BATCH or any(v3.reusable(ledger['verdictLedger'], 'item', q['question_id'], v3.item_hash(q, bank, conflicts)) is not None
                                               for q in bank['questions'] if q['question_id'] in set(part)):
                continue   # an add round may still fill it, or a resumed run already holds some of its verdicts
            name = f'{X}review-{b}-0'
            copy_to = out / '.early' / f'm{b}'
            if name in ledger['stages'] or copy_to.exists() or (out / '.early' / (name + '.json')).exists() or (out / '.native' / name).exists():
                continue   # started before, here or in an earlier run of this request
            material_links.link_tree(out / 'material', copy_to)   # a later add round writes new images into material/ meanwhile
            st.start_early(name, review_ctx(bank, conflicts, basis, part), material=copy_to)
    start_full_batches()

    # 3: add only the unasked components (≤2 rounds) -------------------------
    restated = []
    special_points = set()
    if add_scope:
        pages = v4.marked_pages(profile, packet['examDate'])
        special_points = ({p['point_id'] for p in [*made_points, *made_reverse]}
                          | set(v4.marked_points(brief, pages) if pages else ())
                          | set(v4.exam_points(brief, exam_floor) if exam_floor is not None else ()))
    for n in range(v4.SCOPED_ADD_LIMIT if add_scope else v3.ADD_LIMIT):
        goals = _goals(brief)
        gaps = {did: v4.missing_components(rows[did], goals[did]) for did in goals if rows[did]['status'] != 'covered'}
        if presuppositions:
            gaps.update(pre.existence_gaps(rows, brief, presuppositions))   # an existence goal is asked whole, in one question
            for did in pre.written_for(bank, brief, presuppositions, exclude=intake_ids):   # ... by one question
                gaps.pop(did, None)
        if discriminations:
            # Not from the coverage rows: the element name is what the forward question answers (spec R4).
            gaps.update(dis.gaps(brief, discriminations, bank, exclude=intake_ids))
        if not gaps:
            break
        allowed = v3.next_question_ids(bank, ADD_PER_GOAL * len(gaps))
        ctx = v4.add_input(brief, bank, gaps, allowed, rows if goal_dups else None)
        if presuppositions:
            pre.mark_existence(ctx, brief, presuppositions, bank)
        if discriminations:
            dis.mark_add(ctx, brief, discriminations, bank)
        if ledger['addRounds'] < n + 1:
            ledger['addRounds'] = n + 1
            st.save()
        state = _state(bank, conflicts, stimuli, packet)
        value = st.run(f'{X}add-{n}', ctx, lambda raw, ctx=ctx, state=state, n=n: check_stage('add', raw, ctx, state, out / '.check-render' / f'{X}add-{n}'), state)
        if v4.empty_added(value):
            # Nothing left that a question can ask as an answer: there is no new question to judge, and another
            # round would be handed the same gaps.
            print(f'── 추가 출제 {n + 1}회차: 새로 쓸 문항 없음 (남은 빈 목표 {len(gaps)}개)', flush=True)
            break
        if add_scope:
            keep, left = v4.added_to_keep(value, profile, special_points)
            if left:
                ledger.setdefault('skippedAdditions', []).extend({'stage': f'{X}add-{n}', **r} for r in left)
                st.save()
            print(f"── 추가 출제 {n + 1}회차: 쓴 문항 {len(value['questions'])}개 중 {len(keep)}개를 은행에 넣음 "
                  f"(근거가 약해 넣지 않음 {len(left)}개)", flush=True)
            if not keep:
                break
            value = v4.added_part(value, keep)
        plain = v4.without_basis(value)
        restated.extend({'stage': f'{X}add-{n}', **r} for r in v3.restated(visual.authored(bank), conflicts, plain))
        bank, conflicts = v3.merge_added(visual.authored(bank), conflicts, plain, allowed)
        basis.update(v4.collect_basis(value['question_importance'], [q['question_id'] for q in value['questions']]))
        stimuli = [*stimuli, *value['visual_stimuli']]
        bank = visual.render(bank, stimuli, packet, out / 'material')
        start_full_batches()   # the batches this round filled, beside its coverage judgment and the next round
        added = [q['question_id'] for q in value['questions']]
        if added_tier:
            written.extend(added)
        # Each chunk judges its own goals from the same bank: side by side in a new run, merged in chunk order
        # (docs/changes/2026-11-11-pipeline-resilience). The stage names and inputs are the ones they always had.
        def judged(part):
            # goal-duplicates/1: the new questions beside the ones already judged for these goals, so the judgment
            # can name a new question a duplicate of an old one. Before, it read the new questions alone.
            if not goal_dups:
                return added
            wanted = set(added) | {e['question_id'] for did in part for e in rows[did]['evidence']}
            return [q['question_id'] for q in bank['questions'] if q['question_id'] in wanted]
        calls = [(f'{X}coverage-{n + 1}-{k}', ctx, lambda raw, ctx=ctx: v4.check_coverage(raw, ctx['goals'], ctx['questions']))
                 for k, ctx in enumerate(v3.coverage_input(brief, bank, part, judged(part)) for part in chunks(list(gaps), COVERAGE_CHUNK))]
        for got in batches.judgments(st, calls):
            for r in got['rows']:
                old = rows[r['direction_id']]
                rows[r['direction_id']] = merge_row(old, _first_evidence(old, r) if goal_dups else r, goals[r['direction_id']])

    moves_on = goal_dups and ledger.get('prerequisiteMoves') == {'policy': v4.PREREQUISITE_MOVES}
    moves = []
    if moves_on:
        moves = v4.prerequisite_moves(bank, [rows[did] for did in _goals(brief)])
        if moves:
            bank = v4.move_prerequisites(bank, moves)
            print(f"── 선행 옮기기: 중복으로 합쳐질 선행 문항 {len(moves)}개를 남는 문항으로 "
                  f"({', '.join(m['from'] + '→' + m['to'] for m in moves[:10])})", flush=True)

    # 4: item review and fixes by batch ---------------------------------------
    # Batches start from one snapshot and run side by side unless a conflict record or a prerequisite link joins
    # two of them (connection_batches, docs/changes/2026-11-11-root-batch-parallel); otherwise one after another.
    source_ids = [s['id'] for s in packet['sources']]

    def covered_by(S):
        cov = {}
        for did, r in S.rows.items():
            for q in v4.covering(r):
                cov.setdefault(q, []).append(did)
        return cov

    def tiers_now(S):
        """provisional-tier/1: the tier of every question of this bank as the assembly would compute it now."""
        return v4.provisional_tiers(brief, S.bank, [S.rows[did] for did in _goals(brief)], S.basis, profile, presuppositions,
                                    packet['examDate'], level_on, reasons_only=written, exam_floor=exam_floor)

    def review_batch(S, stages, name, qids):
        got, todo = {}, []
        for q in S.bank['questions']:
            if q['question_id'] not in qids:
                continue
            again = v3.reusable(S.verdicts, 'item', q['question_id'], v3.item_hash(q, S.bank, S.conflicts))
            if again is not None:
                got[q['question_id']] = again
            else:
                todo.append(q['question_id'])
        if not todo:
            return got
        ctx = review_ctx(S.bank, S.conflicts, S.basis, todo)
        value = stages.judged(name, ctx, lambda raw: v4.check_review_input(raw, ctx))
        by_id = {q['question_id']: q for q in S.bank['questions']}
        for r in value['reviews']:
            got[r['question_id']] = r
            entry = v3.ledger_entry('item', r['question_id'], v3.item_hash(by_id[r['question_id']], S.bank, S.conflicts), r, name)
            if entry not in S.verdicts:
                S.verdicts.append(entry)
        st.save()
        return got

    def fix_round(S, stages, name, review_name, coverage_name, targets, findings):
        ctx = v4.with_importance(v3.fix_input(S.bank, findings, targets, S.conflicts, covered_by(S)), S.basis)
        if presuppositions:
            pre.mark_review(ctx, brief, presuppositions, S.bank, exclude=intake_ids)
        if discriminations:
            dis.mark_review(ctx, brief, discriminations, S.bank, exclude=intake_ids)
        if S.scope:
            ctx['conflict_scope'] = S.scope
        state = _state(S.bank, S.conflicts, S.stimuli, packet)
        value = stages.run(name, ctx, lambda raw, ctx=ctx, state=state: check_stage('fix', raw, ctx, state, out / '.check-render' / name), state)
        plain = v4.without_basis(value)
        before = (copy.deepcopy(S.bank), copy.deepcopy(S.conflicts), copy.deepcopy(S.stimuli), copy.deepcopy(S.basis))
        before_reviews = {q: S.reviews[q] for q in targets}
        if scope_on:
            # fix-scope/1: a fix that changes what its kind may not touch is not kept (the question stays as it was)
            given = {q['question_id']: q for q in ctx['questions']}
            coded = {f['question_id']: f['code_findings'] for f in findings}
            refused = {}
            for q in plain['questions']:
                qid = q['question_id']
                problem = v4.fix_problem(v4.fix_kind_of(before_reviews[qid], coded.get(qid)), given[qid], q)
                if problem:
                    refused[qid] = problem
            if refused:
                with st.lock:
                    ledger.setdefault('fixRefusals', []).extend({'question_id': q, 'stage': name, 'reason': r} for q, r in sorted(refused.items()))
                    st.save()
                for q in refused:
                    S.fixes.append({'question_id': q, 'attempt': S.attempts[q], 'stage': name, 'reverted': True})
                passing = [q['question_id'] for q in plain['questions'] if q['question_id'] not in refused]
                if not passing:
                    return
                plain = v3.fixes_of(plain, passing)
                value = {**plain, 'question_importance': [r for r in value['question_importance'] if r['question_id'] in set(passing)]}
        cited = {q.get('conflict_id') for q in plain['questions'] if q.get('conflict_id')}
        S.restated.extend({'stage': name, **r} for r in v3.restated(visual.authored(S.bank), S.conflicts, plain, cited))
        merged, S.conflicts, changed = v3.merge_fixes(visual.authored(S.bank), S.conflicts, plain, targets)
        fixed_basis = v4.collect_basis(value['question_importance'], [q['question_id'] for q in value['questions']])
        S.basis.update({q: fixed_basis[q] for q in changed})
        S.stimuli = [s for s in S.stimuli if s['question_id'] not in set(changed)] + value['visual_stimuli']
        S.bank = visual.render(merged, S.stimuli, packet, S.material)
        again = review_batch(S, stages, review_name, set(changed))
        reverted = [q for q in changed if q in again and v3.worse(before_reviews[q], again[q])]
        kept = [q for q in changed if q not in reverted]
        if reverted and not kept:
            S.bank, S.conflicts, S.stimuli, S.basis = before
        elif reverted:
            part = v3.fixes_of(plain, kept)
            merged, S.conflicts, _ = v3.merge_fixes(visual.authored(before[0]), before[1], part, targets)
            S.stimuli = [s for s in before[2] if s['question_id'] not in set(kept)] + part['visual_stimuli']
            S.bank = visual.render(merged, S.stimuli, packet, S.material)
            S.basis = {**before[3], **{q: fixed_basis[q] for q in kept}}
        for q in changed:
            S.reviews[q] = before_reviews[q] if q in reverted else again.get(q, S.reviews[q])
            S.fixes.append({'question_id': q, 'attempt': S.attempts[q], 'stage': name, 'reverted': q in reverted})
        goal_ids = sorted({did for q in kept for did, r in S.rows.items() if any(e['question_id'] == q for e in r['evidence'])})
        if goal_ids:
            # A fixed question is judged again with its duplicate partners, so the group is decided anew, not dropped.
            partners = {p for did in goal_ids for grp in S.rows[did].get('duplicates', []) if set(grp['question_ids']) & set(kept)
                        for p in grp['question_ids']}
            judged_ids = [q['question_id'] for q in S.bank['questions'] if q['question_id'] in set(kept) | partners]
            got = judge(coverage_name, v3.coverage_input(brief, S.bank, goal_ids, judged_ids), stages)
            for r in got['rows']:
                S.rows[r['direction_id']] = merge_row(S.rows[r['direction_id']], r, _goals(brief)[r['direction_id']], judged_ids)
            S.coverage.append((got['rows'], judged_ids, goal_ids))

    def count_attempts(S, targets):
        with st.lock:
            for q in targets:
                S.attempts[q] = S.attempts.get(q, 0) + 1
                ledger['fixAttempts'][q] = max(ledger['fixAttempts'].get(q, 0), S.attempts[q])
            st.save()

    def batch_body(b, batch, S, stages):
        S.reviews.update(review_batch(S, stages, f'{X}review-{b}-0', set(batch)))
        for k in range(fix_limit):
            code = _bank_findings(S.bank, source_ids, S.attempts)
            targets = [q for q in batch if (v3.needs_fix(S.reviews[q]) or q in code) and S.attempts.get(q, 0) < fix_limit]
            if scope_on:
                # a format error the code found is always fixed; a review remark or the code's quality advice only
                # when the fix stage can act on it and the question is Important or higher (an Optional one is
                # served as it is, with its remark)
                tier = tiers_now(S)
                kind = {q: v4.fix_kind_of(S.reviews[q], code.get(q)) for q in targets}
                targets = [q for q in targets if kind[q] == 'code' or (kind[q] is not None and tier[q] != 'Optional')]
            if split_on:
                # a remark that asks for a split is not something the fix stage can do: it waits for the split stage
                # (unless the code found a format error in it; under fix-scope/1 the code's advice does not count)
                hard = {q for q in targets if (v4.fix_kind_of(S.reviews[q], code.get(q)) == 'code' if scope_on else q in code)}
                targets = [q for q in targets if q in hard or not to_split(S.reviews[q])]
            if excluded and (ledger['stages'].get(f'{X}fix-{b}-{k}') or {}).get('status') != 'completed':
                targets = [q for q in targets if q not in excluded]
                if not targets and f'{X}fix-{b}-{k}' in ledger['stages']:
                    # Its earlier attempt failed and only excluded questions were left in it: the record goes to the
                    # resume archive like any superseded stage, so the manifest lists only stages this result carries.
                    with st.lock:
                        v3.require(st.resume_row is not None, f'{X}fix-{b}-{k}: 이어 가려면 --resume <이유>.')
                        st._archive(f'{X}fix-{b}-{k}')
                        st.save()
            if not targets:
                break
            count_attempts(S, targets)
            findings = [{**S.reviews[q], 'code_findings': code.get(q, [])} for q in targets]
            fix_round(S, stages, f'{X}fix-{b}-{k}', f'{X}review-{b}-{k + 1}', f'{X}coverage-fix-{b}-{k}', targets, findings)

    def to_split(review):
        return review['verdict'] == 'ok' and review['design'] != 'ok' and review.get('fix_kind') == 'split'

    def split_round(S, stages):
        """R6-2: the questions whose design remark asks for a split become questions that each ask one of their
        links. The parts are reviewed once and judged for the goals the original was judged for; a remark left on a
        part is recorded like any other (review-relations/3 serves it)."""
        pictured = {s['question_id'] for s in S.stimuli}
        tier = tiers_now(S) if tiers_on else {}
        targets = [q['question_id'] for q in S.bank['questions']
                   if to_split(S.reviews[q['question_id']]) and not S.attempts.get(q['question_id'], 0)
                   and q['question_id'] not in pictured and q['question_id'] not in excluded
                   and tier.get(q['question_id']) != 'Optional']   # an Optional question is served as it is
        if not targets:
            return
        name = X + 'split-0'
        findings = [{**S.reviews[q], 'code_findings': []} for q in targets]
        ctx = v4.with_importance(v3.fix_input(S.bank, findings, targets, S.conflicts, covered_by(S)), S.basis)
        ctx['allowed_question_ids'] = v3.next_question_ids(S.bank, v4.SPLIT_PARTS * len(targets))
        state = _state(S.bank, S.conflicts, S.stimuli, packet)
        value = stages.run(name, ctx, lambda raw: check_stage('split', raw, ctx, state, out / '.check-render' / name), state)
        merged, S.conflicts, bundles = v4.apply_split(visual.authored(S.bank), S.conflicts, value, ctx)
        print(f"── 나누기: 대상 {len(targets)}문항 중 {len(bundles)}문항을 {sum(len(v) for v in bundles.values())}문항으로", flush=True)
        if not bundles:
            return
        count_attempts(S, list(bundles))
        for original, parts in bundles.items():
            for part in parts[1:]:
                S.basis[part] = copy.deepcopy(S.basis[original])
            S.fixes.append({'question_id': original, 'attempt': S.attempts[original], 'stage': name, 'reverted': False})
        S.bank = visual.render(merged, S.stimuli, packet, S.material)
        changed = {q for parts in bundles.values() for q in parts}
        S.reviews.update(review_batch(S, stages, X + 'review-split-1', changed))
        goal_ids = sorted(did for did, r in S.rows.items() if any(e['question_id'] in bundles for e in r['evidence']))
        if goal_ids:
            judged_ids = [q['question_id'] for q in S.bank['questions'] if q['question_id'] in changed]
            got = judge(X + 'coverage-fix-split-0', v3.coverage_input(brief, S.bank, goal_ids, judged_ids), stages)
            for r in got['rows']:
                S.rows[r['direction_id']] = merge_row(S.rows[r['direction_id']], r, _goals(brief)[r['direction_id']], judged_ids)
        ledger['splits'] = [{'question_id': original, 'parts': parts} for original, parts in bundles.items()]
        st.save()

    def apply_coverage(rows_, got_rows, judged_ids):
        for r in got_rows:
            rows_[r['direction_id']] = merge_row(rows_[r['direction_id']], r, _goals(brief)[r['direction_id']], judged_ids)

    order = [q['question_id'] for q in bank['questions']]
    batch_ids = chunks(order, REVIEW_BATCH)
    start = batches.Batch(bank=bank, conflicts=conflicts, stimuli=stimuli, basis=basis, rows=rows, reviews={}, fixes=[], attempts={},
                          restated=restated, verdicts=ledger['verdictLedger'])
    S = batches.review_phase(st, out, batch_ids, start, batch_body, apply_coverage)
    if S is not start:
        # A batch judged a duplicate partner from another batch that the other batch then changed: those goals are
        # judged once more on the merged bank (spec R6).
        stale = batches.stale_coverage(S, batch_ids, start)
        if stale:
            goal_ids, judged_ids = stale
            # The context judgment reads the merged bank and its conflict records, not the coverage rows: it
            # starts beside this re-check (early-call/1) with the input context_judgment builds below.
            ahead_bank, ahead_conflicts, _ = v3.drop_orphans(S.bank, S.conflicts, intake_conflict_ids)
            st.start_early(X + 'context-0', v3.context_input(ahead_bank, ahead_conflicts, None, None))
            got = judge(X + 'coverage-merge-0', v3.coverage_input(brief, S.bank, goal_ids, judged_ids))
            apply_coverage(S.rows, got['rows'], judged_ids)
    if split_on:
        S.material = out / 'material'
        split_round(S, batches.BatchStages(st, S))
    bank, conflicts, stimuli, basis, rows = S.bank, S.conflicts, S.stimuli, S.basis, S.rows
    reviews, fixes, attempts, restated = S.reviews, S.fixes, S.attempts, S.restated
    if added_tier:
        # a part split of an added question is asked for the same reason (its basis is the original's)
        written.extend(part for s in ledger.get('splits', []) if s['question_id'] in set(written) for part in s['parts'][1:])
    if excluded:
        gone = {q['question_id'] for q in bank['questions']} & excluded
        if gone:
            reason = 'operator-exclusion: ' + exclusions['reason']
            off_questions.extend(q for q in bank['questions'] if q['question_id'] in gone)
            out_of_scope.extend({'question_id': q, 'decision': 'operator_exclusion', 'point_id': None, 'reason': reason} for q in sorted(gone))
            bank, stimuli, basis, reviews = remove_questions(bank, stimuli, basis, reviews, rows, _goals(brief), gone)
            print(f"── 사람이 뺀 문항 {len(gone)}개 ({OPERATOR_EXCLUSIONS}): {', '.join(sorted(gone))}", flush=True)

    # C (review-relations/2): ok questions neither their review nor their coverage evidence ties to a goal go to the
    # supplement once more, now that the review has spoken; a new goal of theirs is judged and placed by B --------
    def merged_map_check():
        value = {k: [x for m in map_checks for x in m[k]] for k in ('relation_checks', 'target_checks', 'direction_checks', 'issues')}
        seen = {}
        for r in value['relation_checks']:
            seen.setdefault(r['relation_id'], r)
        value['relation_checks'] = list(seen.values())
        return value

    if guarded and not serve:
        left = v4.provisional_unplaced(brief, bank, [rows[did] for did in _goals(brief)], merged_map_check(),
                                       [reviews[q['question_id']] for q in bank['questions']],
                                       {q['question_id']: basis[q['question_id']] for q in bank['questions']}, profile,
                                       revision=packet['revision'], title=packet['title'], exam_date=packet['examDate'],
                                       placement=placement)
        # a question left only because its prerequisite is left follows that prerequisite
        late = [u['question_id'] for u in left if not u['reason'].startswith('dependency')]
        if late:
            # The context judgment reads the questions' text and the conflict records. The late round changes neither
            # unless it puts a question out of scope, so the judgment starts beside it (about a minute); if the round
            # does remove a question the input differs at its turn and it is called again as before.
            if st.parallel:
                ahead_bank, ahead_conflicts, _ = v3.drop_orphans(bank, conflicts, intake_conflict_ids)
                st.start_early(X + 'context-0', v3.context_input(ahead_bank, ahead_conflicts, None, None))
            print(f"── 늦은 보충: 검토 뒤에도 지도에 못 붙은 문항 {len(late)}개 → 보충 포인트", flush=True)
            gone = supplement_round(late, '-late')
            reviews = {q: r for q, r in reviews.items() if q not in gone}
            bank = _join_points(bank, brief, rows)

    # context per conflict record (+ one repair), as /3 -------------------------
    def context_judgment(name, conflict_ids=None, question_ids=None):
        nonlocal bank, conflicts
        bank, conflicts, orphans = v3.drop_orphans(bank, conflicts, intake_conflict_ids)
        restated.extend({'stage': name, 'kind': 'orphan_conflict', 'id': cid, 'changed': True} for cid in orphans
                        if not any(r['kind'] == 'orphan_conflict' and r['id'] == cid for r in restated))
        v3.check_integrity(bank, conflicts, stimuli, intake_conflict_ids)
        ctx = v3.context_input(bank, conflicts, conflict_ids, question_ids)
        return st.judged(name, ctx, lambda raw, ctx=ctx: v3.check_context(raw, ctx))
    context_judgments = [context_judgment(X + 'context-0')]
    targets = v3.context_repair_targets(bank, context_judgments[0], attempts)
    if targets:
        ledger.setdefault('contextRepairs', [])
        if not ledger['contextRepairs']:
            ledger['contextRepairs'].append({'stage': X + 'context-0', 'open': v3.context_open(context_judgments[0]), 'targets': targets})
        count_attempts(S, targets)
        notes = v3.context_findings(bank, context_judgments[0], targets)
        code = _bank_findings(bank, source_ids, attempts)
        findings = [{**reviews[q], 'code_findings': [*code.get(q, []), *notes.get(q, [])]} for q in targets]
        # The late supplement and operator exclusions rebind `reviews` to a new dict; fix_round writes the re-reviews
        # into S.reviews, so both go in and come back with it (261124_02: assembly read DM-Q065's pre-fix review).
        S.bank, S.conflicts, S.stimuli, S.basis, S.reviews = bank, conflicts, stimuli, basis, reviews
        fix_round(S, batches.BatchStages(st, S), X + 'fix-context-0', X + 'review-context-1', X + 'coverage-fix-context-0', targets, findings)
        bank, conflicts, stimuli, basis, reviews = S.bank, S.conflicts, S.stimuli, S.basis, S.reviews
        present = {c['conflict_id'] for c in [*bank.get('source_conflicts', []), *conflicts]}
        cited = {q['conflict_id'] for q in bank['questions'] if q.get('conflict_id')} | set(intake_conflict_ids)
        again = sorted(({q['conflict_id'] for q in bank['questions'] if q['question_id'] in set(targets) and q.get('conflict_id')}
                        | (present - {r['conflict_id'] for r in context_judgments[0]['conflicts']})) & cited)
        context_judgments.append(context_judgment(X + 'context-1', again, targets))
    context = v3.context_merge(context_judgments[0], context_judgments[1] if len(context_judgments) == 2 else None, bank, conflicts,
                               ledger['contextRepairs'][0]['targets'] if ledger.get('contextRepairs') else ())

    # notes citations follow the last review's evidence pages, once after every fix (R2, no model call) -------
    alignments = None
    if evidence_on:
        bank, alignments = v4.align_citations(bank, reviews, ledger['reviewEvidence']['sourceId'])
        if alignments:
            print(f"── 인용 쪽 맞춤 {len(alignments)}문항 (검토 근거 쪽으로)", flush=True)

    # assembly (before the medical review) ----------------------------------------
    coverage_rows = [rows[d['direction_id']] for t in brief['targets'] for d in t['directions']]
    review_rows = [reviews[q['question_id']] for q in bank['questions']]
    map_check = merged_map_check()
    summary = ('root-generation/4: coverage (union of answered components), map check without importance, item review and '
               'per-conflict context judgments gathered by studyez_contracts.roots.generation_v4.assessment_raw; no judgment is filled in.')
    raw = v4.assessment_raw(brief, bank, coverage_rows, map_check, review_rows, v3.context_summary(context), summary, placement)
    audit = v4.compile_assessment(brief, bank, v2.envelope(brief, bank, raw), placement)
    basis = {q['question_id']: basis[q['question_id']] for q in bank['questions']}
    doc, placed, proofs = v4.assemble(brief, bank, audit, coverage_rows, basis, profile,
                                      revision=packet['revision'], title=packet['title'], exam_date=packet['examDate'],
                                      placement=placement, presuppositions=presuppositions,
                                      discriminations=discriminations, item_reviews=review_rows,
                                      evidence_source=ledger['reviewEvidence']['sourceId'] if evidence_on else None,
                                      answer_level=level_on, reasons_only=written, exam_floor=exam_floor)
    if exam_floor is not None:
        print(f"── 족보 바닥: 올해 교수 기출 {sum(len(v) for v in exam_floor.values())}쪽 · 그 쪽을 인용한 포인트 "
              f"{len(v4.exam_points(brief, exam_floor))}개 · 그 위의 추가 문항 {len(v4.exam_floor_questions(brief, bank, written, exam_floor))}개 중 "
              f"{len(proofs['importanceWarnings']['examPointFloor'])}개를 Important로 올림", flush=True)
    if added_tier:
        held = [qid for qid, r in proofs['importanceProjection']['table']['questions'].items() if r.get('reasonKindsNotCounted')]
        print(f"── 추가 문항 등급: 추가 출제가 쓴 문항 {len(written)}개 중 {len(held)}개의 임상·구조 근거는 넣는 이유로만 쓰고 "
              f"등급에 세지 않음", flush=True)
    if presuppositions is not None:
        counts = pre.report(presuppositions, doc)
        print(f"── 전제 정리: {counts['presupposed']}개 중 답으로 묻는 과제 있음 {counts['recalledByTask']} · 존재 목표 {counts['existenceGoal']} · "
              f"남음 {len(counts['open'])} · 선행 연결 {counts['prerequisites']}개", flush=True)
    if discriminations is not None:
        counts = dis.report(discriminations, doc, bank)
        print(f"── 역방향 정리: 거꾸로 물 목표 {counts['reversible']}개 중 이미 그렇게 묻던 것 {counts['alreadyAsked']} · "
              f"역방향 목표 {counts['goalsMade']}개 중 문항 생김 {counts['goalsWithTask']} · 남은 연결 {len(counts['open'])} · "
              f"발문이 답을 흘린 문항 {len(counts['answerInStem'])}개", flush=True)
    report_marked(proofs['importanceWarnings'])
    if level_on:
        carried, off = proofs['importanceWarnings']['carriedFloor'], proofs['importanceWarnings']['offLevelExam']
        print(f"── 답 자리: 다른 문항이 발문에 준 연결을 묻는 문항 {len(carried)}개를 그 문항들의 등급으로 올림 · "
              f"족보와 층이 달라 족보 근거를 뺀 문항 {len(off)}개" + (': ' + ', '.join(sorted(off)) if off else ''), flush=True)
        stray = proofs['importanceWarnings']['carriedUnplaced']
        if stray:
            print(f"── 답 자리 경고: 올린 줄기 {len(stray)}개가 과제에 못 들어감(그 위 문항만 학습됨): {', '.join(stray)}", flush=True)
    ready_rows = v4.readiness(brief, coverage_rows, doc)
    covered = sum(1 for r in ready_rows if r['covered'])
    print(f"── 조립 예행: 목표 {len(ready_rows)}개 중 전부 출제됨 {covered}개 · 과제 {len(doc['tasks'])}개 · "
          f"중복으로 합침 {len(placed['mergedDuplicates'])}개 · 목표 없음 {len(placed['unplacedQuestions'])}개", flush=True)
    g.write(out / 'readiness.json', {'rows': ready_rows, **placed, 'importanceWarnings': proofs['importanceWarnings']})
    v3.require(doc['tasks'], '학습 가능한 과제가 0개입니다. 의학 검토 전에 멈춥니다. readiness.json을 보세요.')
    if guarded:
        # D (사용자 결정 2026-11-14 「멈추지 말고 보고」): what B and C could not place is published off the map as before,
        # listed with its reason in readiness.json, the manifest and the admin report; the run does not stop for it.
        left = placed['unplacedQuestions']
        if serve:
            print(f"── 흠 표시하고 서비스: 정답 지적 {sum(1 for f in placed['flagged'] if f['answer'] != 'ok')}개 · "
                  f"모양 지적 {sum(1 for f in placed['flagged'] if f['design'] != 'ok')}개", flush=True)
        print(f"── 검토 밖 배치(범위 점검 판정) {len(placed['coverageFallback'])}개 · 지도에 못 붙고 남은 문항 {len(left)}개"
              + (': ' + ', '.join(f"{u['question_id']}({u['reason'].split(':')[0]})" for u in left[:20]) if left else ''), flush=True)

    # medical (once, medical-final/1) ----------------------------------------------
    clinical_input, _ = v3.medical_parts(bank, v3.context_sent(conflicts, context))
    med_ctx = {'title': packet['title'], 'bank': bank, 'clinicalInput': clinical_input, 'medicalFinal': True}
    st.invoke = _medical_batches(invoke, workers=batches.BATCH_WORKERS if st.parallel else 1)
    medical = st.run('medical-0', med_ctx, lambda raw: validate_checks(raw, bank))
    medical_unreviewed = [{'question_id': r['question_id'], 'reason': r['note'][len(v3.UNREVIEWED_NOTE):]}
                          for r in medical['reviews'] if r['note'].startswith(v3.UNREVIEWED_NOTE)]
    st.retire_legacy()

    st.settle_early()
    snapshot = doc['bank_snapshot']
    result = {'brief': brief, 'document': doc, 'sourceAudit': audit, 'medical': medical,
              'validation': validate_bank(snapshot, source_ids), 'manifest': {
                  'pipelineVersion': POLICY, 'inputHash': packet['inputHash'], 'briefHash': document_hash(brief),
                  'bankHash': document_hash(snapshot), 'model': codex.model_name(model), 'runtimeHash': ledger['identity'],
                  'stages': [{'name': k, **v} for k, v in ledger['stages'].items()],
                  'verdictLedger': ledger['verdictLedger'], 'verdictLedgerHash': document_hash(ledger['verdictLedger']),
                  'addRounds': ledger['addRounds'], 'notReady': v4.not_ready(brief, coverage_rows, review_rows),
                  'offGoalQuestions': [{'question_id': q['question_id'], 'question': q,
                                        'reason': next(d['reason'] for d in out_of_scope if d['question_id'] == q['question_id'])}
                                       for q in off_questions],
                  **({'operatorExclusions': exclusions} if exclusions else {}),
                  'rejectedAtIntake': rejected, 'intakeProjection': intake_changes, 'restatedIgnored': restated,
                  **({'intakeClozeUnits': intake_cloze} if intake_cloze else {}),
                  'supplement': supplement,
                  'supplementPoints': points_doc if supplement or made_points or made_reverse else None,
                  **({'presuppositions': presuppositions} if presuppositions is not None else {}),
                  **({'discriminations': discriminations} if discriminations is not None else {}),
                  'initialBrief': initial_brief, 'initialBank': initial_bank, 'coverage': coverage_rows, 'mapCheck': map_check,
                  'itemReviews': review_rows, 'clinicalContext': context, 'contextJudgments': context_judgments,
                  'medicalUnreviewed': medical_unreviewed, 'readiness': ready_rows, 'clinicalConflicts': conflicts,
                  'visualStimuli': stimuli, 'medicalFinal': True, 'sourceAssessment': raw, 'fixes': fixes,
                  'questionImportance': basis, 'importanceNotes': v4.importance_notes(review_rows),
                  'importanceWarnings': proofs['importanceWarnings'], **placed,
                  **({'bankProjection': proofs['bankProjection']} if proofs['bankProjection'] else {}),
                  'importanceProjection': proofs['importanceProjection'],
                  **({'stageResumes': ledger['stageResumes']} if ledger.get('stageResumes') else {}),
                  **({'reviewRetries': ledger['reviewRetries']} if ledger.get('reviewRetries') else {}),
                  **({'contextRepairs': ledger['contextRepairs']} if ledger.get('contextRepairs') else {}),
                  **({'batchPhases': ledger['batchPhases']} if ledger.get('batchPhases') else {}),
                  **({'reviewEvidence': ledger['reviewEvidence'], 'citationAlignments': alignments} if evidence_on else {}),
                  **({'placement': ledger['placement']} if placement in v4.REVIEW_RULES else {}),
                  **({'answerLevel': ledger['answerLevel']} if level_on else {}),
                  **({'fixKind': ledger['fixKind']} if kinds_on else {}),
                  **({'provisionalTier': ledger['provisionalTier']} if tiers_on else {}),
                  **({'goalScope': ledger['goalScope']} if goal_scope else {}),
                  **({'prerequisiteMoves': moves} if moves_on else {}),
                  **({'addScope': ledger['addScope'], 'skippedAdditions': ledger.get('skippedAdditions', [])} if add_scope else {}),
                  **({'addedTier': ledger['addedTier'], 'addedQuestions': written} if added_tier else {}),
                  **({'examFloor': ledger['examFloor']} if exam_floor is not None else {}),
                  **({'fixScope': ledger['fixScope'], 'fixRefusals': ledger.get('fixRefusals', [])} if scope_on else {}),
                  **({'split': ledger['split'], 'splits': ledger.get('splits', [])} if split_on else {}),
                  **({'derivedPacket': map_tree.public(packet), 'auditOpen': packet['frontStages']['openPoints']}
                     if 'derivedFrom' in packet else {})}}
    v4.validate_result(result, packet)
    g.write(out / 'result.json', result)
    return result
