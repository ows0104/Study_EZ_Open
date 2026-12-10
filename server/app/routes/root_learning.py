"""Root-learning product API. Legacy question and learner tables are read-only here."""
import copy
import logging
import re
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer
from studyez_contracts.roots import document_hash
from studyez_contracts.roots.media import photo_import
from app.auth import CurrentUser, require_admin, require_approved_user
from app.database import get_db
from app import bank_personal
from app.models import BankFeedback, BankPersonalEdit, Lecture
from app.models.root_learning import RootContent, RootControl, RootSession, RootEvent
from app.root_learning import content, edit_format, light, mine, policy, state, planning

log = logging.getLogger(__name__)
router = APIRouter()
BASE = '/root-learning/lectures/{subject}/{run_id}'
PREPARE_AHEAD = 4


def now():
    return datetime.now(UTC)


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Start(Strict):
    requestId: str = Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')


class StartSession(Start):
    # 사진 반입 판의 문항 순서(2026-11-15 사용자 「처음할 때 랜덤으로 섞어서」). 다른 판은 무시하고 계획 순서 그대로.
    # 없으면(옛 화면) 새 회차는 순서대로, 진행 중 회차는 지금 순서를 그대로 둔다.
    order: Literal['ordered', 'random'] | None = None


def orderable(document):
    """「순서대로/랜덤」을 고를 수 있는 판: 사진 반입 판이고 선행 연결이 없다(섞어도 배우는 길이 안 깨진다)."""
    questions = (document.get('bank_snapshot') or {}).get('questions', [])
    return photo_import(document) and not document.get('prerequisites') and not any(q.get('prerequisites') for q in questions)


def shuffle_seed(user_id, revision, day):
    """랜덤 순서의 seed: 사용자·판·학습일. 같은 날의 시작·이어 풀기·칩 변경·더 풀기가 모두 같은 순서를 쓴다."""
    return document_hash([user_id, revision, day])


def ordered_rest(doc, session, tasks, order):
    """사진 반입 판의 남은 과제를 고른 순서로. 랜덤은 고정 seed 순서, 순서대로는 판 문서의 과제 순서."""
    if order == 'random':
        return planning.shuffled(tasks, shuffle_seed(session.user_id, session.revision, session.day))
    position = {t['task_id']: i for i, t in enumerate(doc.document['tasks'])}
    return sorted(tasks, key=lambda t: position.get(t['task_id'], len(position)))


class Action(Start):
    version: int = Field(ge=0)
    kind: Literal['reveal', 'rate', 'skip', 'exclude', 'map', 'undo']
    attempted: bool = False
    response: str = Field(default='', max_length=10000)
    helped: bool = False
    grade: Literal['missed', 'partial', 'independent'] = 'missed'
    stimulusHashes: list[str] = Field(default_factory=list,max_length=64)
    choicesShown: bool | None = None
    selfRating: Literal['Again', 'Hard', 'Good', 'Easy'] | None = None


class Publication(Strict):
    revision: str = Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')
    reviewed: bool
    enabled: bool
    allowedUsers: list[str] = Field(default_factory=list, max_length=1000)


def active(db, subject, run_id, user):
    if not content.allowed(db, subject, run_id, user):
        raise HTTPException(404, '공개된 Main Quiz 학습 범위가 없습니다.')
    control = db.get(RootControl, (subject, run_id))
    # 그림 바이트를 뺀 사본(light.py, 2026-11-12 저장 방식). 원본 6–12 MB를 요청마다 읽지 않는다.
    # 그림이 필요한 문항 하나는 learner_front·snapshot_question이 되붙인다.
    row = light.revision_row(db, subject, run_id, control.revision)
    if row is None:
        raise HTTPException(404, '검토된 Main Quiz 학습 자료가 없습니다.')
    return row


def checked_session(db, session_id, user):
    row = db.get(RootSession, session_id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, '학습 회차가 없습니다.')
    doc = active(db, row.subject, row.run_id, user)
    if doc.revision != row.revision:
        raise HTTPException(409, '활성 자료 판이 바뀌었습니다. 원래 기록은 보존했습니다. 오늘 학습을 다시 열어 주세요.')
    return row, doc


def current_exam_date(db, row):
    """출제 때 문서에 시험일이 없으면 시간표의 현재 시험일로 보충한다. 문서·기록은 바꾸지 않는다."""
    stored = row.document.get('exam_date')
    if stored:
        return stored
    from app.routes.root_generation import registered_exam_date
    lecture = db.get(Lecture, (row.subject, row.run_id))
    return registered_exam_date(db, lecture) if lecture else None


def with_mine(db, doc, user_id, events):
    """계획·풀이용 (덧붙인 사본, 준비된 과제, 준비 안 된 까닭) — 내 문제(2026-11-15, mine.py)를 붙인다.
    학습률·카드 수·목표 요약은 이것 대신 원래 사본과 `content.availability`를 쓴다(내 문제를 세지 않는다)."""
    available, problems = content.availability(db, doc, user_id)
    return mine.overlay(doc, events, available, problems)


def with_memo(answer, notes, q):
    """답면에 내 뒷면 메모(2026-11-15). 나만 본다."""
    return {**answer, 'memo': notes.get(q['question_id'], '')}


def carried_of(doc):
    """이전 판 (revision, question_id) → 지금 question_id. 가벼운 문서에만 있고 없으면 빈 것(별표는 이 판 것만)."""
    return getattr(doc.document, 'carried_questions', None) or {}


def overview_data(db, row, user, when):
    configured = policy.configured_policy()
    if configured is None:
        return {'revision': row.revision, 'title': row.document['title'], 'policyReady': False,
                'message': '초기 추천·복습 정책 선택 대기', 'summary': None, 'plan': None, 'sessionId': None}
    events = content.events_for(db, row.subject, row.run_id, user.id)
    available, problems = content.availability(db, row, user.id)
    # 내 문제(2026-11-15)는 계획에만 붙는다. 요약·카드 수·칩 개수는 원래 사본과 원래 준비 상태로 센다.
    mine_row, mine_ready, _ = mine.overlay(row, events, available, problems)
    stream = today_stream(db, row, user, when, configured)
    # 오늘 학습 중요도 필터(2026-11-12): only today's plan is filtered; summary and progress keep every task.
    exam_date = current_exam_date(db, row)
    document = {**row.document, 'exam_date': exam_date}
    chosen = content.focus_for(db, row.subject, row.run_id, user.id)
    prereqs = content.focus_prereqs(db, row.subject, row.run_id, user.id)
    unseen_first = content.focus_unseen_first(db, row.subject, row.run_id, user.id)
    tiers = content.task_tiers(mine_row.document, state.personal_tiers(row.document, events))
    narrowed = len(chosen) < len(policy.TIERS)
    # 오늘 학습 이어 풀기(2026-11-14): 칩 조합과 상관없이 오늘 흐름 하나를 이어 푼다. 끝났으면 「더 풀기」(start)가 뒤에 붙인다.
    pending = stream if stream is not None and stream.state['index'] < len(stream.tasks) else None
    focused = {t for t in mine_ready if tiers[t] in chosen} if narrowed else None
    planned = planning.plan({**mine_row.document, 'exam_date': exam_date}, events, mine_ready, when, configured, focus=focused,
                            links=content.existence_links(db, row), prereqs=prereqs, unseen_first=unseen_first)
    counted = {**planned, 'tasks': [t for t in planned['tasks'] if not mine.is_mine(t['task_id'])]}
    # Optional 계산 제외(2026-11-13): 집계만 거른다. available·계획은 그대로다(선행 문항 500 재발 방지).
    skip = content.optional_excluded(db, user.id)
    progress = state.question_progress(document, events, available, when, configured, counted, skip)
    return {'revision': row.revision, 'title': row.document['title'], 'policyReady': True, 'policy': configured,
            'scope': content.learner_scope(row.document),
            # 개념 지도가 없는 판이면 강의 패널이 버튼을 그리지 않는다(2026-12-01-question-map-split R4).
            'conceptMap': row.document.get('concept_map') != 'none',
            'summary': state.summary(document, events, available, when, configured, skip, cards=progress),
            'plan': planned,
            'focus': {'tiers': chosen, 'prereqs': prereqs, 'unseenFirst': unseen_first, 'counts': {name: sum(tiers[t] == name for t in available) for name in policy.TIERS}},
            'questionProgress': progress,
            'sessionId': pending.id if pending else None, 'todayDone': stream.state['index'] if stream is not None else 0,
            # 사진 반입 판이면 시작 화면에 「순서대로/랜덤」을 보인다. 진행 중 회차의 지금 순서도 함께 준다.
            'orderChoice': orderable(row.document),
            'order': (pending.state.get('order', 'ordered') if pending else None),
            'preparationProblems': len(problems)}


def today_stream(db, row, user, when, configured):
    """오늘 학습 흐름(docs/changes/2026-11-14-continuous-today R1): 같은 사용자·강의·판·학습일·정책의 가장 최근 회차.
    칩(focus)을 바꿔도 이 회차의 뒷부분만 다시 고르고, 다 풀면 뒤에 이어 붙인다. 그 전의 오늘 회차들은 기록으로 남는다."""
    sessions = db.scalars(select(RootSession).where(RootSession.user_id == user.id,
        RootSession.subject == row.subject, RootSession.run_id == row.run_id, RootSession.revision == row.revision,
        RootSession.day == policy.study_day(when, configured).isoformat()).order_by(RootSession.created_at.desc())).all()
    # 모아풀기 회차(state.mix, docs/changes/2026-11-18-mix-options R7)는 오늘 학습 흐름이 아니다.
    return next((s for s in sessions if s.policy == configured and not s.state.get('mix')), None)


def replace_tasks(db, stream, tasks, session_state=None):
    """흐름의 과제 목록(과 상태)을 바꾸고 version을 올린다. 평가 저장과 같은 낙관적 잠금이다. 커밋은 부르는 쪽이 한다."""
    values = {'tasks': tasks, 'version': stream.version + 1}
    if session_state is not None:
        values['state'] = session_state
    changed = db.execute(update(RootSession).where(RootSession.id == stream.id, RootSession.version == stream.version)
                         .values(**values))
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, '다른 탭에서 오늘 학습이 바뀌었습니다. 다시 불러오세요.')
    return stream.version + 1


TOUCHED = ('reveal', 'rate', 'skip', 'undo')


def refocus_stream(db, doc, user, when):
    """칩을 바꾸면 오늘 흐름의 안 푼 뒷부분만 새 칩으로 다시 고른다(R2).

    뒷부분은 「오늘 처음부터 이 칩이었다면」의 계획이다: 오늘 푼·연·넘긴 기록을 빼고(학습일 시작 상태) 새 칩으로 계획하고,
    오늘 건드린 과제를 뺀다. 그래서 칩을 껐다 켜면 안 바꾼 것과 같은 목록이 되고, 새 목표 몫도 늘지 않는다.
    앞부분·번호·되돌리기 위치, 답을 연 지금 과제는 그대로다. 「더 풀기」로 늘린 새 목표 몫(extraGoals)은 더한다."""
    configured = policy.configured_policy()
    if configured is None:
        return
    stream = today_stream(db, doc, user, when, configured)
    if stream is None:
        return
    # 다 푼 흐름도 같다: 칩을 줄여 끝났던 흐름은 다시 켜면 남은 것이 돌아오고, 남은 것이 없으면 그대로 끝난 상태다.
    index = stream.state['index']
    keep = list(stream.tasks[:index])
    if index < len(stream.tasks) and stream.tasks[index]['task_id'] in stream.state['reveals']:
        keep.append(stream.tasks[index])
    today = policy.study_day(when, configured)
    events = content.events_for(db, doc.subject, doc.run_id, user.id)
    touched_today = [e for e in events if e['kind'] in TOUCHED and policy.study_day(policy.instant(e['at']), configured) == today]
    touched_ids = {e['id'] for e in touched_today}
    morning = [e for e in events if e['id'] not in touched_ids]
    seen = {t['task_id'] for t in keep} | {e['payload'].get('task_id') for e in touched_today if e['revision'] == doc.revision}
    mine_doc, available, _ = with_mine(db, doc, user.id, events)
    document = {**mine_doc.document, 'exam_date': current_exam_date(db, doc)}
    chosen = content.focus_for(db, doc.subject, doc.run_id, user.id)
    prereqs = content.focus_prereqs(db, doc.subject, doc.run_id, user.id)
    unseen_first = content.focus_unseen_first(db, doc.subject, doc.run_id, user.id)
    tiers = content.task_tiers(mine_doc.document, state.personal_tiers(doc.document, events))
    focused = {t for t in available if tiers[t] in chosen} if len(chosen) < len(policy.TIERS) else None
    links = content.existence_links(db, doc)
    planned = planning.plan(document, morning, available, when, configured, focus=focused, links=links, prereqs=prereqs,
                            unseen_first=unseen_first)
    if stream.state.get('extraGoals'):
        planned = planning.plan(document, morning, available, when, configured, focus=focused, links=links, prereqs=prereqs,
                                new_goals=planned['newGoalQuota'] + stream.state['extraGoals'], unseen_first=unseen_first)
    rest = [t for t in planned['tasks'] if t['task_id'] not in seen]
    if stream.state.get('order') == 'random' and orderable(doc.document):
        rest = ordered_rest(doc, stream, rest, 'random')
    tasks = keep + rest
    if tasks != stream.tasks:
        replace_tasks(db, stream, tasks)


@router.get('/main-quiz/lectures/{subject}/{run_id}/entry')
def main_quiz_entry(subject: str, run_id: str, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    """Read-only dispatch; publication/account/stop guards remain authoritative."""
    if not db.get(Lecture, (subject, run_id)):
        raise HTTPException(404, '강의가 없습니다.')
    if content.allowed(db, subject, run_id, user):
        control = db.get(RootControl, (subject, run_id))
        row = light.revision_row(db, subject, run_id, control.revision)
        if row is not None:
            return {'mode': 'structured', 'overview': overview_data(db, row, user, now())}
    return {'mode': 'legacy'}


def wanted_lectures(values):
    """`과목/runId` 목록 → 키 집합. runId에는 `/`가 없어 마지막 `/`에서 나눈다. 모양이 틀린 값은 버린다."""
    keys = set()
    for value in values:
        subject, _, run_id = value.rpartition('/')
        if subject and run_id:
            keys.add((subject, run_id))
    return keys


@router.get('/root-learning')
def catalog(lecture: list[str] = Query([]), user: CurrentUser = Depends(require_approved_user),
            db: Session = Depends(get_db)):
    """열린 Main-Quiz 강의마다 overview_data. 강의 하나에 약 0.2 s라, 전부 세면 강의 수만큼 늘었다
    (운영 11-23 중앙값 8.1 s, 42편). 강의 목록은 고른 블럭의 강의만 `lecture=과목/runId`로 묻는다
    (docs/changes/2026-11-24-lecture-list-block-scope). 인자가 없으면 전부다."""
    rows = []
    wanted = wanted_lectures(lecture) if lecture else None
    if content.globally_enabled() and wanted != set():
        keys = [(c.subject, c.run_id) for c in db.scalars(select(RootControl).where(RootControl.enabled.is_(True)))
                if (wanted is None or (c.subject, c.run_id) in wanted) and content.allowed(db, c.subject, c.run_id, user)]
        # 그림 바이트를 뺀 판별 사본(light.py). 요약·계획 계산은 그림을 읽지 않는다.
        docs = light.current_rows(db, keys)
        for key in keys:
            row = docs.get(key)
            if row is None:
                continue
            try:
                rows.append({'subject': row.subject, 'runId': row.run_id, **overview_data(db, row, user, now())})
            except Exception:
                # 한 강의의 계획 계산 실패가 목록 전체를 500으로 만들었다(2026-11-12 운영). 그 강의만 뺀다 —
                # 화면은 시간표의 학습률(mastery)로 그린다. 그 강의를 열면 원래 오류가 그대로 보인다.
                log.exception('Main-Quiz 목록 요약 실패 %s/%s', *key)
    return {'lectures': rows, 'canManage': user.manages}


@router.get(BASE)
def overview(subject: str, run_id: str, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    return overview_data(db, active(db, subject, run_id, user), user, now())


@router.get('/admin' + BASE)
def versions(subject: str, run_id: str, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    # Each revision's document carries the whole bank snapshot; the list needs only its title.
    rows = db.execute(select(RootContent.revision, RootContent.document['title'].as_string(), RootContent.reviewed,
                             RootContent.digest).where(RootContent.subject == subject, RootContent.run_id == run_id)
                      .order_by(RootContent.created_at.desc())).all()
    control = db.get(RootControl, (subject, run_id))
    return {'versions': [{'revision': revision, 'title': title, 'reviewed': reviewed, 'digest': digest}
                         for revision, title, reviewed, digest in rows], 'enabled': bool(control and control.enabled),
            'activeRevision': control.revision if control else None}


@router.post('/admin' + BASE)
def register(subject: str, run_id: str, payload: dict, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.get(Lecture, (subject, run_id)):
        raise HTTPException(404, '강의가 없습니다.')
    try:
        doc = content.validate_registration(db, subject, run_id, payload)
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(422, str(error))
    old = db.get(RootContent, (subject, run_id, doc['revision']))
    digest = document_hash(doc)
    if old:
        if old.digest != digest:
            raise HTTPException(409, '같은 판의 내용은 변경할 수 없습니다. 새 판을 등록하세요.')
        return {'revision': old.revision, 'digest': old.digest}
    db.add(RootContent(subject=subject, run_id=run_id, revision=doc['revision'], document=doc, digest=digest, reviewed=False))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '동시에 등록되었습니다. 판 목록을 다시 조회하세요.')
    return {'revision': doc['revision'], 'digest': digest}


@router.put('/admin' + BASE + '/publication')
def publish(subject: str, run_id: str, payload: Publication, user: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    lecture = db.get(Lecture, (subject, run_id))
    if not lecture:
        raise HTTPException(404, '강의가 없습니다.')
    db.refresh(lecture, with_for_update=True)
    row = db.get(RootContent, (subject, run_id, payload.revision))
    if not row:
        raise HTTPException(404, '등록된 판이 없습니다.')
    if payload.enabled and (not payload.reviewed or row.document['review']['provenance']['status'] != 'reviewed' or not row.document['tasks']):
        raise HTTPException(409, '내용 검토 기록과 준비된 과제를 확인한 판만 활성화할 수 있습니다.')
    # Recheck equivalence and current shared-bank identity at publication time.
    if payload.enabled:
        try:
            content.validate_registration(db, subject, run_id, row.document)
        except ValueError as error:
            raise HTTPException(409, str(error))
    row.reviewed = payload.reviewed
    control = db.get(RootControl, (subject, run_id))
    if not control:
        control = RootControl(subject=subject, run_id=run_id)
        db.add(control)
    control.revision, control.enabled, control.allowed_users = row.revision, payload.enabled, payload.allowedUsers
    db.add(RootEvent(user_id=user.id, request_id=str(uuid4()), session_id='', subject=subject, run_id=run_id,
        revision=row.revision, kind='publication', payload=payload.model_dump(),
        result={'enabled': payload.enabled, 'revision': row.revision}))
    db.commit()
    return {'enabled': control.enabled, 'revision': control.revision}


RANGE = re.compile(r'^bytes=(\d*)-(\d*)$')
# (subject, run_id, revision, source_id) -> (source record, byte size). A reviewed revision's
# document is immutable and its sources are pinned by sha256, so the frozen file for one key
# never changes. PDF.js asks for many byte ranges per page; each one reloaded the whole
# document JSON, the generation row and an R2 HEAD (about 0.7 s apiece in production).
_SOURCES = {}


def frozen_source(db, subject, run_id, user, source_id, storage):
    if not content.allowed(db, subject, run_id, user):
        raise HTTPException(404, '공개된 뿌리 학습 범위가 없습니다.')
    control = db.get(RootControl, (subject, run_id))
    key = (subject, run_id, control.revision, source_id)
    cached = _SOURCES.get(key)
    if cached:
        return cached
    from app.root_learning.evidence import frozen_pdf
    doc = active(db, subject, run_id, user)
    source = frozen_pdf(doc, active_generation(db, doc, light=True), source_id)
    if source is None:
        raise HTTPException(404, '참고 자료가 없습니다.')
    head = storage.head(source['snapshotKey'])
    if head is None:
        raise HTTPException(404, '참고 자료 파일이 저장소에 없습니다.')
    if len(_SOURCES) >= 64:
        _SOURCES.clear()
    _SOURCES[key] = cached = (source, int(head['ContentLength']))
    return cached


@router.get(BASE + '/sources/{source_id}')
def read_source(subject: str, run_id: str, source_id: str, range_header: str | None = Header(None, alias='Range'),
                user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    """Read-only stream of the frozen reference PDF for PDF.js (R2 has no CORS rule).

    Same audience as the signed 원본 링크: users allowed to study the active revision.
    Supports a single byte range so the viewer only pulls the pages it draws."""
    from app.storage import ObjectStorage
    storage = ObjectStorage()
    source, size = frozen_source(db, subject, run_id, user, source_id, storage)
    headers = {'Accept-Ranges': 'bytes', 'Cache-Control': 'private, max-age=3600', 'ETag': f'"{source["sha256"]}"'}
    span = None
    if range_header:
        match = RANGE.match(range_header.strip())
        if not match or match.groups() == ('', ''):
            raise HTTPException(416, '잘못된 범위 요청입니다.', headers={'Content-Range': f'bytes */{size}'})
        first, last = match.groups()
        start, end = (size - int(last), size - 1) if first == '' else (int(first), min(int(last), size - 1) if last else size - 1)
        start = max(start, 0)
        if size == 0 or start > end or start >= size:
            raise HTTPException(416, '잘못된 범위 요청입니다.', headers={'Content-Range': f'bytes */{size}'})
        span = (start, end)
    opened = storage.open_stream(source['snapshotKey'], byte_range=span)
    if opened is None:
        raise HTTPException(404, '참고 자료 파일이 저장소에 없습니다.')
    chunks, length = opened
    headers['Content-Length'] = str(length)
    if span:
        headers['Content-Range'] = f'bytes {span[0]}-{span[1]}/{size}'
    return StreamingResponse(chunks, status_code=206 if span else 200, media_type='application/pdf', headers=headers)


@router.post(BASE + '/sessions')
def start(subject: str, run_id: str, payload: StartSession, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    row = active(db, subject, run_id, user)
    request = payload.model_dump(exclude_none=True)   # 순서를 안 고른 요청은 예전과 같은 모양
    previous = db.get(RootEvent, (user.id, payload.requestId))
    if previous:
        if (previous.kind, previous.subject, previous.run_id, previous.payload.get('_request')) != ('start', subject, run_id, request):
            raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
        return previous.result
    when = now()
    info = overview_data(db, row, user, when)
    if not info['policyReady']:
        raise HTTPException(409, info['message'])
    existing = db.get(RootSession, info['sessionId']) if info['sessionId'] else None
    stream = None if existing else today_stream(db, row, user, when, info['policy'])
    version = None
    photo = orderable(row.document)
    if existing:
        session = existing
        # 이어 풀 때 순서를 바꿨으면 아직 안 푼 뒷부분만 다시 놓는다. 앞부분·답을 연 지금 문항·되돌리기 위치는 그대로.
        if photo and payload.order and payload.order != existing.state.get('order', 'ordered'):
            index = existing.state['index']
            cut = index + (1 if index < len(existing.tasks) and existing.tasks[index]['task_id'] in existing.state['reveals'] else 0)
            tasks = existing.tasks[:cut] + ordered_rest(row, existing, existing.tasks[cut:], payload.order)
            version = replace_tasks(db, existing, tasks, {**existing.state, 'order': payload.order})
    elif stream is not None:
        # 더 풀기(R3): 다 푼 오늘 흐름 뒤에 지금 칩의 새 계획을 붙인다. 이미 흐름에 있는 과제는 다시 넣지 않는다.
        seen = {t['task_id'] for t in stream.tasks}
        extra = [t for t in info['plan']['tasks'] if t['task_id'] not in seen]
        if not extra:
            raise HTTPException(409, '오늘 더 풀 과제가 없습니다.')
        session = stream
        grown = {**stream.state, 'extraGoals': stream.state.get('extraGoals', 0) + info['plan']['newGoalQuota']}
        if photo:
            grown['order'] = payload.order or stream.state.get('order', 'ordered')
            extra = ordered_rest(row, stream, extra, grown['order'])
        version = replace_tasks(db, stream, stream.tasks + extra, grown)
    else:
        tasks = info['plan']['tasks']
        if not tasks:
            raise HTTPException(409, '오늘 추천할 준비된 과제가 없습니다. 남은 범위와 준비 상태를 확인하세요.')
        day = policy.study_day(when, info['policy']).isoformat()
        # A map opened earlier this study day without a session already showed answers (lecture_map).
        seen = db.get(RootEvent, (user.id, map_view_id(subject, run_id, row.revision, day))) is not None
        fresh = {'index': 0, 'reveals': {}, 'mapSeen': seen, 'undo': None, 'exposedRelations': []}
        key = [user.id, subject, run_id, row.revision, day, info['policy'], tasks]
        # Every tier chosen: the former state and session ID exactly. A narrowed choice is its own session.
        if len(info['focus']['tiers']) < len(policy.TIERS):
            fresh['focus'] = info['focus']['tiers']
            key.append({'focus': info['focus']['tiers']})
            # 선행 문항 미포함(2026-11-18-prereq-toggle)은 다른 회차다. 기본(포함)은 예전 ID 그대로.
            if not info['focus'].get('prereqs', True):
                fresh['prereqs'] = False
                key.append({'prereqs': False})
        if photo and payload.order == 'random':
            # 랜덤 회차는 순서대로 회차와 다른 회차다. seed는 사용자·판·학습일 — 같은 날 다시 시작해도 같은 순서.
            key.append({'order': 'random'})
            fresh['order'] = 'random'
            tasks = planning.shuffled(tasks, shuffle_seed(user.id, row.revision, day))
        elif photo:
            # 순서대로 = 판 문서의 과제 순서(사진 판은 강의 순서대로 엮었다: 병리 1 → 병리 2 → 실습).
            tasks = ordered_rest(row, None, tasks, 'ordered')
        key[6] = tasks   # key = [user, subject, run, revision, day, policy, tasks, …]
        identity = document_hash(key)
        session = db.get(RootSession, identity)
        if session is None:
            session = RootSession(id=identity, user_id=user.id, subject=subject, run_id=run_id,
                revision=row.revision, day=day, policy=info['policy'], tasks=tasks, state=fresh, version=0)
            db.add(session)
        elif session.state['index'] >= len(session.tasks):
            raise HTTPException(409, '같은 오늘 목록은 이미 끝났습니다. 추가 과제가 생기면 다시 계획합니다.')
    result = {'sessionId': session.id, 'version': session.version if version is None else version}
    db.add(RootEvent(user_id=user.id, request_id=payload.requestId, session_id=session.id,
        subject=subject, run_id=run_id, revision=row.revision, kind='start', payload={'_request': request}, result=result, created_at=when))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '다른 탭에서 시작되었습니다. 다시 불러오세요.')
    return result


def project_session(db, row, doc, user, when):
    events = content.events_for(db, row.subject, row.run_id, user.id)
    available, problems = content.availability(db, doc, user.id)
    mine_doc, ready, problems = mine.overlay(doc, events, available, problems)
    index = row.state['index']
    task = row.tasks[index] if index < len(row.tasks) else None
    expired = row.day != policy.study_day(when, row.policy).isoformat()
    blocked = '학습일이 바뀌었습니다. 오늘 학습을 다시 계획하세요.' if expired else problems.get(task['task_id']) if task else None
    out = {'sessionId': row.id, 'revision': row.revision, 'version': row.version, 'day': row.day, 'policy': row.policy,
           'position': index, 'count': len(row.tasks), 'finished': task is None, 'blocked': blocked,
           'canUndo': bool(undo_stack(row.state)) and not expired, 'mapSeen': row.state['mapSeen'], 'task': None,
           'mineEnabled': state.per_task(doc.document),
           'summary': state.summary(doc.document, events, available, when, row.policy,
                                    content.optional_excluded(db, user.id))}
    if task and task['task_id'] in ready and not expired:
        q = content.question(mine_doc.document, task)
        shown = content.with_tier(with_personal(q, personal_edits(db, doc, user.id)), state.personal_tiers(doc.document, events))
        reveal = row.state['reveals'].get(task['task_id'])
        out['task'] = {'id': task['task_id'], 'question': learner_front(doc, shown, db, user.id),
                       'answer': with_memo(revealed_answer(db, doc, shown), mine.memos(events, doc.revision), q) if reveal else None,
                       'starred': q['question_id'] in mine.stars(events, doc.revision, carried_of(doc)),
                       'response': reveal['response'] if reveal else None,
                       'attempted': reveal['attempted'] if reveal else None,
                       'helped': row.state['mapSeen'] or (reveal['helped'] if reveal else prior_exposure(doc.document, task, q, row.state)),
                       'prerequisite': is_prerequisite(task)}
    return out


def is_prerequisite(task):
    """이 과제가 뒤 과제의 선행이라 오늘 목록에 들어왔는가(order_plan의 「명시적 선행 문항」). 풀이 화면에 「선행 문항」으로 보인다
    (docs/changes/2026-11-16-prereq-question-only)."""
    return task.get('reason') == '명시적 선행 문항'


def active_generation(db, doc, *, light=True):
    """The revision's generation record without its large result/web_response JSON (both deferred).
    Learner paths read only packet/web_dispatch (source snapshots) and the review notes, which
    revealed_answer takes from review_notes (extracted once per record). `light` is kept for callers."""
    from app.models.root_generation import RootGeneration
    query = select(RootGeneration).where(RootGeneration.subject == doc.subject,
        RootGeneration.run_id == doc.run_id, RootGeneration.result_digest.is_not(None),
        RootGeneration.packet['revision'].as_string()==doc.revision)
    query = query.options(defer(RootGeneration.result), defer(RootGeneration.web_response))
    return db.scalars(query).first()


_UNSET = object()


# ── 문제 수정·제보 (2026-11-08) ──────────────────────────────────────────────
# 기존 Quiz Bank와 같은 표를 쓴다: 개인 수정본은 bank_personal_edit(내 계정에만), 제보는 bank_feedback.
# 개인 수정은 문제은행 없이 선 판(standalone)에만 적용한다. 문제은행과 연결된 판은 기존 규칙상 개인 수정본이 있으면
# 그 과제를 연결 미확인으로 막으므로(content.availability) 여기서는 제보만 받는다.

def learner_front(doc, q, db=None, user_id=None):
    """Question front plus the target retention new ratings aim for (Quiz Bank 「목표 N%」).
    user_id: 선지(root-mcq/2)가 이번에 보일 오답을 고르는 씨앗(사용자·문항·학습일, 2026-11-14 choices-merge)."""
    plans = {p['concept_id']: p for p in doc.document['bank_snapshot'].get('retrieval_plan', [])}
    personal = q['tier'] if q.get('personalTier') else None
    target = policy.target_retention(q, plans.get(q.get('concept_id')), policy.target_parameters(), personal)
    from app.root_learning import choices, mcq
    # 단답·나열 「선지 보기」(2026-11-12)·객관식 모드(2026-11-14): 이 판·이 문항 글에 맞는 선지가 있을 때만 붙는다.
    shown = light.hydrate(db, doc, q) if db is not None else q
    front = {**content.front(shown), 'targetMastery': target}
    if not mcq.current(db, doc):   # 새 선지(root-mcq/2)가 있는 판은 예전 「선지 보기」를 쓰지 않는다(2026-11-14 choices-merge)
        front = choices.attach_front(db, doc, q, front)
    return mcq.attach_front(db, doc, q, front, user_id=user_id, when=now())


def personal_editable(doc):
    return doc.document['bank_source'] == 'standalone'


def personal_edits(db, doc, user_id):
    if not personal_editable(doc):
        return {}
    return {e.question_id: e for e in db.scalars(select(BankPersonalEdit).where(
        BankPersonalEdit.user_id == user_id, BankPersonalEdit.subject == doc.subject,
        BankPersonalEdit.run_id == doc.run_id))}


def with_personal(q, edits):
    return bank_personal.apply_edit(q, edits.get(q['question_id']))


def feedback_build(doc):
    """bank_feedback.build_id(64자)에 Main-Quiz 판을 적는다. 관리자 신고함이 이 값으로 문면과 옛 판을 가른다."""
    return ('root:' + doc.revision)[:64]


def snapshot_question(db, doc, question_id):
    """원본 그대로의 문항(그림 포함). 개인 수정의 `revision`·`same_source`와 제보의 원문이 문항 전체로 비교·보관한다."""
    q = next((q for q in doc.document['bank_snapshot']['questions'] if q['question_id'] == question_id), None)
    if q is None:
        raise HTTPException(404, '문항을 찾을 수 없습니다.')
    return light.hydrate(db, doc, q)


class RootPersonalEdit(Strict):
    action: Literal['save', 'reset'] = 'save'
    revision: str = Field(min_length=64, max_length=64)
    question: str = Field(min_length=1, max_length=12000)
    # 형식을 바꾸면(structure) 빈칸·객관식처럼 서버가 정답 글을 채우므로 빈 값을 받는다. 글만 고칠 때는 아래에서 막는다.
    answer: str = Field(default='', max_length=12000)
    report: bool = False
    category: str = Field(default='content', max_length=16)
    comment: str = Field(default='', max_length=2000)
    structure: edit_format.Structure | None = None


@router.get(BASE + '/questions/{question_id}/personal')
def read_personal(subject: str, run_id: str, question_id: str, user: CurrentUser = Depends(require_approved_user),
                  db: Session = Depends(get_db)):
    doc = active(db, subject, run_id, user)
    original = snapshot_question(db, doc, question_id)
    edit = db.get(BankPersonalEdit, (user.id, subject, run_id, question_id)) if personal_editable(doc) else None
    valid = edit is not None and bank_personal.same_source(edit.original, original)
    current = bank_personal.apply_edit(original, edit) if valid else original
    # 형식 바꾸기(2026-11-17): 수정 가능한 판만 여섯 형식을 고른다. 원래 형식이 그 밖이면 글만 고친다.
    formats = list(edit_format.FORMATS) if personal_editable(doc) and original.get('format', 'basic') in edit_format.FORMATS else []
    return {'original': edit_format.shape(original), 'draft': edit_format.shape(current),
            'edited': valid, 'comment': edit.comment if valid else '', 'revision': bank_personal.revision(original),
            'personalAdded': False, 'editable': personal_editable(doc), 'formats': formats}


@router.put(BASE + '/questions/{question_id}/personal')
def save_personal(subject: str, run_id: str, question_id: str, payload: RootPersonalEdit,
                  user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    from app.routes.bank_api.feedback import FEEDBACK_CATEGORIES
    if payload.category not in FEEDBACK_CATEGORIES:
        raise HTTPException(422, '제보 유형을 확인하세요.')
    doc = active(db, subject, run_id, user)
    original = snapshot_question(db, doc, question_id)
    if payload.revision != bank_personal.revision(original):
        raise HTTPException(409, '문항이 바뀌었습니다. 수정창을 다시 열어 주세요.')
    question, answer = payload.question.strip(), payload.answer.strip()
    structure = None
    original_format = original.get('format', 'basic')
    if payload.action == 'save' and payload.structure and payload.structure.format != original_format:
        if original_format not in edit_format.FORMATS:
            raise HTTPException(422, '이 문항은 형식을 바꿀 수 없습니다.')
        structure, answer = edit_format.build(payload.structure, question, answer)
    if not question or not answer:
        raise HTTPException(422, '발문과 정답을 비워 둘 수 없습니다.')
    changed = question != original['question'] or answer != original['answer'] or structure is not None
    editable = personal_editable(doc)
    if changed and not editable:
        raise HTTPException(409, '이 Main-Quiz는 문제은행과 연결된 판이라 개인 수정은 할 수 없습니다. 제보만 보낼 수 있습니다.')
    comment = payload.comment.strip()
    edit = db.get(BankPersonalEdit, (user.id, subject, run_id, question_id)) if editable else None
    if editable:
        if payload.action == 'reset' or (not changed and not comment):
            if edit:
                db.delete(edit)
                edit = None
        else:
            if edit is None:
                edit = BankPersonalEdit(user_id=user.id, subject=subject, run_id=run_id, question_id=question_id)
                db.add(edit)
            edit.original, edit.question, edit.answer, edit.comment = original, question, answer, comment
            edit.structure = structure
    reported = payload.action == 'save'
    if reported:
        correction = None
        note = comment
        if changed:
            kind = f"\n형식: {edit_format.LABELS[original_format]} → {edit_format.LABELS[structure['format']]}" if structure else ''
            note += f"\n\n[개인 수정 제안]{kind}\n발문: {question}\n정답: {answer}"
            correction = {'original': original, 'proposed': {'question': question, 'answer': answer, **(structure or {})},
                          'changedFields': [k for k, v in (('question', question), ('answer', answer)) if v != original[k]]
                                           + (['format'] if structure else [])}
        db.add(BankFeedback(user_id=user.id, subject=subject, run_id=run_id, build_id=feedback_build(doc),
                            question_id=question_id, category=payload.category, comment=note.strip(),
                            highlighted=payload.report, correction=correction))
    db.commit()
    current = content.with_tier(bank_personal.apply_edit(original, edit), content.tiers_for(db, doc, user.id))
    notes = mine.memos(content.events_for(db, subject, run_id, user.id), doc.revision)
    return {'question': learner_front(doc, current, db, user.id),
            'answer': with_memo(revealed_answer(db, doc, current), notes, current),
            'reported': reported, 'highlighted': reported and payload.report}


# ── 내 중요도 (2026-11-09) ──────────────────────────────────────────────────
# Quiz Bank 풀이의 「내 중요도」와 같은 선택. 내 계정·이 판에만 적용하고 append-only root_event(kind='tier')로
# 남긴다(표 추가 없음). 그 문항의 목표 기억률을 바꾼다(Quiz Bank target_for): state.replay · policy.target_retention.
# 목표 기억률 간격은 이 기능과 함께 들어온 새 평가(roots-four-rating/2)에만 적용한다.

class RootTier(Start):
    tier: Literal['Essential', 'Core', 'Important', 'Optional'] | None


@router.put(BASE + '/questions/{question_id}/tier')
def save_tier(subject: str, run_id: str, question_id: str, payload: RootTier,
              user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    doc = active(db, subject, run_id, user)
    original = snapshot_question(db, doc, question_id)
    request = payload.model_dump()
    previous = db.get(RootEvent, (user.id, payload.requestId))
    if previous:
        if previous.kind != 'tier' or previous.payload.get('_request') != {**request, 'question_id': question_id}:
            raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
        return previous.result
    base = content.original_tier(original)
    chosen = None if payload.tier == (base or 'Core') else payload.tier
    when = now()
    events = content.events_for(db, subject, run_id, user.id)
    data = {'_request': {**request, 'question_id': question_id}, 'question_id': question_id, 'tier': chosen,
            'originalTier': base, 'tierPolicy': policy.TIER_POLICY, 'seq': 1 + sum(e['kind'] == 'tier' for e in events)}
    events.append({'id': payload.requestId, 'revision': doc.revision, 'kind': 'tier', 'payload': data, 'at': when})
    current = content.with_tier(with_personal(original, personal_edits(db, doc, user.id)),
                                state.personal_tiers(doc.document, events))
    questions = {t['task_id']: t['question_id'] for t in doc.document['tasks']}
    # Only target-scheduled ratings move with the tier; earlier ones keep their own schedule.
    rescheduled = any(e['kind'] == 'rate' and e['revision'] == doc.revision and e['payload'].get('targetParameters')
                      and questions.get(e['payload'].get('task_id')) == question_id for e in events)
    result = {'question': learner_front(doc, current, db, user.id), 'rescheduled': rescheduled}
    db.add(RootEvent(user_id=user.id, request_id=payload.requestId, session_id='', subject=subject, run_id=run_id,
                     revision=doc.revision, kind='tier', payload=data, result=result, created_at=when))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '동시 요청이 있습니다. 다시 시도하세요.')
    return result


# ── 내 문제와 뒷면 메모 (2026-11-15) ────────────────────────────────────────
# docs/changes/2026-11-15-root-personal-questions. 내 계정·이 판에만. append-only root_event(kind='mine'·'memo'),
# 표 추가 없음. 내 문제는 기준 문항 옆(같은 방향)에서 복습 일정을 받고 학습률·카드 수에는 세지 않는다(mine.py).
# 원본 문항·기록은 건드리지 않으므로 문제은행과 연결된 판에서도 만들 수 있다.

class MineText(Start):
    question: str = Field(min_length=1, max_length=mine.TEXT_LIMIT)
    answer: str = Field(min_length=1, max_length=mine.TEXT_LIMIT)
    explanation: str = Field(default='', max_length=mine.TEXT_LIMIT)


class MineCreate(MineText):
    anchorQuestionId: str = Field(min_length=1, max_length=128)
    copied: bool = Field(default=False, alias='copy')  # 「복사해서 고치기」(BaseModel.copy와 이름이 겹쳐 별칭)


class MineSave(Start):
    action: Literal['save', 'delete'] = 'save'
    question: str = Field(default='', max_length=mine.TEXT_LIMIT)
    answer: str = Field(default='', max_length=mine.TEXT_LIMIT)
    explanation: str = Field(default='', max_length=mine.TEXT_LIMIT)


class Memo(Start):
    text: str = Field(default='', max_length=mine.MEMO_LIMIT)


def replayed(db, user, request_id, kind, request):
    """같은 requestId의 재전송은 처음 결과를, 다른 작업이면 409."""
    previous = db.get(RootEvent, (user.id, request_id))
    if previous is None:
        return None
    if previous.kind != kind or previous.payload.get('_request') != request:
        raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
    return previous.result


def mine_enabled(doc):
    if not state.per_task(doc.document):
        raise HTTPException(409, '이 Main-Quiz 판은 아직 내 문제를 지원하지 않습니다. 메모는 쓸 수 있습니다.')


def visible_question(db, doc, user_id, events, question_id):
    """내게 보이는 문항(개인 수정·내 중요도·내 문제 포함). 판에 없으면 404."""
    live, _ = mine.current(events, doc.revision)
    if mine.is_mine(question_id):
        p = live.get(question_id)
        if p is None:
            raise HTTPException(404, '내 문제를 찾을 수 없습니다.')
        return mine.question_of(p)
    q = next((q for q in doc.document['bank_snapshot']['questions'] if q['question_id'] == question_id), None)
    if q is None:
        raise HTTPException(404, '문항을 찾을 수 없습니다.')
    return content.with_tier(with_personal(q, personal_edits(db, doc, user_id)), state.personal_tiers(doc.document, events))


def mine_text(payload):
    question, answer = payload.question.strip(), payload.answer.strip()
    if not question or not answer:
        raise HTTPException(422, '발문과 정답을 비워 둘 수 없습니다.')
    return {'question': question, 'answer': answer, 'explanation': payload.explanation.strip()}


def store_mine(db, doc, user, request_id, kind, data, result, when):
    db.add(RootEvent(user_id=user.id, request_id=request_id, session_id='', subject=doc.subject, run_id=doc.run_id,
                     revision=doc.revision, kind=kind, payload=data, result=result, created_at=when))
    db.flush()
    if kind == 'mine':
        # 오늘 흐름의 안 푼 뒷부분을 다시 고른다(칩 바꿀 때와 같다): 새 내 문제가 붙고 지운 것은 빠진다.
        refocus_stream(db, doc, user, when)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '동시 요청이 있습니다. 다시 시도하세요.')
    return result


@router.get(BASE + '/questions/{question_id}/mine-draft')
def read_mine_draft(subject: str, run_id: str, question_id: str, user: CurrentUser = Depends(require_approved_user),
                    db: Session = Depends(get_db)):
    """내 문제면 그 글, 아니면 복사에 쓸 지금 보이는 글."""
    doc = active(db, subject, run_id, user)
    events = content.events_for(db, subject, run_id, user.id)
    q = visible_question(db, doc, user.id, events, question_id)
    return {**mine.draft_text(q), 'mine': mine.is_mine(question_id), 'enabled': state.per_task(doc.document)}


@router.post(BASE + '/mine', status_code=201)
def create_mine(subject: str, run_id: str, payload: MineCreate, user: CurrentUser = Depends(require_approved_user),
                db: Session = Depends(get_db)):
    request = payload.model_dump()
    if (done := replayed(db, user, payload.requestId, 'mine', request)) is not None:
        return done
    doc = active(db, subject, run_id, user)
    mine_enabled(doc)
    events = content.events_for(db, subject, run_id, user.id)
    live, _ = mine.current(events, doc.revision)
    if len(live) >= mine.LIMIT:
        raise HTTPException(409, f'이 강의의 내 문제는 {mine.LIMIT}개까지 만들 수 있습니다.')
    source = visible_question(db, doc, user.id, events, payload.anchorQuestionId)
    anchor = mine.anchor_task(doc.document, live, payload.anchorQuestionId)
    if anchor is None:
        raise HTTPException(404, '기준 문항이 이 판의 과제에 없습니다.')
    mine_id = mine.PREFIX + uuid4().hex[:16]
    data = {'_request': request, 'action': 'save', 'mine_id': mine_id, 'anchor_task_id': anchor['task_id'],
            'source_question_id': (live[payload.anchorQuestionId].get('source_question_id') if mine.is_mine(payload.anchorQuestionId)
                                   else payload.anchorQuestionId) if payload.copied else None,
            **mine_text(payload), 'tier': source.get('tier') or content.original_tier(source) or 'Core',
            # 그림은 바이트 없이 sha256만(사본·hydrate가 같은 그림을 되붙인다).
            'stimuli': [{k: v for k, v in s.items() if k != 'png_base64'} for s in source.get('stimuli', [])] if payload.copied else [],
            'seq': mine.next_seq(events, 'mine')}
    when = now()
    result = {'mineId': mine_id, 'question': learner_front(doc, mine.question_of(data), db, user.id)}
    return store_mine(db, doc, user, payload.requestId, 'mine', data, result, when)


@router.put(BASE + '/mine/{mine_id}')
def save_mine(subject: str, run_id: str, mine_id: str, payload: MineSave, user: CurrentUser = Depends(require_approved_user),
              db: Session = Depends(get_db)):
    request = {**payload.model_dump(), 'mine_id': mine_id}
    if (done := replayed(db, user, payload.requestId, 'mine', request)) is not None:
        return done
    doc = active(db, subject, run_id, user)
    mine_enabled(doc)
    events = content.events_for(db, subject, run_id, user.id)
    live, _ = mine.current(events, doc.revision)
    if mine_id not in live:
        raise HTTPException(404, '내 문제를 찾을 수 없습니다.')
    data = {**live[mine_id], '_request': request, 'action': payload.action, 'seq': mine.next_seq(events, 'mine')}
    if payload.action == 'save':
        data.update(mine_text(payload))
    result = {'question': learner_front(doc, mine.question_of(data), db, user.id) if payload.action == 'save' else None}
    return store_mine(db, doc, user, payload.requestId, 'mine', data, result, now())


@router.put(BASE + '/questions/{question_id}/memo')
def save_memo(subject: str, run_id: str, question_id: str, payload: Memo, user: CurrentUser = Depends(require_approved_user),
              db: Session = Depends(get_db)):
    request = {**payload.model_dump(), 'question_id': question_id}
    if (done := replayed(db, user, payload.requestId, 'memo', request)) is not None:
        return done
    doc = active(db, subject, run_id, user)
    events = content.events_for(db, subject, run_id, user.id)
    visible_question(db, doc, user.id, events, question_id)
    text = payload.text.strip()
    data = {'_request': request, 'question_id': question_id, 'text': text, 'seq': mine.next_seq(events, 'memo')}
    return store_mine(db, doc, user, payload.requestId, 'memo', data, {'memo': text}, now())


class Star(Start):
    starred: bool


@router.put(BASE + '/questions/{question_id}/star')
def save_star(subject: str, run_id: str, question_id: str, payload: Star, user: CurrentUser = Depends(require_approved_user),
              db: Session = Depends(get_db)):
    """별표를 붙이거나 뗀다(2026-12-08-mq-star). 별표 문항은 오답노트 퀴즈 탭에 보인다. 학습 기록·일정은 그대로다."""
    request = {**payload.model_dump(), 'question_id': question_id}
    if (done := replayed(db, user, payload.requestId, 'star', request)) is not None:
        return done
    doc = active(db, subject, run_id, user)
    events = content.events_for(db, subject, run_id, user.id)
    visible_question(db, doc, user.id, events, question_id)
    data = {'_request': request, 'question_id': question_id, 'starred': payload.starred, 'seq': mine.next_seq(events, 'star')}
    return store_mine(db, doc, user, payload.requestId, 'star', data, {'starred': payload.starred}, now())


# ── Optional 계산 제외 (2026-11-13) ──────────────────────────────────────────
# 계정 단위 토글. 켜면 사이트 전체의 Main-Quiz 학습률·카드 수·목표 요약에서 Optional 문항을 없는 것처럼 센다.
# 문항·풀이·기록·계획은 그대로다. append-only root_event(kind='optional', subject·run_id 빈 값, 표 추가 없음).

class RootOptional(Start):
    exclude: bool


@router.get('/root-learning/optional')
def read_optional(user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    return {'exclude': content.optional_excluded(db, user.id)}


@router.put('/root-learning/optional')
def save_optional(payload: RootOptional, user: CurrentUser = Depends(require_approved_user),
                  db: Session = Depends(get_db)):
    request = payload.model_dump()
    previous = db.get(RootEvent, (user.id, payload.requestId))
    if previous:
        if previous.kind != 'optional' or previous.payload.get('_request') != request:
            raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
        return {'exclude': content.optional_excluded(db, user.id)}
    seq = 1 + max((e.payload.get('seq', 0) for e in content.optional_events(db, user.id)), default=0)
    db.add(RootEvent(user_id=user.id, request_id=payload.requestId, session_id='', subject='', run_id='',
                     revision='', kind='optional', payload={'_request': request, 'exclude': payload.exclude, 'seq': seq},
                     result={'exclude': payload.exclude}, created_at=now()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '동시 요청이 있습니다. 다시 시도하세요.')
    return {'exclude': content.optional_excluded(db, user.id)}


# ── 오늘 학습 중요도 필터 (2026-11-12) ─────────────────────────────────────────
# 강의마다(2026-11-25, 처음은 과목마다) 마지막 선택을 append-only root_event(kind='focus')로 남긴다(표 추가 없음).
# 오늘 계획만 거른다. 학습 목표·진척·기록·복습 일정은 그대로다(docs/changes/2026-11-12-tier-filter).
# 2026-11-14부터 칩을 바꾸면 오늘 흐름의 안 푼 뒷부분만 다시 고른다(docs/changes/2026-11-14-continuous-today).

class RootFocus(Start):
    tiers: list[Literal['Essential', 'Core', 'Important', 'Optional']] = Field(min_length=1, max_length=4)
    # 선행 문항 포함/미포함(2026-11-18-prereq-toggle). 생략하면 지난 선택을 그대로 둔다.
    prereqs: bool | None = None
    # 미열람 먼저(2026-12-02-mix-unseen-first): 오늘 학습에서 본 적 없는 문항을 모두 앞에. 생략하면 지난 선택을 그대로 둔다.
    unseenFirst: bool | None = None


@router.put(BASE + '/focus')
def save_focus(subject: str, run_id: str, payload: RootFocus,
               user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    doc = active(db, subject, run_id, user)
    if len(set(payload.tiers)) != len(payload.tiers):
        raise HTTPException(422, '같은 중요도가 두 번 있습니다.')
    request = payload.model_dump()
    if request['prereqs'] is None:
        request.pop('prereqs')  # 예전 요청과 같은 모양
    if request['unseenFirst'] is None:
        request.pop('unseenFirst')
    previous = db.get(RootEvent, (user.id, payload.requestId))
    if previous:
        if previous.kind != 'focus' or previous.payload.get('_request') != request:
            raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
        return overview_data(db, doc, user, now())
    tiers = [t for t in policy.TIERS if t in payload.tiers]
    prereqs = content.focus_prereqs(db, subject, run_id, user.id) if payload.prereqs is None else payload.prereqs
    unseen_first = content.focus_unseen_first(db, subject, run_id, user.id) if payload.unseenFirst is None else payload.unseenFirst
    seq = 1 + max((e.payload.get('seq', 0) for e in content.focus_events(db, subject, run_id, user.id)), default=0)
    when = now()
    db.add(RootEvent(user_id=user.id, request_id=payload.requestId, session_id='', subject=subject, run_id=run_id,
                     revision=doc.revision, kind='focus',
                     payload={'_request': request, 'tiers': tiers, 'prereqs': prereqs, 'unseenFirst': unseen_first, 'seq': seq},
                     result={'tiers': tiers, 'prereqs': prereqs, 'unseenFirst': unseen_first}, created_at=when))
    db.flush()
    refocus_stream(db, doc, user, when)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '동시 요청이 있습니다. 다시 시도하세요.')
    return overview_data(db, doc, user, now())


def question_issues(issues, question_id):
    """Run-wide audit notes that name this question. The rest stay in the generation record, not on every answer."""
    named = re.compile(r'(?<![A-Za-z0-9_])' + re.escape(question_id) + r'(?![A-Za-z0-9_])')
    return [i for i in issues if named.search(i if isinstance(i, str) else str(i))]


def revealed_answer(db, doc, q, generation=_UNSET):
    answer = content.answer(q)
    if generation is _UNSET:
        generation = active_generation(db, doc)
    if generation:
        # 출제 기록 result(판당 3.6–9.5 MB)를 요청마다 읽지 않는다 — 판마다 한 번 뽑은 메모(review_notes, 2026-11-12).
        from app.root_learning import review_notes
        notes = review_notes.for_generation(db, generation)
        answer['reviewNotes'] = [r for r in notes['notes'] if r['question_id'] == q['question_id']]
        answer['reviewIssues'] = question_issues(notes['issues'], q['question_id'])
    # Quiz Bank와 같은 자료 충돌·자료 밖(EXT) 표시. 판 문서에 고정된 충돌 기록만 쓴다(2026-11-08).
    conflict = next((c for c in doc.document['bank_snapshot'].get('source_conflicts', [])
                     if q.get('conflict_id') and c.get('conflict_id') == q['conflict_id']), None)
    answer['conflict'] = (conflict or {}).get('description', '')
    answer['external'] = any(r.get('source_id') == 'EXT' for r in q.get('source_refs', []))
    from app.root_learning.evidence import attach_evidence
    attach_evidence(db, doc, q, generation, answer)
    from app.root_learning import choices, mcq
    if not mcq.current(db, doc):
        choices.attach_answer(db, doc, q, answer)
    mcq.attach_answer(db, doc, q, answer)
    return answer


def recall_choice_entry(db, doc, q):
    """주관식에서 펼 수 있는 덧붙인 선지가 있나: 「선지 보기」(root_choices) 또는 공용 선지(root_mcq, 2026-11-14 choices-merge)."""
    from app.root_learning import choices, mcq
    if mcq.current(db, doc):
        return mcq.entry(db, doc, q)
    return choices.entry(db, doc, q) or mcq.entry(db, doc, q)


def prior_exposure(doc, task, q, session_state, choices_shown=None, recall_choices=False):
    direction = next(d for t in state.targets(doc) for d in t['directions'] if d['direction_id'] == task['direction_id'])
    choice_help = bool(q.get('options')) if choices_shown is None else (
        bool(q.get('options')) and q.get('mcq_mode') != 'comparison' and choices_shown)
    # 단답·나열에 덧붙인 선지를 편 풀이도 도움받은 풀이다. 선지가 실제로 있는 문항일 때만 센다.
    choice_help = choice_help or bool(choices_shown and recall_choices)
    if state.per_task(doc):
        # root-generation/4 (spec R8): sibling questions of one direction ask different parts, so only an
        # earlier exposure of this same task in the session counts, not the direction's relations.
        return choice_help or task['task_id'] in session_state.get('reveals', {})
    return choice_help or bool(set(direction['relation_ids']) & set(session_state.get('exposedRelations', [])))


def task_fingerprint(doc, task):
    """root-generation/4 events record their question fingerprint so a later revision can carry history
    per unchanged question (state.replay_tasks). Older documents record nothing new."""
    if not state.per_task(doc):
        return {}
    if isinstance(doc, light.LightDocument):
        # 사본은 원본(그림 포함)으로 계산한 지문을 들고 다닌다. 사본으로 다시 계산하면 값이 달라진다.
        return {'question_sha256': doc.task_fingerprints[task['task_id']]}
    from studyez_contracts.roots import task_fingerprints
    return {'question_sha256': task_fingerprints(doc)[task['task_id']]}


@router.get('/root-learning/sessions/{session_id}')
def read_session(session_id: str, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    row, doc = checked_session(db, session_id, user)
    return project_session(db, row, doc, user, now())


@router.get('/root-learning/sessions/{session_id}/prepare')
def prepare(session_id: str, start: int | None = Query(None, ge=0), count: int = Query(PREPARE_AHEAD, ge=1, le=8),
            user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    """Read-only look-ahead of this session's fixed task list; it records nothing.

    A reveal, rating or skip is still a fact only once /events stores it. The page holds
    these frames so Space and a rating draw at once while the event is confirmed behind it
    (each answer used to wait for the event, then this projection, then the overview)."""
    row, doc = checked_session(db, session_id, user)
    out = {'sessionId': row.id, 'revision': row.revision, 'frames': []}
    if row.day != policy.study_day(now(), row.policy).isoformat():
        return out
    begin = row.state['index'] if start is None else start
    events = content.events_for(db, row.subject, row.run_id, user.id)
    mine_doc, available, problems = with_mine(db, doc, user.id, events)
    notes = mine.memos(events, doc.revision)
    stars = mine.stars(events, doc.revision, carried_of(doc))
    generation = active_generation(db, doc)
    edits = personal_edits(db, doc, user.id)
    tiers = content.tiers_for(db, doc, user.id)
    for position in range(begin, min(begin + count, len(row.tasks))):
        task = row.tasks[position]
        frame = {'position': position, 'taskId': task['task_id'], 'blocked': problems.get(task['task_id']), 'task': None}
        if task['task_id'] in available:
            q = content.question(mine_doc.document, task)
            shown = content.with_tier(with_personal(q, edits), tiers)
            frame['task'] = {'id': task['task_id'], 'question': learner_front(doc, shown, db, user.id),
                             'answer': with_memo(revealed_answer(db, doc, shown, generation), notes, q),
                             'starred': q['question_id'] in stars,
                             'helped': row.state['mapSeen'] or prior_exposure(doc.document, task, q, row.state),
                             'prerequisite': is_prerequisite(task)}
        out['frames'].append(frame)
    return out


def undo_stack(state):
    """회차 안에서 Z로 되돌릴 행동들(2026-11-11 사용자 지시: 어느 화면에서든 끝없이, 모든 게 돌아가게).
    옛 세션의 한 칸 `undo`는 평가 한 항목으로 읽는다."""
    if 'undoStack' in state:
        return list(state['undoStack'])
    old = state.get('undo')
    return [{'requestId': old['requestId'], 'kind': 'rate', 'index': old['index']}] if old else []


def set_undo_stack(state, stack):
    state['undoStack'] = stack
    top = stack[-1] if stack else None
    # 롤백한 옛 코드는 `undo` 한 칸만 읽는다. 맨 위가 평가·보류일 때만 그 칸을 남긴다.
    state['undo'] = {'requestId': top['requestId'], 'index': top['index']} if top and top['kind'] != 'reveal' else None


@router.post('/root-learning/sessions/{session_id}/events')
def act(session_id: str, payload: Action, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    row, doc = checked_session(db, session_id, user)
    request = payload.model_dump()
    if not request['stimulusHashes']:request.pop('stimulusHashes')
    if request['choicesShown'] is None:request.pop('choicesShown')
    if request['selfRating'] is None:request.pop('selfRating')
    previous = db.get(RootEvent, (user.id, payload.requestId))
    if previous:
        if previous.session_id != session_id or previous.payload.get('_request') != request:
            raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
        return previous.result
    when = now()
    if row.day != policy.study_day(when, row.policy).isoformat():
        raise HTTPException(409, '학습일이 바뀌었습니다. 원래 요청을 보존하고 오늘 학습을 다시 여세요.')
    if payload.version != row.version:
        raise HTTPException(409, '다른 탭에서 변경되었습니다. 서버 기록을 다시 불러오세요.')
    session_state = copy.deepcopy(row.state)
    task = row.tasks[session_state['index']] if session_state['index'] < len(row.tasks) else None
    events = content.events_for(db, row.subject, row.run_id, user.id)
    mine_doc, available, _ = with_mine(db, doc, user.id, events)
    # 지운 내 문제(2026-11-15)도 제외한 문항처럼 건너뛴다.
    excluded = (content.excluded_ids(events, row.revision, getattr(doc.document, 'carried_questions', None))
                | mine.current(events, row.revision)[1])
    start_index = session_state['index']
    data = {'_request': request, 'policy': row.policy, 'exam_date': current_exam_date(db, doc)}
    if payload.kind == 'map':
        session_state['mapSeen'] = True
    elif payload.kind == 'undo':
        stack = undo_stack(session_state)
        if not stack:
            raise HTTPException(409, '되돌릴 행동이 없습니다.')
        top = stack.pop()
        data['undo'] = top['requestId']
        if top['kind'] == 'reveal':
            # 답 보기도 없던 일로: 다시 문제 화면, 이번에 새로 노출된 관계도 뺀다. 이벤트는 undo로 표시만 한다.
            session_state['reveals'].pop(top['taskId'], None)
            added = set(top['added'])
            session_state['exposedRelations'] = [r for r in session_state.get('exposedRelations', []) if r not in added]
        else:
            session_state['index'] = top['index']
        set_undo_stack(session_state, stack)
    elif not task:
        raise HTTPException(409, '이 회차의 마지막 질문입니다.')
    elif payload.kind in ('skip', 'exclude'):
        set_undo_stack(session_state, undo_stack(session_state) + [
            {'requestId': payload.requestId, 'kind': payload.kind, 'index': session_state['index']}])
        session_state['index'] += 1
        data.update(task_id=task['task_id'], direction_id=task['direction_id'], **task_fingerprint(mine_doc.document, task))
        if payload.kind == 'exclude':
            data['question_id'] = task['question_id']
            excluded.add(task['question_id'])
    else:
        if task['task_id'] not in available:
            raise HTTPException(409, '문항/개인 설정이 바뀌었습니다. 연결을 다시 확인하거나 이 과제를 보류하세요.')
        q = content.question(mine_doc.document, task)
        reveal = session_state['reveals'].get(task['task_id'])
        data.update(task_id=task['task_id'], direction_id=task['direction_id'], **task_fingerprint(mine_doc.document, task))
        if payload.kind == 'reveal':
            if reveal:
                raise HTTPException(409, '이미 답을 확인했습니다.')
            expected=[s['sha256']for s in q.get('stimuli',[])]
            if payload.attempted and expected and payload.stimulusHashes!=expected:
                raise HTTPException(409,'문항 그림 확인이 필요합니다. 새로고침 후 그림을 확인하거나 답만 보기를 선택하세요.')
            helped = payload.helped or session_state['mapSeen'] or prior_exposure(
                doc.document, task, q, session_state, payload.choicesShown,
                recall_choices=bool(payload.choicesShown) and recall_choice_entry(db, doc, q) is not None)
            data.update(attempted=payload.attempted, response=payload.response, helped=helped)
            session_state['reveals'][task['task_id']] = {k: data[k] for k in ('attempted', 'response', 'helped')}
            before = set(session_state.get('exposedRelations', []))
            exposed = set(before)
            for mapping in doc.document['review']['mappings']:
                if mapping['question_id'] == task['question_id']:
                    for field in ('tested_relation_ids', 'provided_relation_ids', 'explanation_relation_ids'):
                        exposed.update(mapping[field])
            session_state['exposedRelations'] = sorted(exposed)
            set_undo_stack(session_state, undo_stack(session_state) + [
                {'requestId': payload.requestId, 'kind': 'reveal', 'taskId': task['task_id'], 'added': sorted(exposed - before)}])
        else:
            if not reveal:
                raise HTTPException(409, '답을 먼저 확인하세요.')
            helped = payload.helped or reveal['helped'] or session_state['mapSeen']
            if payload.selfRating is None and payload.grade == 'independent' and (helped or not reveal['attempted']):
                raise HTTPException(422, '답만 보거나 도움을 본 회상은 독립 회상으로 기록할 수 없습니다.')
            grade = {'Again': 'missed', 'Hard': 'partial', 'Good': 'independent', 'Easy': 'independent'}.get(payload.selfRating, payload.grade)
            # Self-assessment stays available; exposure remains a separate fact.
            data.update(grade=grade, helped=(helped or not reveal['attempted']) if payload.selfRating is not None else helped)
            if payload.selfRating is not None:
                data.update(selfRating=payload.selfRating, ratingPolicy=policy.TARGET_RATING_POLICY,
                            ratingParameters=copy.deepcopy(policy.FOUR_RATING_PARAMETERS),
                            targetParameters=policy.target_parameters(), curveParameters=policy.curve_parameters())
            set_undo_stack(session_state, undo_stack(session_state) + [
                {'requestId': payload.requestId, 'kind': 'rate', 'index': session_state['index']}])
            session_state['index'] += 1
    if payload.kind != 'undo' and session_state['index'] > start_index:
        # 앞으로 넘어갈 때 Main-Quiz에서 제외한 문항의 과제는 건너뛴다. Z는 저장한 원래 위치로 돌아간다.
        while session_state['index'] < len(row.tasks) and row.tasks[session_state['index']]['question_id'] in excluded:
            session_state['index'] += 1
    result = {'sessionId': row.id, 'version': row.version + 1}
    changed = db.execute(update(RootSession).where(RootSession.id == row.id, RootSession.version == row.version)
                         .values(state=session_state, version=row.version + 1))
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, '다른 탭의 변경을 먼저 불러오세요.')
    db.add(RootEvent(user_id=user.id, request_id=payload.requestId, session_id=row.id, subject=row.subject,
        run_id=row.run_id, revision=row.revision, kind=payload.kind, payload=data, result=result, created_at=when))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '동시 요청이 있습니다. 서버 기록을 다시 불러오세요.')
    return result


@router.get('/root-learning/sessions/{session_id}/map')
def read_map(session_id: str, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    row, doc = checked_session(db, session_id, user)
    if not row.state['mapSeen']:
        raise HTTPException(409, '지도 답 노출을 먼저 확인하세요.')
    task = row.tasks[row.state['index']] if row.state['index'] < len(row.tasks) else None
    current = next((t['concept_ids'] for t in state.targets(doc.document) if task and
                    any(d['direction_id'] == task['direction_id'] for d in t['directions'])), [])
    return map_payload(doc, current, learner_question(db, doc, user.id))


def learner_question(db, doc, user_id):
    """문항 → 이 학습자에게 보이는 문항(개인 수정·내 중요도). 문항 목록과 같은 규칙."""
    edits, tiers = personal_edits(db, doc, user_id), content.tiers_for(db, doc, user_id)
    return lambda q: content.with_tier(with_personal(q, edits), tiers)


def map_payload(doc, current, shown=lambda q: q):
    # 문항 지도(2026-12-01-question-map-split): 같은 응답에 싣는다. 그래서 열람 기록은 개념 지도와 한 경로다.
    from app.root_learning import question_map
    return {'conceptMap': question_map.has_concept_map(doc.document), 'questionMap': question_map.rows(doc.document, shown),
            'concepts': doc.document['review']['concepts'], 'relations': doc.document['review']['relations'], 'currentConceptIds': current,
            'targets': state.targets(doc.document), 'scope': content.learner_scope(doc.document),
            'readyDirectionIds':sorted({t['direction_id']for t in doc.document['tasks']}),
            'points': doc.document['review']['points'], 'coverage': doc.document['review']['coverage']}


def map_view_id(subject, run_id, revision, day):
    """One map-view record per learner, lecture, revision and study day; repeats reuse it."""
    return 'map-view-' + document_hash([subject, run_id, revision, day])[:40]


@router.post(BASE + '/map')
def lecture_map(subject: str, run_id: str, payload: Start, user: CurrentUser = Depends(require_approved_user),
                db: Session = Depends(get_db)):
    """개념 지도 without a session (2026-11-12, docs/changes/2026-11-12-map-without-session).

    The map shows answers, so the view is recorded and a session started later that study day begins as mapSeen."""
    doc = active(db, subject, run_id, user)
    configured = policy.configured_policy()
    if configured is None:
        raise HTTPException(409, '초기 추천·복습 정책 선택 대기')
    when = now()
    day = policy.study_day(when, configured).isoformat()
    request_id = map_view_id(subject, run_id, doc.revision, day)
    if db.get(RootEvent, (user.id, request_id)) is None:
        db.add(RootEvent(user_id=user.id, request_id=request_id, session_id='', subject=subject, run_id=run_id,
                         revision=doc.revision, kind='map_view', payload={'_request': payload.model_dump(), 'day': day},
                         result={}, created_at=when))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # A concurrent view stored the same record.
    return map_payload(doc, [], learner_question(db, doc, user.id))


# ── 모아풀기 시작 화면 선택지 (2026-11-18, docs/changes/2026-11-18-mix-options) ─────────────────
# 강의마다 고른 조건의 과제로 모아풀기 회차를 연다. 회차는 기존 root_session 행이고 state.mix로 표시한다.
# 오늘 학습 흐름(today_stream)은 이 회차를 건너뛴다. 풀이·되돌리기는 기존 sessions/{id} 경로 그대로.

class MixStart(Start):
    tiers: list[Literal['Essential', 'Core', 'Important', 'Optional']] = Field(min_length=1, max_length=4)
    unseen: bool = False
    ignoreSchedule: bool = False
    order: Literal['ordered', 'random'] = 'ordered'
    # 선행 문항 포함(2026-11-18-prereq-toggle): 고른 문항의 선행 문항을 중요도·체크 밖에서도 함께 낸다.
    prereqs: bool = False
    # 미열람 먼저(2026-12-02-mix-unseen-first): 미열람 묶음을 복습 대상보다 먼저. 미열람 문항 보기가 켜졌을 때만 뜻이 있다.
    unseenFirst: bool = False
    # 오답 풀기(2026-12-08-wrong-notes-redesign): 지금 오답노트에 있는 문항만, 복습 주기와 상관없이.
    # 고른 중요도는 그대로 거른다. unseen·ignoreSchedule은 뜻이 없다(오답은 본 문항이고 주기를 보지 않는다).
    wrong: bool = False
    # 별표 모아풀기(2026-12-08-mq-star): 별표 붙은 문항만, 복습 주기와 상관없이(오답 풀기와 같은 방식).
    # wrong과 같이 주면 둘 다인 문항만. unseen·ignoreSchedule은 뜻이 없다.
    starred: bool = False


def starred_tasks(row, events):
    """별표 붙은 문항의 과제 ID들(2026-12-08-mq-star). 한 문항의 과제(방향)가 여럿이면 전부."""
    stars = mine.stars(events, row.revision, getattr(row.document, 'carried_questions', None))
    return {t['task_id'] for t in row.document['tasks'] if t['question_id'] in stars}


def mix_inputs(db, row, user, when):
    """(정책, 분류, 과제별 중요도). 내 문제는 넣지 않는다 — 강의 목록 칸과 같은 단위(R1)."""
    from app.root_learning import mix
    configured = policy.configured_policy()
    if configured is None:
        raise HTTPException(409, '초기 추천·복습 정책 선택 대기')
    events = content.events_for(db, row.subject, row.run_id, user.id)
    available, _ = content.availability(db, row, user.id)
    # 복습일은 시험일에 맞춰 당겨진다(overview_data와 같다). 사본은 가벼운 문서의 지문 속성을 그대로 들고 간다.
    document = copy.copy(row.document)
    document['exam_date'] = current_exam_date(db, row)
    classes, urgency = mix.classify_urgency(document, events, available, when, configured)
    tiers = content.task_tiers(row.document, state.personal_tiers(row.document, events))
    return configured, classes, tiers, urgency


def mix_sessions(db, row, user, when, configured):
    """오늘 학습일의 모아풀기 회차, 최근 것부터."""
    day = policy.study_day(when, configured).isoformat()
    sessions = db.scalars(select(RootSession).where(RootSession.user_id == user.id, RootSession.subject == row.subject,
        RootSession.run_id == row.run_id, RootSession.revision == row.revision, RootSession.day == day)
        .order_by(RootSession.created_at.desc())).all()
    return [s for s in sessions if s.policy == configured and s.state.get('mix')]


def open_mix_sessions(db, row, user, when, configured):
    return [s for s in mix_sessions(db, row, user, when, configured) if s.state['index'] < len(s.tasks)]


@router.get(BASE + '/mix')
def mix_overview(subject: str, run_id: str, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    """모아풀기 시작 화면의 강의 한 줄(읽기 전용): 중요도마다 미열람·복습 대상·나중 수, 오늘 안 끝난 모아풀기 회차."""
    from app.root_learning import mix
    row = active(db, subject, run_id, user)
    when = now()
    configured, classes, tiers, _ = mix_inputs(db, row, user, when)
    sessions = mix_sessions(db, row, user, when, configured)
    from app.root_learning import wrong_notes
    events = content.events_for(db, row.subject, row.run_id, user.id)
    wrong = dict.fromkeys(policy.TIERS, 0)
    for entry in wrong_notes.entries(row.document, events, when, configured):
        if not entry['removed'] and entry['task_id'] in classes:
            wrong[tiers.get(entry['task_id'], 'Core')] += 1
    starred = dict.fromkeys(policy.TIERS, 0)
    for task_id in starred_tasks(row, events):
        if task_id in classes:
            starred[tiers.get(task_id, 'Core')] += 1
    # closed: 오늘 다 푼 모아풀기 회차. 새로고침 전에 끝낸 강의도 마침 화면에 결과로 남긴다(#219 e198b5c8와 같은 뜻).
    return {'revision': row.revision, 'title': row.document['title'], 'counts': mix.counts(classes, tiers),
            # wrong: 중요도마다 지금 오답노트에 있는 과제 수(2026-12-08-wrong-notes-redesign, 오답 풀기 시작 화면).
            'wrong': wrong,
            # starred: 중요도마다 별표 붙은 과제 수(2026-12-08-mq-star, 별표 모아풀기 시작 화면).
            'starred': starred,
            # focus: 이 강의에 저장한 오늘 학습 중요도. 시작 화면의 강의별 기본값이다(2026-11-27-mix-lane-focus). 고른 적 없으면 null.
            'focus': content.saved_focus(db, row.subject, row.run_id, user.id),
            # phases: 복습 대상·미열람·복습 주기 이전 묶음(2026-11-19-mix-urgency-order). 옛 회차는 없다.
            'open': [{'sessionId': s.id, 'options': s.state['mix'], 'left': len(s.tasks) - s.state['index'],
                      **({'phases': s.state['mixPhases']} if s.state.get('mixPhases') else {})}
                     for s in sessions if s.state['index'] < len(s.tasks)],
            'closed': [{'sessionId': s.id, 'options': s.state['mix'], 'count': len(s.tasks)}
                       for s in sessions if s.state['index'] >= len(s.tasks)]}


@router.post(BASE + '/mix-sessions')
def mix_start(subject: str, run_id: str, payload: MixStart, user: CurrentUser = Depends(require_approved_user),
              db: Session = Depends(get_db)):
    from app.root_learning import mix
    row = active(db, subject, run_id, user)
    if len(set(payload.tiers)) != len(payload.tiers):
        raise HTTPException(422, '같은 중요도가 두 번 있습니다.')
    request = payload.model_dump()
    if not request['prereqs']:
        request.pop('prereqs')  # 예전 요청과 같은 모양
    if not request['unseenFirst']:
        request.pop('unseenFirst')
    if not request['wrong']:
        request.pop('wrong')
    if not request['starred']:
        request.pop('starred')
    previous = db.get(RootEvent, (user.id, payload.requestId))
    if previous:
        if (previous.kind, previous.subject, previous.run_id, previous.payload.get('_request')) != ('start', subject, run_id, request):
            raise HTTPException(409, '같은 요청 ID의 다른 작업입니다.')
        return previous.result
    when = now()
    configured, classes, tiers, urgency = mix_inputs(db, row, user, when)
    options = {'tiers': [t for t in policy.TIERS if t in payload.tiers], 'unseen': payload.unseen,
               'ignoreSchedule': payload.ignoreSchedule, 'order': payload.order}
    if payload.prereqs:
        options['prereqs'] = True  # 끈 회차는 예전 조건 그대로라 열린 회차를 잇는다.
    only = payload.wrong or payload.starred
    unseen_first = payload.unseen and payload.unseenFirst and not only
    if unseen_first:
        options['unseenFirst'] = True  # 미열람을 안 보면 순서가 같아 예전 조건 그대로다.
    if only:
        # 오답 풀기·별표 모아풀기 회차는 보통 모아풀기 회차와 따로 잇는다. 주기·미열람 체크는 조건에 넣지 않는다.
        options = {'tiers': options['tiers'], 'order': payload.order,
                   **({'wrong': True} if payload.wrong else {}), **({'starred': True} if payload.starred else {}),
                   **({'prereqs': True} if payload.prereqs else {})}
    day = policy.study_day(when, configured).isoformat()
    # 같은 학습일·같은 조건의 안 끝난 회차는 그대로 잇는다(R6).
    session = next((s for s in open_mix_sessions(db, row, user, when, configured) if s.state['mix'] == options), None)
    if session is None:
        links = content.existence_links(db, row) if payload.prereqs else None
        if only:
            from app.root_learning import wrong_notes
            events = content.events_for(db, subject, run_id, user.id)
            chosen = None
            if payload.wrong:
                chosen = {e['task_id'] for e in wrong_notes.entries(row.document, events, when, configured) if not e['removed']}
            if payload.starred:
                marked = starred_tasks(row, events)
                chosen = marked if chosen is None else chosen & marked
            tasks = mix.select_only(row.document, classes, tiers, options['tiers'], chosen, prereqs=payload.prereqs, links=links)
        else:
            tasks = mix.select(row.document, classes, tiers, options['tiers'], payload.unseen, payload.ignoreSchedule,
                               prereqs=payload.prereqs, links=links)
        if not tasks:
            raise HTTPException(409, '고른 조건에 맞는 문항이 없습니다.')
        # 복습 대상 → 미열람 → 복습 주기 이전(급한 순) 묶음(2026-11-19-mix-urgency-order). 웹이 강의를 건너 같은 묶음 순으로 낸다.
        # 미열람 먼저면 미열람 → 복습 대상 → 복습 주기 이전(2026-12-02-mix-unseen-first).
        tasks, phases = mix.arrange(row.document, tasks, classes, urgency, payload.order,
                                    document_hash([user.id, row.revision, day, payload.requestId]), unseen_first=unseen_first)
        seen = db.get(RootEvent, (user.id, map_view_id(subject, run_id, row.revision, day))) is not None
        fresh = {'index': 0, 'reveals': {}, 'mapSeen': seen, 'undo': None, 'exposedRelations': [], 'mix': options,
                 'mixPhases': phases}
        identity = document_hash([user.id, subject, run_id, row.revision, day, configured, tasks,
                                  {'mix': options, 'request': payload.requestId}])
        session = RootSession(id=identity, user_id=user.id, subject=subject, run_id=run_id, revision=row.revision,
                              day=day, policy=configured, tasks=tasks, state=fresh, version=0)
        db.add(session)
    result = {'sessionId': session.id, 'version': session.version, 'count': len(session.tasks),
              **({'phases': session.state['mixPhases']} if session.state.get('mixPhases') else {})}
    db.add(RootEvent(user_id=user.id, request_id=payload.requestId, session_id=session.id, subject=subject,
        run_id=run_id, revision=row.revision, kind='start', payload={'_request': request}, result=result, created_at=when))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '다른 탭에서 시작되었습니다. 다시 불러오세요.')
    return result


# ── 강의 문항 전체 보기 (2026-11-23) ───────────────────────────────────────
# docs/changes/2026-11-23-lecture-question-list. 읽기 전용: 세션·root_event·개인 수정 표에 쓰지 않는다.
# 목록은 가벼운 사본만 읽고(그림·슬라이드 없음, 쪽 번호만), 한 문항을 누르면 상세가 풀이 화면과 같은 앞면·답면을 준다.
# 편집은 기존 개인 수정(…/personal)·내 중요도(…/tier)를 그대로 쓴다.

@router.get(BASE + '/questions')
def question_list(subject: str, run_id: str, user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    from app.root_learning import question_list as listing
    doc = active(db, subject, run_id, user)
    edits, tiers = personal_edits(db, doc, user.id), content.tiers_for(db, doc, user.id)
    return {'revision': doc.revision, 'title': doc.document['title'], 'editable': personal_editable(doc),
            'sources': listing.sources(doc.document),
            'questions': listing.rows(doc.document, lambda q: content.with_tier(with_personal(q, edits), tiers))}


@router.get(BASE + '/questions/{question_id}/detail')
def question_detail(subject: str, run_id: str, question_id: str, user: CurrentUser = Depends(require_approved_user),
                    db: Session = Depends(get_db)):
    doc = active(db, subject, run_id, user)
    current = content.with_tier(with_personal(snapshot_question(db, doc, question_id), personal_edits(db, doc, user.id)),
                                content.tiers_for(db, doc, user.id))
    notes = mine.memos(content.events_for(db, subject, run_id, user.id), doc.revision)
    return {'question': learner_front(doc, current, db, user.id),
            'answer': with_memo(revealed_answer(db, doc, current), notes, current)}


# ── 오답노트 (2026-12-08) ────────────────────────────────────────────────────
# docs/changes/2026-12-08-wrong-notes-redesign. 마지막 평가가 Again인 문항을 강의를 가리지 않고 모은다(읽기 전용 계산).
# 사람이 뺀 것만 root_event(kind='wrongnote')에 남긴다 — 표 추가 없음. 복습일·학습률·평가 기록은 그대로다.
# 목록은 가벼운 사본만 읽는다(그림·선지·답 없음). 카드가 보일 때 기존 상세(…/questions/{id}/detail)가 풀이 화면과 같은 앞면·답면을 준다.

class WrongNote(Start):
    removed: bool


@router.get('/root-learning/wrong-notes')
def wrong_note_list(lecture: list[str] = Query([]), user: CurrentUser = Depends(require_approved_user),
                    db: Session = Depends(get_db)):
    """`lecture=과목/runId`(여러 개)를 주면 그 강의만, 없으면 전부. 오답노트는 고른 블럭의 강의만 묻는다
    (docs/changes/2026-12-08-wrongnote-block): 강의마다 이벤트를 읽어 계산하므로 지난 블럭까지 세면 느렸다."""
    from app.root_learning import wrong_notes
    wanted = wanted_lectures(lecture) if lecture else None
    configured = policy.configured_policy()
    if configured is None or not content.globally_enabled():
        return {'lectures': [], 'items': [], 'stars': True}
    # 평가하거나 별표를 붙인 적 있는 강의만 본다. 강의 하나에 이벤트 조회 한 번이라, 열린 강의 전부를 돌지 않는다.
    keys = sorted({(s, r) for s, r in db.execute(select(RootEvent.subject, RootEvent.run_id).where(
        RootEvent.user_id == user.id, RootEvent.kind.in_(('rate', 'star'))).distinct())
        if s and r and (wanted is None or (s, r) in wanted)})
    docs = light.current_rows(db, content.published_for(db, keys, user))
    when, lectures, items = now(), [], []
    for key in keys:
        row = docs.get(key)
        if row is None:
            continue
        try:
            events = content.events_for(db, *key, user.id)
            stars = mine.stars(events, row.revision, getattr(row.document, 'carried_questions', None))
            found = [e for e in wrong_notes.entries(row.document, events, when, configured, stars) if not e['removed']]
            if not found:
                continue
            edits, tiers = personal_edits(db, row, user.id), state.personal_tiers(row.document, events)
            questions = {q['question_id']: q for q in row.document['bank_snapshot']['questions']}
            mine_rows = []
            for entry in found:
                q = questions.get(entry['question_id'])
                if q is None:
                    continue
                q = content.with_tier(with_personal(q, edits), tiers)
                mine_rows.append({'subject': row.subject, 'runId': row.run_id, 'taskId': entry['task_id'],
                                  'questionId': entry['question_id'], 'lastAt': entry['lastAt'], 'wrongCount': entry['wrongCount'],
                                  # 별표(2026-12-08-mq-star). wrong 거짓 = 오답은 아니고 별표로만 담긴 문항(X 없음).
                                  'starred': entry['question_id'] in stars, 'wrong': entry['wrong'],
                                  'question': {**content.front({**q, 'stimuli': []}), 'figures': len(q.get('stimuli') or [])}})
        except Exception:
            # 한 강의의 계산 실패가 목록 전체를 막지 않는다(catalog와 같다).
            log.exception('Main-Quiz 오답노트 계산 실패 %s/%s', *key)
            continue
        if not mine_rows:
            continue
        lecture = db.get(Lecture, key)
        lectures.append({'subject': row.subject, 'runId': row.run_id, 'revision': row.revision,
                         # 판 문서의 제목: 오답 풀기 시작 화면·풀이 화면(모아풀기)과 같은 이름으로 보인다.
                         'title': row.document['title'],
                         'date': lecture.date.isoformat() if lecture else '', 'count': len(mine_rows)})
        items.extend(mine_rows)
    lectures.sort(key=lambda l: (l['date'], l['runId']))
    return {'lectures': lectures, 'items': items, 'stars': True}


def memo_lectures(db, user):
    """이 사람이 복습 퀴즈에 남긴 「내 메모」를 강의별로(자유 노트의 「메모 모음」, routes/memo_collection.py).

    지금 공개된 판의 메모만 — 풀이 화면에 보이는 것과 같다(메모는 판별이고 새 판으로 옮기지 않는다).
    문제 글은 앞면 그대로라 답을 드러내지 않는다. 읽기 전용 계산이고 아무것도 쓰지 않는다.
    """
    if policy.configured_policy() is None or not content.globally_enabled():
        return []
    keys = sorted({(s, r) for s, r in db.execute(select(RootEvent.subject, RootEvent.run_id).where(
        RootEvent.user_id == user.id, RootEvent.kind == 'memo').distinct()) if s and r})
    docs = light.current_rows(db, content.published_for(db, keys, user))
    out = []
    for key in keys:
        row = docs.get(key)
        if row is None:
            continue
        try:
            events = content.events_for(db, *key, user.id)
            entries = mine.memo_entries(events, row.revision)
            if not entries:
                continue
            edits = personal_edits(db, row, user.id)
            questions = {q['question_id']: q for q in row.document['bank_snapshot']['questions']}
            live, _ = mine.current(events, row.revision)
            memos = []
            for entry in entries:
                qid = entry['question_id']
                if mine.is_mine(qid):
                    q = mine.question_of(live[qid]) if qid in live else None    # 지운 내 문제의 메모는 풀이 화면에도 없다
                else:
                    q = questions.get(qid)
                    q = with_personal(q, edits) if q else None
                if q is None:
                    continue
                # 앞면 글 그대로(답 없음). 빈칸 자리표시는 밑줄로.
                text = re.sub(r'\{\{c\d+\}\}', '____', content.front(q)['question'])
                memos.append({'id': f'{row.subject}/{row.run_id}/{qid}', 'question': text, 'text': entry['text'],
                              'at': entry['at'], 'updated': entry['updated']})
        except Exception:
            # 한 강의의 계산 실패가 모음 전체를 막지 않는다(오답노트와 같다).
            log.exception('Main-Quiz 메모 모음 계산 실패 %s/%s', *key)
            continue
        if not memos:
            continue
        lecture = db.get(Lecture, key)
        out.append({'subject': row.subject, 'runId': row.run_id, 'title': row.document['title'],
                    'date': lecture.date.isoformat() if lecture else '',
                    'eventId': lecture.timetable_event_id if lecture else None, 'memos': memos})
    return out


@router.put(BASE + '/questions/{question_id}/wrong-note')
def save_wrong_note(subject: str, run_id: str, question_id: str, payload: WrongNote,
                    user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)):
    """오답노트에서 빼거나(removed) 다시 담는다. 뺀 뒤 다시 Again으로 평가하면 다시 담긴다."""
    from app.root_learning import wrong_notes
    request = {**payload.model_dump(), 'question_id': question_id}
    if (done := replayed(db, user, payload.requestId, wrong_notes.KIND, request)) is not None:
        return done
    doc = active(db, subject, run_id, user)
    events = content.events_for(db, subject, run_id, user.id)
    visible_question(db, doc, user.id, events, question_id)
    data = {'_request': request, 'question_id': question_id, 'removed': payload.removed, 'seq': wrong_notes.next_seq(events)}
    return store_mine(db, doc, user, payload.requestId, wrong_notes.KIND, data, {'removed': payload.removed}, now())
