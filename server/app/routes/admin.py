"""로컬 러너가 밀어 넣는 곳, 그리고 `/admin` 화면이 읽는 곳.

파일은 **서명 URL로 R2에 직접 올린다.** 서버를 거치지 않는 이유는 Cloud Run의
요청 본문 상한(32MB)이 강의록 PDF보다 작기 때문이다. 서버는 키를 정하고 올라온
것을 확인만 한다.

키는 `(subject, run_id, kind, filename)`으로 결정된다. 같은 파일을 다시 올리면
같은 자리에 덮이고, 그래서 러너가 중간에 끊겨도 처음부터 다시 돌리면 된다.
"""

from __future__ import annotations

import uuid
from datetime import date as Date
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import cohorts
from app.admin_banks import summaries as bank_summaries
from app.auth import CurrentUser, require_admin, require_platform_admin, require_runner
from app.config import get_settings
from app.database import get_db
from app.jobs.queue import ensure_auto_job, runner_name
from app.jobs.views import job_row, runner_row
from app.matching import relink
from app.models import (
    APP_POLICY,
    APP_STUDYEZ,
    ASSET_KINDS,
    CARD_DELETE,
    CARD_EDIT,
    CHECKLIST_ITEMS,
    POLICY_AUTO,
    ROLE_ADMIN,
    ROLE_MEMBER,
    SLIDE_KINDS,
    AppGrant,
    Asset,
    CourseAlias,
    Lecture,
    LectureWaive,
    MainItem,
    PreItem,
    PrequizJob,
    Preview,
    Profile,
    RunMeta,
    RunnerBeat,
    TimetableEvent,
)
from app.naming import nfc, object_key, slide_no_from_filename, version_from_filename
from app.preview_links import conversation_url as valid_conversation_url
from app.preview_links import provider as valid_provider
from app.preview_links import share_url as valid_share_url
from app.preview_sources import preserve_binding, bind_new_preview, preview_binding, archive_attachment, public_source
from studyez_contracts.preview_sources import validate as validate_preview_source, professor_names
from app.routes import cards
from app.routes.common import lecture_or_404, storage_or_503

router = APIRouter()

# 강의당 하나뿐인 것들. 새 판이 올라오면 앞의 것을 지운다 — 러너가 최신 판만
# 고르므로 서버에 v1과 v3이 같이 남아 있을 이유가 없다.
SINGULAR_KINDS = frozenset({"notes_current", "notes_prev", "main_apkg", "pre_apkg", "jokbo"})


# ---------------------------------------------------------------- 강의 등록


class LectureIn(BaseModel):
    subject: str
    run_id: str = Field(alias="runId")
    uid: str
    date: Date
    slot: int
    slot_end: int | None = Field(default=None, alias="slotEnd")
    start_time: str = Field(alias="startTime")
    title: str
    professors: list[str] = Field(default_factory=list)
    author: str = ""
    version: int | None = None
    preview_source: dict | None = Field(default=None, alias='previewSource')

    @field_validator('preview_source')
    @classmethod
    def valid_preview_source(cls, value):
        return validate_preview_source(value) if value is not None else None

    @model_validator(mode='after')
    def matching_preview_target(self):
        source = self.preview_source
        if source and (source['year'] != self.date.year or source['date'] != self.date.isoformat()
                       or source['startTime'] != self.start_time
                       or source['currentProfessors'] != professor_names(self.professors)):
            raise ValueError('예습 자료의 대상 강의/담당이 등록할 강의와 다릅니다')
        return self

    model_config = {"populate_by_name": True}


def _own_cohort(user: CurrentUser) -> str:
    """줄을 새로 쓰는 쪽의 학번. 학번이 없는 계정은 어느 학번에도 쓰지 못한다."""
    if not user.cohort:
        raise HTTPException(status_code=400, detail="학번이 정해지지 않은 계정입니다.")
    return user.cohort


@router.post("/lectures")
def upsert_lectures(
    payload: list[LectureIn],
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cohort = _own_cohort(user)
    # 강의 키(와 그 키로 만드는 R2 경로)는 학번을 가리지 않고 하나뿐이다. 다른 학번이 이미 쓰는 키는
    # 한 줄도 쓰기 전에 거절한다 — 어느 학번인지는 말하지 않는다.
    taken = [f"{nfc(row.subject)}/{row.run_id}" for row in payload
             if cohorts.taken_elsewhere(db, row.subject, row.run_id)]
    if taken:
        raise HTTPException(status_code=409, detail={
            "code": "lecture_key_taken",
            "message": "다른 학번이 이미 쓰는 강의 키입니다. 과목 폴더 이름을 바꿔 올리세요.",
            "lectures": taken,
        })
    linked = 0
    for row in payload:
        subject = nfc(row.subject)
        lecture = db.get(Lecture, (subject, row.run_id))
        if lecture is None:
            lecture = Lecture(subject=subject, run_id=row.run_id, cohort=cohort)
            db.add(lecture)
        lecture.uid = nfc(row.uid)
        lecture.date = row.date
        lecture.slot = row.slot
        lecture.slot_end = row.slot_end if row.slot_end is not None else row.slot
        lecture.start_time = row.start_time
        lecture.title = nfc(row.title)
        lecture.professors = [nfc(name) for name in row.professors]
        lecture.author = nfc(row.author)
        lecture.version = row.version
        if row.preview_source is not None:
            lecture.preview_source = preserve_binding(db, lecture, row.preview_source)
        db.flush()
        relink(db, lecture)
        if lecture.timetable_event_id:
            linked += 1
    db.commit()
    # 붙지 않은 강의는 조용히 넘기지 않는다. `/admin`의 매칭 확인이 이 수를 본다.
    return {"received": len(payload), "linked": linked, "unlinked": len(payload) - linked}


# ---------------------------------------------------------------- 파일


class FileIn(BaseModel):
    kind: str
    filename: str
    size_bytes: int = Field(default=0, alias="sizeBytes")
    content_type: str = Field(default="application/octet-stream", alias="contentType")

    model_config = {"populate_by_name": True}


def _validate(files: list[FileIn]) -> None:
    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    for item in files:
        if item.kind not in ASSET_KINDS:
            raise HTTPException(
                status_code=422,
                detail=f"'{item.kind}'는 산출물 계약에 없는 종류입니다. 계약을 먼저 고쳐 주세요.",
            )
        if item.size_bytes > limit:
            raise HTTPException(
                status_code=413, detail=f"파일은 {settings.max_upload_mb}MB 이하만 올릴 수 있습니다."
            )


def _upload_key(lecture, item):
    filename = nfc(item.filename)
    selected = (lecture.preview_source or {}).get('selected')
    if item.kind == 'notes_prev' and selected:
        if filename != nfc(selected['filename']):
            raise HTTPException(status_code=409, detail='선택한 예습 필기가 바뀌었습니다. 최신 자료로 다시 확인하세요.')
        # A new source/revision cannot overwrite the only copy of the previous PDF.
        folder, name = object_key(lecture.subject, lecture.run_id, item.kind, filename).rsplit('/', 1)
        return f'{folder}/{selected["sha256"]}/{name}'
    return object_key(lecture.subject, lecture.run_id, item.kind, filename)


@router.post("/lectures/{subject}/{run_id}/uploads")
def presign_uploads(
    subject: str,
    run_id: str,
    files: list[FileIn],
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lecture = lecture_or_404(db, subject, run_id)
    _validate(files)
    storage = storage_or_503()
    return {
        "files": [
            {
                "kind": item.kind,
                "filename": nfc(item.filename),
                "objectKey": (key := _upload_key(lecture, item)),
                "uploadUrl": storage.presign_upload(key, content_type=item.content_type),
            }
            for item in files
        ],
        "expiresIn": 900,
    }


@router.post("/lectures/{subject}/{run_id}/uploads/complete")
def complete_uploads(
    subject: str,
    run_id: str,
    files: list[FileIn],
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lecture = lecture_or_404(db, subject, run_id)
    _validate(files)
    storage = storage_or_503()
    stored: list[str] = []
    missing: list[str] = []
    # 이번에 **처음** 생긴 종류. 다시 올린 것과 갈라야 한다 — 러너는 쓸기마다 같은
    # 강의록을 다시 밀어 보므로, 갈지 않으면 10분마다 같은 일감이 선다.
    fresh: set[str] = set()

    for item in files:
        filename = nfc(item.filename)
        key = _upload_key(lecture, item)
        head = storage.head(key)
        if head is None:
            missing.append(filename)
            continue
        selected = (lecture.preview_source or {}).get('selected')
        if item.kind == 'notes_prev' and selected and int(head.get('ContentLength', 0)) != selected['sizeBytes']:
            raise HTTPException(status_code=409, detail='선택한 예습 필기의 크기가 원본 기록과 다릅니다.')

        if item.kind in SINGULAR_KINDS:
            for old in db.scalars(
                select(Asset).where(
                    Asset.subject == lecture.subject,
                    Asset.run_id == lecture.run_id,
                    Asset.kind == item.kind,
                    Asset.object_key != key,
                )
            ):
                if item.kind == 'notes_prev' and lecture.preview_source:
                    try:
                        archive_attachment(lecture, old, storage)
                    except ValueError as cause:
                        raise HTTPException(status_code=409, detail=str(cause)) from cause
                else:
                    storage.delete(old.object_key)
                db.delete(old)

        asset = db.scalar(select(Asset).where(Asset.object_key == key))
        if asset is None:
            asset = Asset(id=str(uuid.uuid4()), subject=lecture.subject, run_id=lecture.run_id)
            db.add(asset)
            fresh.add(item.kind)
        asset.kind = item.kind
        asset.filename = filename
        asset.object_key = key
        asset.size_bytes = int(head.get("ContentLength", 0))
        asset.content_type = item.content_type
        # 슬라이드 번호는 두 갈래 다 파일명에서 읽는다. **어느 갈래인지는
        # `kind`가 들고 있다** — 안 가르면 같은 번호가 둘이 되고 오답 해설이
        # 엉뚱한 슬라이드를 띄운다(`models.SLIDE_KINDS` 참고).
        slides = item.kind in set(SLIDE_KINDS.values())
        asset.slide_no = slide_no_from_filename(filename) if slides else None
        stored.append(filename)

    # 자료를 먼저 굳힌다. 자동 요청이 실패해 되돌려도 방금 올린 자료는 남는다.
    db.commit()
    queued = _auto_main_job(db, lecture, fresh, user)
    # 올라오지 않은 파일을 성공으로 세지 않는다. 러너가 이 목록을 보고 다시 민다.
    return {"stored": len(stored), "missing": missing, "queued": queued}


def _auto_main_job(db: Session, lecture: Lecture, fresh: set[str],
                   user: CurrentUser | None = None) -> dict[str, Any] | None:
    """올해 필기가 **처음** 올라온 강의에 Main-Quiz를 요청한다(2026-11-24 사용자 결정).

    다시 올린 필기는 `fresh`에 없으므로 쓸기마다 같은 요청이 서지 않는다. 무엇을 건너뛰는지는
    `root_generation.auto_request`가 정한다. 요청하지 못해도 업로드는 성공이다.

    족보가 필기보다 늦게 오는 경우도 받는다(2026-12-07, docs/changes/2026-12-07-block-start-auto): 필기가 먼저 올라왔을 때
    족보가 아직 `.md`면 그 요청은 건너뛰어지고(앞 단계는 PDF만 읽는다) 다시 서지 않았다. 올해 필기가 이미 있는 강의에
    족보가 새로 올라오면 같은 요청을 한 번 더 시도한다. 이미 요청됐거나 공개된 강의는 `auto_request`가 그대로 둔다."""
    if "notes_current" not in fresh:
        has_notes = "jokbo" in fresh and db.scalars(select(Asset.id).where(
            Asset.subject == lecture.subject, Asset.run_id == lecture.run_id, Asset.kind == "notes_current").limit(1)).first()
        if not has_notes:
            return None
    # 학번마다 켜고 끈다. 새 학번은 꺼진 채 시작하고 그 운영자가 켠다(2026-12-07 사용자 결정).
    if not cohorts.auto_main_quiz(db, lecture.cohort):
        return None
    from app.routes import root_generation
    return root_generation.auto_request(
        db, lecture, user or CurrentUser(id=root_generation.RUNNER_OWNER, email="", is_admin=True, cohort=lecture.cohort))


# ---------------------------------------------------------------- 산출물 JSON


@router.put("/lectures/{subject}/{run_id}/run-meta/{quiz_kind}")
def put_run_meta(
    subject: str,
    run_id: str,
    quiz_kind: Literal["main", "pre"],
    payload: dict[str, Any],
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lecture = lecture_or_404(db, subject, run_id)
    meta = db.get(RunMeta, (lecture.subject, lecture.run_id, quiz_kind))
    if meta is None:
        meta = RunMeta(subject=lecture.subject, run_id=lecture.run_id, quiz_kind=quiz_kind)
        db.add(meta)
    meta.payload = payload
    # 목록 화면이 payload를 펼치지 않고도 경고할 수 있게 꺼내 둔다.
    meta.review_flagged = int(payload.get("review_flagged") or 0)
    meta.slides_unused = len(payload.get("slides_unused") or [])
    meta.item_count = int(payload.get("item_count") or 0)
    built_at = payload.get("built_at")
    try:
        meta.built_at = datetime.fromisoformat(built_at) if built_at else None
    except (TypeError, ValueError):
        meta.built_at = None
    db.commit()
    return {"reviewFlagged": meta.review_flagged, "slidesUnused": meta.slides_unused}


class PreItemIn(BaseModel):
    """예습 카드 한 장. 자유회상이라 보기가 없다 — 채점은 본인이 한다."""

    id: str
    qtype: Literal["basic", "cloze", "ox"]
    stem: str
    # 빈칸 카드의 원문. 2026-09-23 전 러너는 안 보낸다.
    source_stem: str = ""
    answer: str
    focus: str = ""
    card_type: str = ""
    exam_hit: bool = False
    slide_no: int | None = None
    source_type: str = "lecture"
    source_anchor: str = ""
    explanation: str = ""
    flags: list[str] = Field(default_factory=list)
    # 2026-10-04 전 러너는 안 보낸다. 예습만 채운다.
    why_asked: str = ""
    challenge: bool = False
    why_tags: list[str] = Field(default_factory=list)
    learning_support: dict[str, str] = Field(default_factory=dict)


class PreItemsIn(BaseModel):
    lecture_id: str = ""
    items: list[PreItemIn]


def _put_items(
    table, kind: str, payload: PreItemsIn, db: Session, subject: str, run_id: str
) -> dict[str, Any]:
    """문항 파일 통째로. **부분 갱신이 아니라 교체다.**

    갈래는 표로만 갈린다(`pre_item` / `main_item`). 모양도 규칙도 같다 —
    자세한 것은 `app/models/quiz.py`의 `_QuizItem`에 있다.

    **사람이 사이트에서 내린 판정을 다시 얹는다**(`card_edit`, 2026-09-23). 안 얹으면
    다음 쓸기가 고친 문구를 도로 덮고 뺀 카드를 도로 세운다. 파이프라인이 그 카드를
    바꿔 올렸으면 판정을 버린다 — 이유는 `models.CardEdit`.
    """
    lecture = lecture_or_404(db, subject, run_id)
    for item in payload.items:
        if not item.answer.strip():
            # 답이 없는 카드는 펴 봐야 빈 칸이 뜬다. 그 자리에서 막는다.
            raise HTTPException(status_code=422, detail=f"{item.id}: 답이 비어 있습니다.")
    edits = cards.edits_for(db, lecture.subject, lecture.run_id, kind)
    db.execute(
        delete(table).where(table.subject == lecture.subject, table.run_id == lecture.run_id)
    )
    kept = edited = deleted = dropped = 0
    for order, item in enumerate(payload.items):
        row = table(
            subject=lecture.subject,
            run_id=lecture.run_id,
            item_id=item.id,
            ord=order,
            qtype=item.qtype,
            stem=item.stem,
            source_stem=item.source_stem,
            answer=item.answer,
            focus=item.focus,
            card_type=item.card_type,
            exam_hit=item.exam_hit,
            slide_no=item.slide_no,
            source_type=item.source_type,
            source_anchor=item.source_anchor,
            explanation=item.explanation,
            flags=item.flags,
            why_asked=item.why_asked,
            challenge=item.challenge,
            why_tags=item.why_tags,
            learning_support=item.learning_support,
        )
        edit = edits.get(item.id)
        if edit is not None:
            incoming = cards.snapshot(row)
            if cards.same_card(cards.edited(edit), incoming) and edit.action == CARD_EDIT:
                # **러너가 이미 얹어 구운 것이다**(2026-09-23 — 덱에도 판정이 간다).
                # 원본은 그대로 둔다. 되돌리기가 거기로 간다.
                cards.apply(row, edit)
                edited += 1
            elif not cards.same_card(edit.original, incoming):
                db.delete(edit)
                dropped += 1
            else:
                # 표시(`flags`)·순서만 바뀐 것은 같은 카드다. 원본은 새 것으로 갈아 둔다.
                edit.original = incoming
                if edit.action == CARD_DELETE:
                    deleted += 1
                    continue
                cards.apply(row, edit)
                edited += edit.action == CARD_EDIT
        db.add(row)
        kept += 1
    db.commit()
    return {"itemCount": kept, "edited": edited, "deleted": deleted, "editsDropped": dropped}


@router.put("/lectures/{subject}/{run_id}/pre-items")
def put_pre_items(
    subject: str,
    run_id: str,
    payload: PreItemsIn,
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """`pre_items.final.json` 통째로."""
    lecture = lecture_or_404(db, subject, run_id)
    source = public_source(lecture)
    if source and source['conversationNeedsReview']:
        raise HTTPException(status_code=409, detail='예습 원본이 변경되어 새 자료에 맞는 예습 링크 확인이 필요합니다.')
    return _put_items(PreItem, "pre", payload, db, subject, run_id)


@router.put("/lectures/{subject}/{run_id}/main-items")
def put_main_items(
    subject: str,
    run_id: str,
    payload: PreItemsIn,
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """`main_items.final.json` 통째로. 2026-08-31에 생긴 자리다."""
    return _put_items(MainItem, "main", payload, db, subject, run_id)


# ---------------------------------------------------------------- 예습 링크


class PreviewIn(BaseModel):
    """준 것만 바꾼다.

    확장이 두 링크를 따로 들고 온다 — 대화 주소는 전송 직후에, 공유 주소는 답이
    끝난 뒤에 생긴다. 안 준 칸까지 빈 문자열로 덮으면 나중에 온 쪽이 먼저 온 쪽을
    지운다. 러너는 둘을 같이 보내므로 그쪽 동작은 그대로다.
    """

    provider: str = "chatgpt"
    share_url: str | None = Field(default=None, alias="shareUrl")
    conversation_url: str | None = Field(default=None, alias="conversationUrl")

    model_config = {"populate_by_name": True}


@router.put("/lectures/{subject}/{run_id}/preview")
def put_preview(
    subject: str,
    run_id: str,
    payload: PreviewIn,
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lecture = lecture_or_404(db, subject, run_id)
    try:
        selected_provider = valid_provider(payload.provider)
    except ValueError as cause:
        raise HTTPException(status_code=422, detail=str(cause)) from cause
    if payload.share_url is not None and not valid_share_url(payload.share_url, selected_provider):
        raise HTTPException(status_code=422, detail="선택한 AI의 공개 공유 주소가 아닙니다.")
    if payload.conversation_url is not None and not valid_conversation_url(payload.conversation_url, selected_provider):
        raise HTTPException(status_code=422, detail="선택한 AI의 개인 대화 주소가 아닙니다.")
    preview = db.get(Preview, (lecture.subject, lecture.run_id))
    if preview is None:
        preview = Preview(subject=lecture.subject, run_id=lecture.run_id)
        db.add(preview)
    elif preview.provider != selected_provider:
        # 제공자가 바뀌면 안 준 옛 링크를 새 제공자의 것으로 가장하지 않는다.
        if payload.share_url is None:
            preview.share_url = ""
        if payload.conversation_url is None:
            preview.conversation_url = ""
    before = preview.share_url
    preview.provider = selected_provider
    if payload.share_url is not None:
        preview.share_url = payload.share_url.strip()
    if payload.conversation_url is not None:
        preview.conversation_url = payload.conversation_url.strip()

    # **링크가 바뀐 것만 일감이 된다.** 러너의 `publish`가 쓸기마다 같은 주소를
    # 되밀어 올리므로(산출물 중 예습 링크만 방향이 반대다), 저장 자체를 신호로
    # 삼으면 10분마다 같은 편이 큐에 선다.
    #
    # **이미 만든 예습 퀴즈는 링크가 바뀌어도 저절로 다시 만들지 않는다**(2026-12-08 사용자 「러너에서 재료가 바뀌었다고 해서
    # 무조건 다시 돌지 않게」, docs/changes/2026-12-08-no-auto-remake). 그 편은 강의 패널의 「다시 만들기」가 색을 띠고
    # (`prequiz_jobs._link_changed`), 다시 만들지는 관리자가 정한다. 처음 붙은 링크는 지금처럼 자동으로 만든다.
    queued = None
    if preview.share_url and preview.share_url != before:
        bind_new_preview(lecture)
        if not _prequiz_made(db, lecture):
            queued = job_row(ensure_auto_job(
                db, lecture.subject, lecture.run_id, "pre", "예습 링크가 저장됐다"))
    db.commit()
    return {"shareUrl": preview.share_url, "hasConversationUrl": bool(preview.conversation_url),
            "queued": queued}


def _prequiz_made(db: Session, lecture: Lecture) -> bool:
    """이 강의의 예습 퀴즈가 이미 있나 — 웹 문항, 올린 덱, 다 만든 일감 중 하나라도."""
    key = (lecture.subject, lecture.run_id)
    return any(db.scalars(query.limit(1)).first() is not None for query in (
        select(PreItem.item_id).where(PreItem.subject == key[0], PreItem.run_id == key[1]),
        select(Asset.id).where(Asset.subject == key[0], Asset.run_id == key[1], Asset.kind == "pre_apkg"),
        select(PrequizJob.id).where(PrequizJob.subject == key[0], PrequizJob.run_id == key[1],
                                    PrequizJob.kind == "pre", PrequizJob.state == "done"),
    ))


@router.get("/previews")
def list_previews(
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """저장된 예습 링크 전부. **여기만 방향이 반대다.**

    다른 모든 것은 로컬이 만들어 서버로 민다. 예습 링크만 서버에서 로컬로
    가는데, 예습을 하는 것은 사람이고 사람은 `/admin` 화면에서 저장하기
    때문이다. 로컬은 이 목록을 보고 그 강의의 Pre-Quiz를 만든다.

    `/overview`로 갈음할 수 없다 — 그쪽은 `require_admin`이라 Supabase 세션이
    있어야 하고, 러너는 사람이 아니라 토큰이다.

    `conversation_url`은 내보내지 않는다. 퀴즈를 만들 때 쓰는 것은 `share_url`
    뿐이고, `/c/` 주소는 관리자 화면 밖으로 나갈 이유가 없다.
    """
    counts = {
        (subject, run_id): count
        for subject, run_id, count in db.execute(
            select(PreItem.subject, PreItem.run_id, func.count()).group_by(
                PreItem.subject, PreItem.run_id
            )
        )
    }
    joined = db.execute(
        select(Preview, Lecture)
        .join(
            Lecture,
            (Lecture.subject == Preview.subject) & (Lecture.run_id == Preview.run_id),
        )
        .where(Preview.share_url != "")
    )
    rows = [
        {
            "subject": preview.subject,
            "runId": preview.run_id,
            "date": lecture.date.isoformat(),
            "title": lecture.title,
            "provider": preview.provider,
            "shareUrl": preview.share_url,
            "updatedAt": preview.updated_at.isoformat() if preview.updated_at else "",
            # 이미 올라간 Pre-Quiz 문항 수. 러너가 사람에게 적어 주는 값이고,
            # 만들지 말지의 판정은 로컬 산출물이 한다.
            "preItemCount": counts.get((preview.subject, preview.run_id), 0),
            "sourceFilename": preview_binding(lecture).get('filename', ''),
            "sourceSha256": preview_binding(lecture).get('sha256', ''),
        }
        for preview, lecture in joined
    ]
    rows.sort(key=lambda row: (row["date"], row["runId"]))
    return {"previews": rows, "previewSourceVersion": 1}


# ---------------------------------------------------------------- 매칭


class MatchIn(BaseModel):
    timetable_event_id: str | None = Field(default=None, alias="timetableEventId")
    confirmed: bool = True

    model_config = {"populate_by_name": True}


@router.put("/lectures/{subject}/{run_id}/match")
def set_match(
    subject: str,
    run_id: str,
    payload: MatchIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lecture = lecture_or_404(db, subject, run_id)
    if payload.timetable_event_id and db.get(TimetableEvent, payload.timetable_event_id) is None:
        raise HTTPException(status_code=404, detail="시간표 칸을 찾을 수 없습니다.")
    lecture.timetable_event_id = payload.timetable_event_id
    lecture.match_confirmed = payload.confirmed
    db.commit()
    return {"timetableEventId": lecture.timetable_event_id, "confirmed": lecture.match_confirmed}


# ---------------------------------------------------------------- 체크리스트


class WaiveIn(BaseModel):
    item: str
    waived: bool = True
    note: str = ""


@router.put("/lectures/{subject}/{run_id}/waive")
def set_waive(
    subject: str,
    run_id: str,
    payload: WaiveIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """체크 칸 하나를 "해당 없음"으로 닫거나 되돌린다.

    신설 강의에는 작년 필기가 없다. 그런 칸을 영영 미완으로 두면 화면이 미완으로
    가득 차고, 그러면 정말 밀린 강의가 안 보인다.
    """
    if payload.item not in (*CHECKLIST_ITEMS, "main_apkg"):
        raise HTTPException(status_code=400, detail=f"모르는 체크 항목입니다: {payload.item}")
    lecture = lecture_or_404(db, subject, run_id)
    key = (lecture.subject, lecture.run_id, payload.item)
    row = db.get(LectureWaive, key)
    if payload.waived:
        if row is None:
            row = LectureWaive(subject=lecture.subject, run_id=lecture.run_id, item=payload.item)
            db.add(row)
        row.note = payload.note
    elif row is not None:
        db.delete(row)
    db.commit()
    return {"item": payload.item, "waived": payload.waived}


class CourseAliasIn(BaseModel):
    course_key: str = Field(alias="courseKey")
    course: str = ""
    subject: str

    model_config = {"populate_by_name": True}


@router.put("/course-aliases")
def put_course_aliases(
    payload: list[CourseAliasIn],
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """과목을 이어 준다. 비운 것은 지운다 — 잘못 이은 것을 되돌릴 길이 있어야 한다."""
    cohort = _own_cohort(user)
    for row in payload:
        alias = db.get(CourseAlias, (cohort, row.course_key))
        subject = nfc(row.subject)
        if not subject:
            if alias is not None:
                db.delete(alias)
            continue
        if alias is None:
            alias = CourseAlias(cohort=cohort, course_key=row.course_key)
            db.add(alias)
        alias.course = nfc(row.course)
        alias.subject = subject
    db.commit()

    # 별칭이 바뀌면 좁혀지는 후보가 달라진다. 확인하지 않은 매칭만 다시 계산한다.
    for lecture in db.scalars(select(Lecture)):
        relink(db, lecture)
    db.commit()
    return {"saved": len(payload)}


# ---------------------------------------------------------------- /admin 화면


def _checklist(kinds: set[str], preview: Preview | None, waived: set[str], bank: dict | None = None) -> dict[str, str]:
    """다섯 칸의 상태. 올라온 것이 닫아 둔 것을 이긴다.

    닫아 둔 칸에 나중에 자료가 올라오면 `done`으로 돌아온다 — 자료가 있는데
    "해당 없음"으로 보이면 화면이 거짓말을 하는 것이다. `lecture_waive` 줄은
    그대로 두고 표시만 양보한다.
    """
    done = {
        "notes_prev": "notes_prev" in kinds,
        "preview": bool(preview and preview.share_url),
        "pre_apkg": "pre_apkg" in kinds,
        "notes_current": "notes_current" in kinds,
        "bank": bool(bank and bank["usable"] and bank["open"]),
    }
    return {
        item: "done" if done[item] else "waived" if item in waived else "todo"
        for item in CHECKLIST_ITEMS
    }


@router.get("/overview")
def overview(
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """매칭 확인 · 업로드 현황 · 예습 링크를 한 번에.

    강의 수가 학기당 300편 안쪽이라 통째로 내려도 된다. 페이지를 나누면 "어디가
    비어 있는가"를 한눈에 보는 화면의 목적이 흐려진다.
    """
    lectures = db.scalars(select(Lecture).order_by(Lecture.date, Lecture.slot, Lecture.subject)).all()
    events = {event.id: event for event in db.scalars(select(TimetableEvent))}

    kinds: dict[tuple[str, str], set[str]] = {}
    for subject, run_id, kind in db.execute(
        select(Asset.subject, Asset.run_id, Asset.kind).group_by(Asset.subject, Asset.run_id, Asset.kind)
    ):
        kinds.setdefault((subject, run_id), set()).add(kind)

    item_counts = {
        (subject, run_id): count
        for subject, run_id, count in db.execute(
            select(PreItem.subject, PreItem.run_id, func.count()).group_by(PreItem.subject, PreItem.run_id)
        )
    }
    previews = {(row.subject, row.run_id): row for row in db.scalars(select(Preview))}
    banks = bank_summaries(db, lectures)
    # 편마다 **가장 최근** 일감 하나. 끝난 것도 보여 준다 — 실패한 채로 사라지면
    # 화면이 "아직 아무도 안 눌렀다"와 같은 모양이 된다.
    #
    # **갈래를 안 가른다.** 이 값을 보는 화면이 세는 것은 「러너가 안 붙었는데
    # 기다리는 일감」 하나뿐이고, 그건 예습이든 복습이든 같은 사실이다. 갈래별로
    # 봐야 할 자리는 캘린더 패널이고, 그쪽은 `?kind=`로 따로 묻는다.
    jobs: dict[tuple[str, str], PrequizJob] = {}
    for job in db.scalars(select(PrequizJob).order_by(PrequizJob.created_at)):
        jobs[(job.subject, job.run_id)] = job
    waived: dict[tuple[str, str], set[str]] = {}
    for row in db.scalars(select(LectureWaive)):
        waived.setdefault((row.subject, row.run_id), set()).add(row.item)
    metas: dict[tuple[str, str], dict[str, RunMeta]] = {}
    for meta in db.scalars(select(RunMeta)):
        metas.setdefault((meta.subject, meta.run_id), {})[meta.quiz_kind] = meta

    rows = []
    for lecture in lectures:
        key = (lecture.subject, lecture.run_id)
        event = events.get(lecture.timetable_event_id) if lecture.timetable_event_id else None
        preview = previews.get(key)
        meta = metas.get(key, {})
        bank = banks.get(key)
        rows.append(
            {
                "subject": lecture.subject,
                "runId": lecture.run_id,
                "date": lecture.date.isoformat(),
                "slot": lecture.slot,
                "title": lecture.title,
                "professors": lecture.professors,
                "author": lecture.author,
                "version": lecture.version,
                "match": {
                    "timetableEventId": lecture.timetable_event_id,
                    "confirmed": lecture.match_confirmed,
                    "eventTitle": event.title if event else None,
                    "eventDetails": event.details if event else None,
                },
                "has": {kind: kind in kinds.get(key, set()) for kind in sorted(ASSET_KINDS)},
                # 관리자가 채우는 다섯 칸. `done`은 올라왔다, `waived`는 이 강의엔
                # 해당 없다고 닫았다, `todo`는 아직 관리자 몫으로 남았다.
                "checklist": _checklist(
                    kinds.get(key, set()), previews.get(key), waived.get(key, set()), bank
                ),
                "bank": bank,
                "preItemCount": item_counts.get(key, 0),
                "prequizJob": job_row(jobs.get(key)),
                "preview": (
                    {
                        "shareUrl": preview.share_url,
                        "conversationUrl": preview.conversation_url,
                        "provider": preview.provider,
                    }
                    if preview
                    else None
                ),
                # 배포해도 되는가. 0이 아니면 사람이 카드 뒷면 경고 박스를 봐야 한다.
                "runMeta": {
                    quiz_kind: {
                        "reviewFlagged": value.review_flagged,
                        "slidesUnused": value.slides_unused,
                        "itemCount": value.item_count,
                        "builtAt": value.built_at.isoformat() if value.built_at else None,
                        # **무슨 판으로 구웠나.** 필기의 판(`lecture.version`)이 그 뒤로
                        # 올라갔으면 그 덱은 옛 자료로 만든 것이고, 한 편의 두 덱 중
                        # 하나만 다시 구운 경우가 여기서 갈려 보인다. 파일명을 못 읽으면
                        # `null`이다 — 1로 메우면 「같은 판」으로 읽힌다.
                        "sourceVersion": version_from_filename(
                            str((value.payload or {}).get("source_pdf") or "")
                        ),
                    }
                    for quiz_kind, value in meta.items()
                },
            }
        )

    return {
        "lectures": rows,
        "courseAliases": [
            {"courseKey": row.course_key, "course": row.course, "subject": row.subject}
            for row in db.scalars(select(CourseAlias))
        ],
        "timetableCourses": timetable_courses(events.values()),
        "subjects": sorted({lecture.subject for lecture in lectures}),
        "runner": runner_row(db.get(RunnerBeat, runner_name(db))),
    }


# 과목으로 볼 만한 최소 횟수. 이 아래는 한 번짜리 특강·행사이지 과목이 아니다.
# 걸러 내지 않으면 "휴식", "개교기념일", "수업소개 김범석"까지 이어 줄 목록에
# 올라와 80줄이 되고, 그러면 정작 이어야 할 다섯 과목이 묻힌다.
MIN_COURSE_SESSIONS = 5


def timetable_courses(events) -> list[dict[str, Any]]:
    """이어 줄 만한 과목만. 표기가 흔들려도 한 줄로 묶는다.

    실물에 "면역의 기초"와 "면역의기초"가 같이 있다. 표기 그대로 묶으면 한
    과목이 두 줄로 갈라지고 별칭도 반쪽만 걸린다.
    """
    counts: dict[str, dict[str, int]] = {}
    for event in events:
        if event.category not in ("lecture", "practice") or not event.course_key:
            continue
        spellings = counts.setdefault(event.course_key, {})
        spellings[event.course] = spellings.get(event.course, 0) + 1

    courses = [
        {
            "courseKey": course_key,
            # 가장 흔한 표기를 대표로 보여 준다.
            "course": max(spellings.items(), key=lambda item: item[1])[0],
            "sessions": sum(spellings.values()),
        }
        for course_key, spellings in counts.items()
        if sum(spellings.values()) >= MIN_COURSE_SESSIONS
    ]
    return sorted(courses, key=lambda item: -item["sessions"])


# ---------------------------------------------------------------- 계정 승인


@router.get("/users")
def list_users(
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """내 학번의 사람들. 승인 안 된 사람이 먼저 온다 — 할 일이 위에 있어야 한다.

    플랫폼 관리자에게는 학번을 아직 안 고른 사람도 온다(`cohorts.people`).

    `apps`는 이 사람이 들어갈 수 있는 앱이다. `isApproved`는 그중 Study_EZ가
    있느냐를 옛 이름으로 부른 것이고, 화면이 아직 그 이름을 쓰고 있어서 같이
    낸다 — 승인 버튼이 실제로 쓰는 값은 이쪽이다.
    """
    profiles = db.scalars(select(Profile).where(cohorts.people(user.cohort, platform=user.is_admin))).all()
    grants: dict[str, dict[str, str]] = {}
    operators: set[str] = set()
    cohort_of = {row.id: row.cohort for row in profiles}
    for row in db.scalars(select(AppGrant).where(AppGrant.user_id.in_(list(cohort_of)))).all():
        grants.setdefault(row.user_id, {})[row.app] = row.role
        if row.app == APP_STUDYEZ and row.role == ROLE_ADMIN and row.cohort and row.cohort == cohort_of[row.user_id]:
            operators.add(row.user_id)
    profiles.sort(key=lambda row: (APP_STUDYEZ in grants.get(row.id, {}), row.email.lower()))
    return [
        {
            "id": row.id,
            "email": row.email,
            # 본인이 적은 이름. 빈 문자열이면 안 적은 사람이다(2026-12-17-signup-name).
            "name": row.name,
            "isAdmin": row.is_admin,
            # 이 학번의 운영자. 운영자 지정은 플랫폼 관리자만 한다(`set_operator`).
            "isOperator": row.id in operators,
            # 학번을 아직 안 고른 사람은 null이다. 본인이 고르기 전에는 승인하지 못한다.
            "cohort": row.cohort,
            "isApproved": APP_STUDYEZ in grants.get(row.id, {}),
            "apps": grants.get(row.id, {}),
            "createdAt": row.created_at.isoformat() if row.created_at else None,
        }
        for row in profiles
    ]


class ApprovalIn(BaseModel):
    is_approved: bool = Field(alias="isApproved")
    # 어느 앱의 권한인가. 안 주면 Study_EZ다 — 화면이 아직 앱을 안 말하고,
    # 승인이라는 말이 원래 이 앱의 것이었다.
    app: str = APP_STUDYEZ

    model_config = {"populate_by_name": True}


@router.put("/users/{user_id}/approval")
def set_approval(
    user_id: str,
    payload: ApprovalIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """앱 하나의 권한을 주거나 거둔다. `app_grant`의 줄 하나를 세우고 지운다."""
    profile = cohorts.person(db, user_id, user.cohort, platform=user.is_admin)
    if profile is None:
        raise HTTPException(status_code=404, detail="계정을 찾을 수 없습니다.")
    # 운영자는 자기 학번의 Study_EZ 문만 여닫는다. 플랫폼 관리자의 권한이나 다른 앱의 권한은 플랫폼 관리자의 일이다.
    if not user.is_admin and (profile.is_admin or payload.app != APP_STUDYEZ):
        raise HTTPException(status_code=403, detail="플랫폼 관리자만 바꿀 수 있습니다.")
    if payload.app not in APP_POLICY:
        raise HTTPException(status_code=400, detail=f"없는 앱입니다: {payload.app}")
    # 관리자가 자기 승인을 내리면 그 길로 /admin에서 잠긴다. 되돌릴 사람이
    # 자기뿐일 수 있으므로 아예 막는다.
    if profile.id == user.id and not payload.is_approved:
        raise HTTPException(status_code=400, detail="자기 승인은 내릴 수 없습니다.")

    grant = db.get(AppGrant, (user_id, payload.app))
    if payload.is_approved and grant is None:
        # 이름·학번은 본인이 적는다. 안 적은 계정은 승인하지 못한다(2026-12-30-require-name-cohort) —
        # 전에는 학번을 안 고른 사람을 승인하는 사람의 학번으로 들였다.
        if payload.app == APP_STUDYEZ and (not profile.name or profile.cohort is None):
            raise HTTPException(status_code=409, detail="이름과 학번을 아직 적지 않은 계정입니다. 본인이 적은 뒤에 승인할 수 있습니다.")
        db.add(AppGrant(user_id=user_id, app=payload.app, role=ROLE_MEMBER))
    elif not payload.is_approved and grant is not None:
        # 자동 정책 앱은 다음 요청에서 스스로 다시 발급된다. 거두려면 정책을
        # 바꿔야 한다 — 그 사실을 여기서 알린다.
        if APP_POLICY[payload.app] == POLICY_AUTO:
            raise HTTPException(
                status_code=400,
                detail=f"{payload.app}는 로그인하면 열리는 앱이라 권한만 거둘 수 없습니다.",
            )
        db.delete(grant)
    db.commit()
    return {"id": profile.id, "app": payload.app, "isApproved": payload.is_approved}


class OperatorIn(BaseModel):
    is_operator: bool = Field(alias="isOperator")

    model_config = {"populate_by_name": True}


@router.put("/users/{user_id}/operator")
def set_operator(
    user_id: str,
    payload: OperatorIn,
    user: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """그 사람을 **자기 학번의** 운영자로 세우거나 내린다. 플랫폼 관리자만 한다.

    운영자 역할에는 학번이 같이 적힌다(`app_grant.cohort`). 그 사람이 학번을 옮기면 옮겨 간 곳에서는
    운영자가 아니고, 돌아오면 다시 운영자다."""
    profile = cohorts.person(db, user_id, user.cohort, platform=True)
    if profile is None:
        raise HTTPException(status_code=404, detail="계정을 찾을 수 없습니다.")
    grant = db.get(AppGrant, (user_id, APP_STUDYEZ))
    if payload.is_operator:
        if not profile.cohort:
            raise HTTPException(status_code=400, detail="학번을 고르지 않은 사람은 운영자로 세울 수 없습니다.")
        if grant is None:
            raise HTTPException(status_code=400, detail="먼저 승인하세요.")
        grant.role, grant.cohort = ROLE_ADMIN, profile.cohort
    elif grant is not None and grant.cohort:
        # 학번이 적힌 admin 역할만 내린다. 학번 없는 admin 역할(플랫폼 관리자의 옛 줄)은 건드리지 않는다.
        grant.role, grant.cohort = ROLE_MEMBER, None
    db.commit()
    return {"id": profile.id, "isOperator": payload.is_operator, "cohort": profile.cohort}


@router.get("/timetable-events")
def timetable_events(
    date: Date,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """손으로 매칭을 고칠 때 고를 후보."""
    events = db.scalars(
        select(TimetableEvent)
        .where(TimetableEvent.date == date)
        .order_by(TimetableEvent.start_time, TimetableEvent.title)
    ).all()
    return [
        {
            "id": event.id,
            "startTime": event.start_time,
            "slot": event.slot,
            "title": event.title,
            "details": event.details,
            "professor": event.professor,
            "category": event.category,
        }
        for event in events
    ]
