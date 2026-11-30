"""root-generation/5: the first bank is trusted (docs/changes/2026-11-30-main-quiz-v5).

One pass of each judgment over the independent bank, then the /4 assembly:

    intake → normalize (+ one structural correction) → coverage ∥ map check → item review → context → assemble → medical

There is no add round, no fix round, no supplement, no late supplement, no split and no re-judgment. A question
leaves only by an intake format error, an operator's exclusion or as a true duplicate; a remark of the item review is
recorded and decides nothing (placement `serve`). A defect of the map's relations is reported and does not stop the
run: the map orders the learning and never filters a question.

The run has no ledger switches. The three records it writes into a new ledger (`placement`, `answerLevel`,
`reviewEvidence`) are the fixed properties of the policy that the result check proves from the manifest.

Stage names are `v5-<kind>…`; the runner reads their prompts from content/prompts/learning-links/v5, then v4, then v3.
The execution frame (Stages, the judgment batches, the intake) is /3's and /4's, imported as it is; moving it to a
shared module is a later step of the same change (plan.md)."""
import copy
import json
from pathlib import Path

from studyez_llm import codex
from studyez_contracts.roots import document_hash
from studyez_contracts.roots import generation_v2 as v2
from studyez_contracts.roots import generation_v3 as v3
from studyez_contracts.roots import generation_v4 as v4
from studyez_contracts.roots import generation_v5 as v5
from studyez_contracts.roots import map_tree
from studyez_contracts.roots.automation import validate_checks
from studyez_contracts.bank.validate import validate_bank
from . import connection_batches as batches
from .connection_generate_v3 import Stages, chunks, _join_points, _medical_batches, COVERAGE_CHUNK, REVIEW_BATCH
from .connection_generate_v4 import (_goals, _intake, normalize_input, operator_exclusions, remove_questions, report_marked,
                                     OPERATOR_EXCLUSIONS)

POLICY = v5.POLICY
X = v5.PREFIX


def run(packet, out, model, invoke, resume=None):
    from . import connection_generate as g
    out = Path(out)
    v3.require(packet.get('generationPolicy') == POLICY, 'root-generation/5 packet required')
    sources = g.prepare(packet, out / 'material')
    evidence_notes = v4.evidence_source(sources)
    fresh = {'placement': {'policy': v4.REVIEW_PLACEMENT3}, 'answerLevel': {'policy': v4.ANSWER_LEVEL}}
    if evidence_notes:
        fresh['reviewEvidence'] = {'policy': v4.REVIEW_EVIDENCE, 'sourceId': evidence_notes['source_id']}
    st = Stages(packet, out, model, invoke, resume, policy=POLICY, prompts=v5.PROMPTS, fresh=fresh)
    ledger = st.ledger
    placement = v4.PLACEMENT_RULE[v4.REVIEW_PLACEMENT3]
    evidence_on = 'reviewEvidence' in ledger
    exclusions = operator_exclusions(out)
    excluded = set(exclusions['questions']) if exclusions else set()
    base = normalize_input(packet, sources)
    points_doc = v4.check_points(json.loads(packet['points']))
    profile = points_doc['notebook_profile']

    # the independent bank and its basis --------------------------------------
    bank, stimuli, conflicts, rejected, intake_changes, basis, intake_cloze = _intake(packet, out, keep_integration=True)
    initial_bank = copy.deepcopy(bank)
    intake_conflict_ids = {c['conflict_id'] for c in [*bank.get('source_conflicts', []), *conflicts]}
    print(f"── 접수: 최초 출제 {len(bank['questions'])}문항" + (f" · 형식 오류로 받지 않음 {len(rejected)}개" if rejected else ''), flush=True)

    # normalize (+ one structural correction) ----------------------------------
    def accept_brief(raw):
        v2.validate_shape(raw, v2.BRIEF, 'initial brief2')
        value = v2.blank_target_importance(raw)
        if value['scope']['label'] != packet['title']:
            value = {**value, 'scope': {**value['scope'], 'label': packet['title']}}
        v3.require(raw['sources'] == sources and raw['lecture_id'] == base['lecture_id'], 'Different initial source/lecture')
        return value
    brief = st.run('normalize', base, accept_brief)
    initial_brief = brief
    findings = [*v2.brief_findings(brief), *v4.relation_findings(brief)]
    if findings:
        fixed = st.run(X + 'brief-fix', {'brief': brief, 'errors': findings, 'pages': []},
                       lambda raw: v3.check_brief_fix(raw, {'brief': brief}))
        brief = v2.blank_target_importance(fixed['brief'])
    left = v4.relation_findings(brief)
    if left:
        # The map orders the learning. A goal whose relations are missing or shared is reported; its questions are
        # placed by the last-resort rules of the assembly. /4 stopped the run above a share of such goals.
        print(f"── 지도 관계 경고: 결함 방향 {len(left)}개 ({v4.relation_defect_share(brief):.0%}) — 멈추지 않고 진행. "
              f"예: {'; '.join(left[:3])}", flush=True)

    # coverage (once, the first bank) ∥ map check ------------------------------
    dids = [d['direction_id'] for t in brief['targets'] for d in t['directions']]
    calls = [(f'{X}coverage-0-{k}', ctx, lambda raw, ctx=ctx: v4.check_coverage(raw, ctx['goals'], ctx['questions']))
             for k, ctx in enumerate(v3.coverage_input(brief, bank, part) for part in chunks(dids, COVERAGE_CHUNK))]
    map_ctx = v4.map_check_input(brief)
    calls.append((X + 'map-check-0', map_ctx, lambda raw: v3.check_map_input(raw, map_ctx)))
    values = batches.judgments(st, calls)
    rows = {}
    for value in values[:-1]:
        rows.update({r['direction_id']: r for r in value['rows']})
    map_check = {k: list(values[-1][k]) for k in ('relation_checks', 'target_checks', 'direction_checks', 'issues')}
    bank = _join_points(bank, brief, rows)
    goals = _goals(brief)
    open_goals = [did for did in goals if rows[did]['status'] != 'covered']
    off_map = v4.off_goal(bank, rows.values(), placement)
    print(f"── 범위 판정(1회): 목표 {len(goals)}개 중 다 묻지 않은 목표 {len(open_goals)}개 · 어느 목표에도 안 걸린 문항 {len(off_map)}개 "
          f"(채우지 않음, 목록으로 남김)", flush=True)

    # item review, once ------------------------------------------------------------
    def review_ctx(qids):
        ctx = v4.with_importance(v3.review_input(bank, qids, conflicts), basis)
        if evidence_on:
            ctx['evidence_source'] = evidence_notes
        ctx['map_relations'] = v4.map_relations(brief, [map_check])
        ctx['exam_level'] = True
        return ctx

    by_id = {q['question_id']: q for q in bank['questions']}
    reviews, calls, verdicts = {}, [], ledger['verdictLedger']
    for b, part in enumerate(chunks([q['question_id'] for q in bank['questions']], REVIEW_BATCH)):
        todo = []
        for qid in part:
            again = v3.reusable(verdicts, 'item', qid, v3.item_hash(by_id[qid], bank, conflicts))
            if again is not None:
                reviews[qid] = again
            else:
                todo.append(qid)
        if todo:
            ctx = review_ctx(todo)
            calls.append((f'{X}review-{b}-0', ctx, lambda raw, ctx=ctx: v4.check_review_input(raw, ctx)))
    for (name, _, _), value in zip(calls, batches.judgments(st, calls)):
        for r in value['reviews']:
            reviews[r['question_id']] = r
            entry = v3.ledger_entry('item', r['question_id'], v3.item_hash(by_id[r['question_id']], bank, conflicts), r, name)
            if entry not in verdicts:
                verdicts.append(entry)
    st.save()
    flagged_answer = sum(1 for r in reviews.values() if r['verdict'] != 'ok')
    flagged_design = sum(1 for r in reviews.values() if r['design'] != 'ok')
    print(f"── 검토(1회, 고치지 않음): 문항 {len(reviews)}개 · 정답 지적 {flagged_answer}개 · 모양 지적 {flagged_design}개", flush=True)

    # questions a person took out ---------------------------------------------------
    off_questions, out_of_scope, restated = [], [], []
    gone = {q['question_id'] for q in bank['questions']} & excluded
    if gone:
        reason = 'operator-exclusion: ' + exclusions['reason']
        off_questions.extend(q for q in bank['questions'] if q['question_id'] in gone)
        out_of_scope.extend({'question_id': q, 'decision': 'operator_exclusion', 'point_id': None, 'reason': reason} for q in sorted(gone))
        bank, stimuli, basis, reviews = remove_questions(bank, stimuli, basis, reviews, rows, goals, gone)
        print(f"── 사람이 뺀 문항 {len(gone)}개 ({OPERATOR_EXCLUSIONS}): {', '.join(sorted(gone))}", flush=True)

    # clinical context: one judgment per conflict record, no repair --------------
    bank, conflicts, orphans = v3.drop_orphans(bank, conflicts, intake_conflict_ids)
    restated.extend({'stage': X + 'context-0', 'kind': 'orphan_conflict', 'id': cid, 'changed': True} for cid in orphans)
    v3.check_integrity(bank, conflicts, stimuli, intake_conflict_ids)
    context_ctx = v3.context_input(bank, conflicts, None, None)
    context_judgments = [st.judged(X + 'context-0', context_ctx, lambda raw: v3.check_context(raw, context_ctx))]
    context = v3.context_merge(context_judgments[0], None, bank, conflicts, ())

    # notes citations follow the review's evidence pages (no model call) ------
    alignments = None
    if evidence_on:
        bank, alignments = v4.align_citations(bank, reviews, ledger['reviewEvidence']['sourceId'])
        if alignments:
            print(f"── 인용 쪽 맞춤 {len(alignments)}문항 (검토 근거 쪽으로)", flush=True)

    # assembly: /4's, placement `serve` ----------------------------------------------
    coverage_rows = [rows[d['direction_id']] for t in brief['targets'] for d in t['directions']]
    review_rows = [reviews[q['question_id']] for q in bank['questions']]
    summary = ('root-generation/5: one coverage judgment of the first bank, one map check, one item review and one context '
               'judgment per conflict record, gathered by studyez_contracts.roots.generation_v4.assessment_raw; no judgment is filled in.')
    raw = v4.assessment_raw(brief, bank, coverage_rows, map_check, review_rows, v3.context_summary(context), summary, placement)
    audit = v4.compile_assessment(brief, bank, v2.envelope(brief, bank, raw), placement)
    basis = {q['question_id']: basis[q['question_id']] for q in bank['questions']}
    doc, placed, proofs = v4.assemble(brief, bank, audit, coverage_rows, basis, profile,
                                      revision=packet['revision'], title=packet['title'], exam_date=packet['examDate'],
                                      placement=placement, item_reviews=review_rows,
                                      evidence_source=ledger['reviewEvidence']['sourceId'] if evidence_on else None,
                                      answer_level=True)
    report_marked(proofs['importanceWarnings'])
    ready_rows = v4.readiness(brief, coverage_rows, doc)
    tasked = {t['question_id'] for t in doc['tasks']}
    tiers = {}
    for q in doc['bank_snapshot']['questions']:
        tiers[q.get('tier', '?')] = tiers.get(q.get('tier', '?'), 0) + 1
    print(f"── 조립: 문항 {len(bank['questions'])}개 · 과제 {len(doc['tasks'])}개 · 중복으로 합침 {len(placed['mergedDuplicates'])}개 · "
          f"목표 없음 {len(placed['unplacedQuestions'])}개 · 등급 "
          + ' '.join(f"{t} {tiers[t]}" for t in ('Essential', 'Core', 'Important', 'Optional') if t in tiers), flush=True)
    print(f"── 자리: 검토 밖 배치(범위 판정) {len(placed.get('coverageFallback', []))}개 · 확인 안 된 관계 위 {len(placed.get('uncheckedPlacements', []))}개 · "
          f"마지막 자리 {len(placed.get('lastResortPlacements', []))}개", flush=True)
    left_out = [q['question_id'] for q in bank['questions'] if q['question_id'] not in tasked
                and q['question_id'] not in {m['question_id'] for m in placed['mergedDuplicates']}]
    if left_out:
        print(f"── 경고: 병합이 아닌데 과제가 아닌 문항 {len(left_out)}개: {', '.join(left_out[:20])}", flush=True)
    g.write(out / 'readiness.json', {'rows': ready_rows, **placed, 'importanceWarnings': proofs['importanceWarnings'],
                                     'openGoals': open_goals, 'offMapQuestions': sorted(off_map)})
    v3.require(doc['tasks'], '학습 가능한 과제가 0개입니다. 의학 검토 전에 멈춥니다. readiness.json을 보세요.')

    # medical (once, an opinion) -------------------------------------------------
    source_ids = [s['id'] for s in packet['sources']]
    clinical_input, _ = v3.medical_parts(bank, v3.context_sent(conflicts, context))
    med_ctx = {'title': packet['title'], 'bank': bank, 'clinicalInput': clinical_input, 'medicalFinal': True}
    st.invoke = _medical_batches(invoke, workers=batches.BATCH_WORKERS if st.parallel else 1)
    medical = st.run('medical-0', med_ctx, lambda raw: validate_checks(raw, bank))
    medical_unreviewed = [{'question_id': r['question_id'], 'reason': r['note'][len(v3.UNREVIEWED_NOTE):]}
                          for r in medical['reviews'] if r['note'].startswith(v3.UNREVIEWED_NOTE)]

    st.settle_early()
    snapshot = doc['bank_snapshot']
    result = {'brief': brief, 'document': doc, 'sourceAudit': audit, 'medical': medical,
              'validation': validate_bank(snapshot, source_ids), 'manifest': {
                  'pipelineVersion': POLICY, 'inputHash': packet['inputHash'], 'briefHash': document_hash(brief),
                  'bankHash': document_hash(snapshot), 'model': codex.model_name(model), 'runtimeHash': ledger['identity'],
                  'stages': [{'name': k, **v} for k, v in ledger['stages'].items()],
                  'verdictLedger': ledger['verdictLedger'], 'verdictLedgerHash': document_hash(ledger['verdictLedger']),
                  'addRounds': 0, 'notReady': v4.not_ready(brief, coverage_rows, review_rows),
                  'offGoalQuestions': [{'question_id': q['question_id'], 'question': q,
                                        'reason': next(d['reason'] for d in out_of_scope if d['question_id'] == q['question_id'])}
                                       for q in off_questions],
                  **({'operatorExclusions': exclusions} if exclusions else {}),
                  'rejectedAtIntake': rejected, 'intakeProjection': intake_changes, 'restatedIgnored': restated,
                  **({'intakeClozeUnits': intake_cloze} if intake_cloze else {}),
                  'supplement': [], 'supplementPoints': None,
                  'initialBrief': initial_brief, 'initialBank': initial_bank, 'coverage': coverage_rows, 'mapCheck': map_check,
                  'itemReviews': review_rows, 'clinicalContext': context, 'contextJudgments': context_judgments,
                  'medicalUnreviewed': medical_unreviewed, 'readiness': ready_rows, 'clinicalConflicts': conflicts,
                  'visualStimuli': stimuli, 'medicalFinal': True, 'sourceAssessment': raw, 'fixes': [],
                  'questionImportance': basis, 'importanceNotes': v4.importance_notes(review_rows),
                  'importanceWarnings': proofs['importanceWarnings'], **placed,
                  **({'bankProjection': proofs['bankProjection']} if proofs['bankProjection'] else {}),
                  'importanceProjection': proofs['importanceProjection'],
                  **({'stageResumes': ledger['stageResumes']} if ledger.get('stageResumes') else {}),
                  **({'reviewRetries': ledger['reviewRetries']} if ledger.get('reviewRetries') else {}),
                  **({'batchPhases': ledger['batchPhases']} if ledger.get('batchPhases') else {}),
                  **({'reviewEvidence': ledger['reviewEvidence'], 'citationAlignments': alignments} if evidence_on else {}),
                  'placement': ledger['placement'], 'answerLevel': ledger['answerLevel'],
                  **({'derivedPacket': map_tree.public(packet), 'auditOpen': packet['frontStages']['openPoints']}
                     if 'derivedFrom' in packet else {})}}
    v5.validate_result(result, packet)
    g.write(out / 'result.json', result)
    return result
