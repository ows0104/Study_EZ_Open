"""강의별 족보 풀이(jokbo-solve/1). 시간표 칸 하나에 족보 한 벌.

**강의(Lecture)가 아니라 시간표 칸(`TimetableEvent.id`)에 붙는다.** 족보는 올해 필기가
올라오기 전부터 있다 — 필기가 없으면 Lecture 행이 없어서 강의에 붙이면 절반의 칸에서 못 푼다.

족보 문서는 R2다. 문서 한 벌 `jokbo-solve/<eventId>.json`과
그림 `jokbo-solve/figures/<이름>`. 그림은 서명 URL로 나간다(`<img>`라 CORS가 필요 없다).

`audience`가 `admin`이면 관리자에게만 보인다. 해설·교정을 사이트에서 먼저 확인하고 연다.
문서는 러너가 `runner.jokbo_solve upload`로 올리고, 올릴 때 공용 계약으로 다시 검사한다.

사이트 교정(2026-12-10, `jokbo_item_fix`): 관리자가 문항의 발문·선지·답·해설을 사이트에서 고친다.
문서(R2)는 그대로 두고 내려줄 때 얹는다(`_with_fixes`) — 러너가 족보를 다시 올려도 교정이 남는다.

오답노트(2026-11-14)는 사람별 기록이라 DB 표 `jokbo_mark`에 둔다. 족보 퀴즈에서 틀리면
「틀림」 표시가 붙고, 사람이 상·중·하로 바꾸거나 뗀다. 오답노트는 강의를 가리지 않고 한 화면이다.

같은 족보를 쓰는 칸(2026-12-10-jokbo-shared-sync): 2시간 강의의 둘째 칸·연구윤리 사례학습은 첫 칸 문서를
그대로 한 벌 더 받는다(문항 id가 같고 `lecture.alsoOf`에 첫 칸 id). 풀이 기록·메모는 (사람, 문항 id) 한 줄이라
칸 하나에서 풀면 다른 칸에서도 보여야 한다 — 그래서 칸의 기록은 `event_id`가 아니라 그 칸 문서의 문항 id로 읽고,
칸마다 세는 회독은 같은 족보 칸 모두에 함께 적는다.
"""

from __future__ import annotations

import io
import json
import re
import time
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import cohorts
from app.auth import CurrentUser, require_admin, require_approved_user, require_runner
from app.database import get_db
from app.models import JokboItemFix, JokboMark, JokboNote, JokboRound, JokboRun, TimetableEvent
from app.models.base import _now
from app.routes.common import storage_or_503
from studyez_contracts.jokbo import JokboSolveError, apply_site_fix, site_patch, validate_lecture

router = APIRouter()
admin_router = APIRouter()

PREFIX = "jokbo-solve"
FIGURE = re.compile(r"^[A-Za-z0-9_.-]+\.(png|jpg|jpeg|gif|webp)$")
FIGURE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
MAX_FIGURE = 5 * 1024 * 1024
Audience = Literal["admin", "all"]


def _doc_key(event_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", event_id):
        raise HTTPException(status_code=404, detail="시간표 칸을 찾을 수 없습니다.")
    return f"{PREFIX}/{event_id}.json"


def _figure_key(name: str, cohort: str | None) -> str:
    """그림 이름은 러너가 짓고 학번을 모른다. 새 학번은 자기 자리(`figures/<학번>/`)에 두어 같은 이름이 덮어쓰지 않게 한다.
    첫 학번의 키는 예전 그대로다."""
    if not FIGURE.match(name):
        raise HTTPException(status_code=422, detail="그림 이름이 올바르지 않습니다.")
    cohort = cohort or cohorts.NOBODY  # 학번 없는 사람은 첫 학번이 아니다
    return f"{PREFIX}/figures/{name}" if cohorts.inherits(cohort) else f"{PREFIX}/figures/{cohort or '-'}/{name}"


def _load(event_id: str) -> dict[str, Any] | None:
    raw = storage_or_503().get_bytes(_doc_key(event_id))
    return json.loads(raw) if raw else None


# 풀 때마다 문서를 R2에서 다시 읽지 않는다. 올리면 이 프로세스의 것은 바로 비우고,
# 다른 프로세스도 길어야 이만큼 뒤에 새 문서를 본다.
_CACHE_SECONDS = 60.0
_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}


def _load_cached(event_id: str) -> dict[str, Any] | None:
    hit = _cache.get(event_id)
    if hit and time.monotonic() - hit[0] < _CACHE_SECONDS:
        return hit[1]
    stored = _load(event_id)
    _cache[event_id] = (time.monotonic(), stored)
    return stored


def _visible(stored: dict[str, Any] | None, user: CurrentUser) -> dict[str, Any]:
    if stored is None or (stored.get("audience") != "all" and not user.manages):
        raise HTTPException(status_code=404, detail="이 강의의 족보가 아직 없습니다.")
    return stored


def _fix_evidence(row: JokboItemFix) -> str:
    return f"사이트 교정 {row.updated_at:%Y-%m-%d}"


def _with_fixes(db: Session, stored: dict[str, Any]) -> dict[str, Any]:
    """사이트 교정을 얹은 문서. 받은 것(캐시일 수 있다)은 바꾸지 않는다.

    다시 올린 문서와 안 맞게 된 교정(선지 수가 달라졌다 등)은 얹지 않고 원문을 내준다 — 족보가 안 열리는 것보다 낫다.
    교정은 같은 족보를 쓰는 칸들의 첫 칸 id(`_group`)에 적는다 — 한 칸에서 고치면 사본 칸에도 보인다.
    """
    doc = stored["doc"]
    rows = {row.item_id: row for row in db.scalars(
        select(JokboItemFix).where(JokboItemFix.event_id == _group(doc)))}
    if not rows:
        return stored
    items = []
    for item in doc["items"]:
        row = rows.get(item["id"])
        if row is not None:
            try:
                item = apply_site_fix(item, row.patch, row.note, _fix_evidence(row))
            except JokboSolveError:
                pass
        items.append(item)
    return {**stored, "doc": {**doc, "items": items}}


def doc_item_ids(doc: dict[str, Any]) -> set[str]:
    """문서의 문항 id와 다른 해 사본으로 합쳐진 옛 id(`find_item`이 찾는 것과 같다)."""
    ids: set[str] = set()
    for item in doc["items"]:
        ids.add(item["id"])
        ids.update(m["id"] for m in item.get("mergedFrom") or [] if isinstance(m.get("id"), str))
    return ids


def _shown_items(event_id: str, user: CurrentUser) -> set[str] | None:
    """이 칸의 기록을 읽을 문항 id. 문서를 못 읽으면 None — 그때는 예전처럼 `event_id`로 읽는다."""
    try:
        return doc_item_ids(_visible(_load_cached(event_id), user)["doc"])
    except HTTPException:
        return None


def _of_event(query, model, event_id: str, user: CurrentUser):
    """한 칸의 기록: 그 칸 문서에 실린 문항이면 어느 칸에서 남긴 것이든(같은 족보를 쓰는 칸끼리 함께 쓴다)."""
    ids = _shown_items(event_id, user)
    return query.where(model.event_id == event_id) if ids is None else query.where(model.item_id.in_(ids))


def _group(doc: dict[str, Any]) -> str:
    """같은 족보 문서를 쓰는 칸들의 이름: 첫 칸 id. 둘째 칸 문서는 빌드가 `alsoOf`에 첫 칸을 적는다."""
    lecture = doc["lecture"]
    return lecture.get("alsoOf") or lecture["eventId"]


def same_jokbo_events(db: Session, event_id: str, stored: dict[str, Any], user: CurrentUser) -> list[str]:
    """이 칸과 같은 족보 문서를 쓰는 다른 칸. 둘째 칸은 첫 칸과 같은 날이라 그날 칸의 문서만 읽어 본다."""
    event = db.get(TimetableEvent, event_id)
    if event is None:
        return []
    group = _group(stored["doc"])
    others = db.scalars(select(TimetableEvent.id).where(TimetableEvent.date == event.date,
                                                        TimetableEvent.id != event_id)).all()
    out = []
    for other in others:
        try:
            doc = _visible(_load_cached(other), user)["doc"]
        except HTTPException:
            continue
        if _group(doc) == group:
            out.append(other)
    return out


def summary_of(stored: dict[str, Any]) -> dict[str, Any]:
    doc = stored["doc"]
    sections = doc["sections"]
    return {
        "eventId": doc["lecture"]["eventId"],
        "audience": stored.get("audience", "admin"),
        "items": len(doc["items"]),
        "sameItems": sum(len(s["itemIds"]) for s in sections if s["kind"] == "same"),
        "otherItems": sum(len(s["itemIds"]) for s in sections if s["kind"] == "other"),
        "unknownItems": sum(len(s["itemIds"]) for s in sections if s["kind"] == "unknown"),
    }


@router.get("/jokbo/events/{event_id}/summary")
def jokbo_summary(event_id: str, user: CurrentUser = Depends(require_approved_user)) -> dict[str, Any]:
    return summary_of(_visible(_load(event_id), user))


class SummariesIn(BaseModel):
    eventIds: list[str] = Field(min_length=1, max_length=200)


@router.post("/jokbo/summaries")
def jokbo_summaries(payload: SummariesIn, user: CurrentUser = Depends(require_approved_user),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """여러 시간표 칸의 족보 요약(족보 모아풀기, docs/changes/2026-11-18-jokbo-mix). 강의 목록이 체크할 칸을 안다.

    족보가 없거나 이 사람에게 안 보이는(관리자만) 칸은 빠진다. 문서는 60초 캐시로 읽고 칸들을 나란히 읽는다."""
    from concurrent.futures import ThreadPoolExecutor
    ids = [e for e in dict.fromkeys(payload.eventIds) if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", e)]
    # 문서는 칸 id로 저장소에서 읽는다. 다른 학번의 칸은 읽기 전에 뺀다.
    ids = cohorts.events_shown(db, ids)
    storage_or_503()
    with ThreadPoolExecutor(max_workers=8) as pool:
        stored = list(pool.map(_load_cached, ids))
    shown = [doc for doc in stored if doc is not None and (doc.get("audience") == "all" or user.manages)]
    # 「오늘」의 미열람 족보(2026-12-08-today-planner): 같은 교수 문제 중 이 사람이 한 번이라도 푼 수.
    same = {doc["doc"]["lecture"]["eventId"]: {i for s in doc["doc"]["sections"] if s["kind"] == "same" for i in s["itemIds"]}
            for doc in shown}
    # 어느 칸에서 풀었든 센다 — 같은 족보를 쓰는 칸(2026-12-10-jokbo-shared-sync)은 하나만 풀어도 함께 준다.
    seen: dict[str, int] = {}
    wanted = set().union(*same.values()) if same else set()
    if wanted:
        answered = set(db.scalars(select(JokboMark.item_id).where(
            JokboMark.user_id == user.id, JokboMark.item_id.in_(wanted), JokboMark.answered_at.is_not(None))))
        for event_id, ids in same.items():
            seen[event_id] = len(ids & answered)
    out = []
    for doc in shown:
        summary = summary_of(doc)
        out.append({**summary, "sameSeen": seen.get(summary["eventId"], 0)})
    return {"summaries": out}


@router.get("/jokbo/events/{event_id}")
def jokbo_document(event_id: str, user: CurrentUser = Depends(require_approved_user),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    stored = _with_fixes(db, _visible(_load(event_id), user))
    storage = storage_or_503()
    doc = stored["doc"]
    for item in doc["items"]:
        for fig in item.get("figures", []):
            ext = fig["file"].rsplit(".", 1)[-1].lower()
            fig["url"] = storage.presign_download(_figure_key(fig["file"], user.cohort), inline=True,
                                                  content_type=FIGURE_TYPES.get(ext, "image/png"))
    return {**summary_of(stored), "uploadedAt": stored.get("uploadedAt"), "doc": doc}


@admin_router.put("/jokbo/figures/{name}")
async def put_jokbo_figure(name: str, request: Request, user: CurrentUser = Depends(require_runner)) -> dict[str, Any]:
    key = _figure_key(name, user.cohort)
    body = await request.body()
    if not body or len(body) > MAX_FIGURE:
        raise HTTPException(status_code=413, detail="그림은 5MB 이하만 올릴 수 있습니다.")
    storage = storage_or_503()
    ext = name.rsplit(".", 1)[-1].lower()
    storage.upload_fileobj(io.BytesIO(body), key, content_type=FIGURE_TYPES[ext])
    return {"name": name, "size": len(body)}


@admin_router.get("/jokbo/figures/{name}")
def head_jokbo_figure(name: str, user: CurrentUser = Depends(require_runner)) -> dict[str, Any]:
    head = storage_or_503().head(_figure_key(name, user.cohort))
    return {"name": name, "size": int(head.get("ContentLength", 0)) if head else None}


@admin_router.put("/jokbo/events/{event_id}")
def put_jokbo(
    event_id: str,
    doc: dict[str, Any] = Body(...),
    audience: Audience = Query("admin"),
    user: CurrentUser = Depends(require_runner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    key = _doc_key(event_id)
    if db.get(TimetableEvent, event_id) is None:
        raise HTTPException(status_code=404, detail="시간표 칸을 찾을 수 없습니다.")
    try:
        validate_lecture(doc)
    except JokboSolveError as cause:
        raise HTTPException(status_code=422, detail=f"jokbo-solve/1 계약 위반: {cause}") from cause
    if doc["lecture"]["eventId"] != event_id:
        raise HTTPException(status_code=422, detail="문서의 eventId가 경로와 다릅니다.")
    storage = storage_or_503()
    missing = sorted({f["file"] for it in doc["items"] for f in it.get("figures", [])
                      if storage.head(_figure_key(f["file"], user.cohort)) is None})
    if missing:
        raise HTTPException(status_code=409, detail={"code": "figures_missing", "files": missing})
    stored = {"audience": audience, "uploadedAt": datetime.now(UTC).isoformat(timespec="seconds"), "doc": doc}
    storage.upload_fileobj(io.BytesIO(json.dumps(stored, ensure_ascii=False).encode("utf-8")), key,
                           content_type="application/json")
    _cache.pop(event_id, None)
    return summary_of(stored)


# ─────────────────────────────────────────────── 사이트 교정(2026-12-10-jokbo-site-fix)

class FixExplainIn(BaseModel):
    text: str | None = Field(None, max_length=8000)
    choiceNotes: list[str] | None = Field(None, max_length=20)
    caution: str | None = Field(None, max_length=4000)


class FixIn(BaseModel):
    """폼의 지금 값 전부. 서버가 원래 문항과 다른 칸만 남겨 저장한다. 안 보낸 칸은 안 바꾼 것이다."""
    note: str = Field(min_length=1, max_length=500)
    stem: str | None = Field(None, max_length=20000)
    sharedPrompt: str | None = Field(None, max_length=20000)
    choices: list[str] | None = Field(None, max_length=20)
    answers: list[int] | None = Field(None, max_length=20)
    answerMode: Literal["one_of", "all_of"] | None = None
    allCorrect: bool | None = None
    explanation: FixExplainIn | None = None
    # 답을 바꾸면 이미 푼 사람의 맞음·틀림이 뒤집힌다. 켜면 이 문항의 풀이 기록(오답노트 표시 포함)을 모두 지운다.
    resetMarks: bool = False


def _base_item(event_id: str, item_id: str) -> tuple[dict[str, Any], str]:
    """족보 원문의 문항과 교정을 적을 칸 id(같은 족보를 쓰는 칸들의 첫 칸)."""
    stored = _load(event_id)
    item = next((it for it in stored["doc"]["items"] if it["id"] == item_id), None) if stored else None
    if item is None:
        raise HTTPException(status_code=404, detail="족보 문항을 찾을 수 없습니다.")
    return item, _group(stored["doc"])


@admin_router.put("/jokbo/events/{event_id}/items/{item_id}/fix")
def put_jokbo_fix(
    event_id: str,
    item_id: str,
    body: FixIn,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """문항 하나의 교정을 저장한다(있으면 바꾼다). 원래 문항과 같은 값만 보내면 422 — 되돌리기는 DELETE다."""
    base, group = _base_item(event_id, item_id)
    wanted = body.model_dump(exclude={"note", "resetMarks"}, exclude_none=True)
    patch = site_patch(base, wanted)
    if not patch:
        raise HTTPException(status_code=422, detail="원래 문항에서 바뀐 것이 없습니다.")
    row = db.get(JokboItemFix, (group, item_id))
    now = _now()
    if row is None:
        row = JokboItemFix(event_id=group, item_id=item_id, created_at=now)
        db.add(row)
    row.patch = patch
    row.original = {k: base.get(k) for k in patch if k != "explanation"} | (
        {"explanation": {k: (base.get("explanation") or {}).get(k) for k in patch["explanation"]}}
        if "explanation" in patch else {})
    row.note = body.note.strip()
    row.editor_id = user.id
    row.updated_at = now
    try:
        item = apply_site_fix(base, patch, row.note, _fix_evidence(row))
    except JokboSolveError as cause:
        db.rollback()
        raise HTTPException(status_code=422, detail=f"교정한 문항이 계약에 안 맞습니다: {cause}") from cause
    cleared = 0
    if body.resetMarks:
        ids = [item_id, *(m["id"] for m in base.get("mergedFrom") or [])]
        # 기록은 (사람, 문항 id) 한 줄이고 event_id는 마지막으로 푼 칸이다 — 같은 족보 칸 어디서 풀었든 지운다.
        cleared = db.execute(delete(JokboMark).where(JokboMark.item_id.in_(ids))).rowcount or 0
    db.commit()
    return {"item": item, "clearedMarks": cleared}


@admin_router.delete("/jokbo/events/{event_id}/items/{item_id}/fix")
def delete_jokbo_fix(
    event_id: str,
    item_id: str,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """교정을 지우고 족보 원문으로 돌린다. 풀이 기록은 건드리지 않는다."""
    base, group = _base_item(event_id, item_id)
    row = db.get(JokboItemFix, (group, item_id))
    if row is None:
        raise HTTPException(status_code=404, detail="이 문항에는 사이트 교정이 없습니다.")
    db.delete(row)
    db.commit()
    return {"item": base}


# ─────────────────────────────────────────────── 오답노트

Band = Literal["high", "mid", "low"]
BAND_ORDER = {"high": 0, "mid": 1, "low": 2}


class AnswerIn(BaseModel):
    result: Literal["correct", "wrong", "ungraded"]


class MarkIn(BaseModel):
    band: Band | None


class MarkBefore(BaseModel):
    """답을 기록하기 직전 값. 줄이 없었으면 모두 null."""
    band: Band | None = None
    markedAt: datetime | None = None
    lastResult: Literal["correct", "wrong", "ungraded"] | None = None
    answeredAt: datetime | None = None


class AnswerUndoIn(BaseModel):
    result: Literal["correct", "wrong", "ungraded"]
    before: MarkBefore


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()


def mark_json(row: JokboMark) -> dict[str, Any]:
    return {
        "itemId": row.item_id,
        "eventId": row.event_id,
        "band": row.band,
        "wrongCount": row.wrong_count,
        "rightCount": row.right_count,
        "lastResult": row.last_result,
        "answeredAt": _iso(row.answered_at),
        "markedAt": _iso(row.marked_at),
    }


def find_item(doc: dict[str, Any], item_id: str) -> dict[str, Any] | None:
    """보이는 문항. 다시 빌드해 다른 해 사본으로 합쳐졌으면 대표 문항이다."""
    for item in doc["items"]:
        if item["id"] == item_id:
            return item
    for item in doc["items"]:
        if any(m.get("id") == item_id for m in item.get("mergedFrom") or []):
            return item
    return None


def _item_for_write(event_id: str, item_id: str, user: CurrentUser) -> None:
    stored = _visible(_load_cached(event_id), user)
    if find_item(stored["doc"], item_id) is None:
        raise HTTPException(status_code=404, detail="족보 문항을 찾을 수 없습니다.")


def _row(db: Session, user: CurrentUser, event_id: str, item_id: str) -> JokboMark:
    row = db.get(JokboMark, (user.id, item_id))
    if row is None:
        row = JokboMark(user_id=user.id, item_id=item_id, event_id=event_id, wrong_count=0, right_count=0)
        db.add(row)
    row.event_id = event_id
    return row


@router.get("/jokbo/marks")
def jokbo_marks(
    event_id: str | None = Query(None, alias="eventId"),
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(JokboMark).where(JokboMark.user_id == user.id)
    if event_id:
        query = _of_event(query, JokboMark, event_id, user)
    return {"marks": [mark_json(row) for row in db.scalars(query)]}


@router.post("/jokbo/events/{event_id}/items/{item_id}/answer")
def jokbo_answer(
    event_id: str,
    item_id: str,
    body: AnswerIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """족보 퀴즈에서 한 문제를 풀었다. 틀리면 오답노트에 「틀림」으로 담는다.

    맞혀도 표시는 떼지 않는다 — 떼는 것은 사람이 한다(오답노트에서 다시 보고 판단한다).
    """
    _item_for_write(event_id, item_id, user)
    row = _row(db, user, event_id, item_id)
    # 족보 풀이 Z로 답을 취소할 때(2026-11-24) 이 값으로 돌린다.
    before = {"band": row.band, "markedAt": _iso(row.marked_at),
              "lastResult": row.last_result, "answeredAt": _iso(row.answered_at)}
    now = _now()
    if body.result == "wrong":
        row.wrong_count = (row.wrong_count or 0) + 1
        if row.band != "high":
            row.band = "high"
            row.marked_at = now
    elif body.result == "correct":
        row.right_count = (row.right_count or 0) + 1
    row.last_result = body.result
    row.answered_at = now
    row.updated_at = now
    db.commit()
    return {**mark_json(row), "before": before}


@router.post("/jokbo/events/{event_id}/items/{item_id}/answer/undo")
def jokbo_answer_undo(
    event_id: str,
    item_id: str,
    body: AnswerUndoIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """족보 풀이에서 Z로 고른 답을 취소한다(2026-11-24 사용자 「체크한 답도 취소」).

    `answer`가 돌려준 `before`로 표시·마지막 결과·풀이 시각을 돌리고 그 답의 횟수를 하나 뺀다.
    처음 푼 문항이었으면(남는 기록이 없으면) 줄을 지운다.
    """
    _item_for_write(event_id, item_id, user)
    row = db.get(JokboMark, (user.id, item_id))
    if row is None or row.last_result != body.result:
        raise HTTPException(status_code=409, detail="취소할 수 있는 마지막 풀이가 아닙니다.")
    if body.result == "wrong":
        row.wrong_count = max(0, (row.wrong_count or 0) - 1)
    elif body.result == "correct":
        row.right_count = max(0, (row.right_count or 0) - 1)
    before = body.before
    row.band = before.band
    row.marked_at = before.markedAt
    row.last_result = before.lastResult
    row.answered_at = before.answeredAt
    row.updated_at = _now()
    out = mark_json(row)
    if not row.wrong_count and not row.right_count and row.band is None and row.answered_at is None:
        db.delete(row)
    db.commit()
    return out


@router.put("/jokbo/events/{event_id}/items/{item_id}/mark")
def jokbo_mark(
    event_id: str,
    item_id: str,
    body: MarkIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """오답노트 표시를 바꾸거나(상·중·하) 뗀다(null). 푼 기록은 그대로 둔다."""
    _item_for_write(event_id, item_id, user)
    row = _row(db, user, event_id, item_id)
    now = _now()
    if row.band != body.band:
        row.band = body.band
        row.marked_at = now if body.band else None
    row.updated_at = now
    db.commit()
    return mark_json(row)


@router.get("/jokbo/wrong-notes")
def jokbo_wrong_notes(
    event: list[str] = Query([]),
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """표시가 붙은 족보 문항. `event`(시간표 칸 ID, 여러 개)를 주면 그 칸의 것만, 없으면 전부.

    오답노트는 고른 블럭의 칸만 묻는다(docs/changes/2026-12-08-wrongnote-block): 전부 읽으면 지난 블럭
    족보까지 열고 그림 주소를 서명해 느렸다.

    순서: 상 → 중 → 하, 그 안은 강의 날짜 → 족보에 실린 순서.
    족보가 내려갔거나(볼 수 없음) 다시 빌드해 문항이 사라졌으면 `missing`으로만 센다.
    """
    query = select(JokboMark).where(JokboMark.user_id == user.id, JokboMark.band.is_not(None))
    if event:
        query = query.where(JokboMark.event_id.in_(set(event)))
    rows = list(db.scalars(query))
    notes = {n.item_id: n for n in db.scalars(select(JokboNote).where(JokboNote.user_id == user.id))} if rows else {}
    storage = storage_or_503() if rows else None
    docs: dict[str, dict[str, Any] | None] = {}
    out: list[dict[str, Any]] = []
    missing = 0
    seen: set[str] = set()
    for row in rows:
        if row.event_id not in docs:
            stored = _load_cached(row.event_id)
            docs[row.event_id] = (_with_fixes(db, stored)
                                  if stored and (stored.get("audience") == "all" or user.manages) else None)
        stored = docs[row.event_id]
        item = find_item(stored["doc"], row.item_id) if stored else None
        if item is None:
            missing += 1
            continue
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        doc = stored["doc"]
        section = next((s for s in doc["sections"] if item["id"] in s["itemIds"]), None)
        figures = []
        for fig in item.get("figures", []):
            ext = fig["file"].rsplit(".", 1)[-1].lower()
            figures.append({**fig, "url": storage.presign_download(
                _figure_key(fig["file"], user.cohort), inline=True, content_type=FIGURE_TYPES.get(ext, "image/png"))})
        lecture = doc["lecture"]
        out.append({
            "mark": mark_json(row),
            **_note_fields(notes.get(item["id"]) or notes.get(row.item_id)),
            "lecture": {"eventId": lecture["eventId"], "number": lecture["number"], "title": lecture["title"],
                        "date": lecture.get("date", "")},
            "kind": section["kind"] if section else "unknown",
            "professors": section["professors"] if section else [],
            "order": doc["items"].index(item),
            "item": {**item, "figures": figures},
        })
    out.sort(key=lambda e: (BAND_ORDER.get(e["mark"]["band"], 9), e["lecture"]["date"], e["order"]))
    for entry in out:
        del entry["order"]
    return {"items": out, "missing": missing}


# ─────────────────────────────────────────────── 내 메모·별표(2026-12-03-jokbo-memo-star)

MEMO_MAX = 2000


class MemoIn(BaseModel):
    text: str = Field(max_length=MEMO_MAX)


class StarIn(BaseModel):
    starred: bool


def note_json(row: JokboNote) -> dict[str, Any]:
    return {"itemId": row.item_id, "eventId": row.event_id, "memo": row.memo or "", "starred": row.starred_at is not None}


def _note_fields(row: JokboNote | None) -> dict[str, Any]:
    return {"memo": (row.memo or "") if row else "", "starred": bool(row and row.starred_at is not None)}


def _note_write(db: Session, user: CurrentUser, event_id: str, item_id: str, change) -> dict[str, Any]:
    """메모·별표 한 줄을 고친다. 둘 다 비면 줄을 지운다."""
    _item_for_write(event_id, item_id, user)
    row = db.get(JokboNote, (user.id, item_id))
    fresh = row is None
    if row is None:
        row = JokboNote(user_id=user.id, item_id=item_id, event_id=event_id)
    row.event_id = event_id
    change(row)
    row.updated_at = _now()
    out = note_json(row)
    empty = not row.memo and row.starred_at is None
    if fresh and not empty:
        db.add(row)
    elif not fresh and empty:
        db.delete(row)
    db.commit()
    return out


@router.get("/jokbo/notes")
def jokbo_notes(
    event_id: str | None = Query(None, alias="eventId"),
    starred: bool = Query(False),
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """이 사람의 메모·별표. `eventId`로 한 칸만, `starred=true`로 별표 문항만(별표만 모아풀기가 칸 목록을 여기서 얻는다)."""
    query = select(JokboNote).where(JokboNote.user_id == user.id)
    if event_id:
        query = _of_event(query, JokboNote, event_id, user)
    if starred:
        query = query.where(JokboNote.starred_at.is_not(None)).order_by(JokboNote.starred_at)
    return {"notes": [note_json(row) for row in db.scalars(query)]}


def memo_events(db: Session, user: CurrentUser) -> list[dict[str, Any]]:
    """이 사람이 족보 문항에 남긴 「내 메모」를 시간표 칸별로(자유 노트의 「메모 모음」, routes/memo_collection.py).

    볼 수 있는 족보의, 지금도 있는 문항의 메모만(오답노트와 같다). 순서는 마지막으로 고친 때 —
    족보 메모는 처음 쓴 때를 따로 두지 않는다(jokbo_note.updated_at은 별표를 눌러도 바뀐다). 읽기 전용.
    """
    rows = list(db.scalars(select(JokboNote).where(JokboNote.user_id == user.id, JokboNote.memo.is_not(None))
                           .order_by(JokboNote.updated_at, JokboNote.item_id)))
    docs: dict[str, dict[str, Any] | None] = {}
    out: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    for row in rows:
        if not row.memo:
            continue
        if row.event_id not in docs:
            stored = _load_cached(row.event_id)
            docs[row.event_id] = stored if stored and (stored.get("audience") == "all" or user.manages) else None
        stored = docs[row.event_id]
        item = find_item(stored["doc"], row.item_id) if stored else None
        if item is None or item["id"] in seen:
            continue
        seen.add(item["id"])
        lecture = stored["doc"]["lecture"]
        entry = out.setdefault(row.event_id, {
            "eventId": lecture["eventId"], "title": lecture["title"], "date": lecture.get("date", ""), "memos": []})
        year = item.get("yearLabel") or item.get("year")
        where = " ".join(str(part) for part in (year, f"{item['number']}번" if item.get("number") is not None else None) if part)
        entry["memos"].append({"id": f"{row.event_id}/{item['id']}", "question": " · ".join(part for part in (where, item.get("stem") or "") if part),
                               "text": row.memo, "at": row.updated_at, "updated": row.updated_at})
    return list(out.values())


@router.put("/jokbo/events/{event_id}/items/{item_id}/memo")
def jokbo_memo(
    event_id: str,
    item_id: str,
    body: MemoIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """문항 뒷면의 「내 메모」. 나만 본다. 빈 글이면 지운다."""
    text = body.text.strip()

    def change(row: JokboNote) -> None:
        row.memo = text or None

    return _note_write(db, user, event_id, item_id, change)


@router.put("/jokbo/events/{event_id}/items/{item_id}/star")
def jokbo_star(
    event_id: str,
    item_id: str,
    body: StarIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """별표를 붙이거나 뗀다. 오답노트 표시(모르겠음·주의)와는 별개다."""
    def change(row: JokboNote) -> None:
        if body.starred and row.starred_at is None:
            row.starred_at = _now()
        elif not body.starred:
            row.starred_at = None

    return _note_write(db, user, event_id, item_id, change)


# ─────────────────────────────────────────────── 회독

MAX_ROUNDS = 30


def jokbo_round_counts(db: Session, user_id: str, event_ids: list[str]) -> dict[str, int]:
    """시간표 칸마다 이 사람의 족보 회독 수. 없는 칸은 빠진다."""
    if not event_ids:
        return {}
    rows = db.execute(
        select(JokboRound.event_id, func.count())
        .where(JokboRound.user_id == user_id, JokboRound.event_id.in_(event_ids))
        .group_by(JokboRound.event_id)
    ).all()
    return {event_id: n for event_id, n in rows}


@router.post("/jokbo/events/{event_id}/rounds")
def add_jokbo_round(
    event_id: str,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """족보 1회독. 진입 화면에서 고른 범위를 끝까지 풀고 마무리 화면에 닿으면 웹이 부른다.

    같은 족보를 쓰는 다른 칸(2026-12-10-jokbo-shared-sync)에도 한 번씩 적는다 — 회독은 칸마다 센다."""
    stored = _visible(_load_cached(event_id), user)
    count = jokbo_round_counts(db, user.id, [event_id]).get(event_id, 0)
    if count >= MAX_ROUNDS:
        raise HTTPException(status_code=409, detail=f"족보 회독은 {MAX_ROUNDS}번까지 기록합니다.")
    db.add(JokboRound(id=uuid.uuid4().hex, user_id=user.id, event_id=event_id))
    others = same_jokbo_events(db, event_id, stored, user)
    full = {e for e, n in jokbo_round_counts(db, user.id, others).items() if n >= MAX_ROUNDS}
    for other in others:
        if other not in full:
            db.add(JokboRound(id=uuid.uuid4().hex, user_id=user.id, event_id=other))
    db.commit()
    return {"jokboRounds": count + 1}


# ─────────────────────────────────────────────── 이어풀기(2026-12-02-jokbo-run-sync)

# starred: 별표만 모아풀기(2026-12-03-jokbo-memo-star)의 판.
# wrong: 오답 풀기(2026-12-08-wrong-notes-redesign)의 판 — 오답노트 문항만 모아 푼다.
RUN_SLOT = re.compile(r"^(mix|starred|wrong|event:[A-Za-z0-9_-]{1,64})$")
RUN_MAX_BYTES = 256 * 1024
RUN_MAX_ITEMS = 5000


def _run_slot(slot: str) -> str:
    if not RUN_SLOT.match(slot):
        raise HTTPException(status_code=422, detail="이어풀기 자리가 올바르지 않습니다.")
    return slot


def _check_run(run: Any) -> dict[str, Any]:
    """웹 저장 판(resume.ts SavedRun)의 겉모양과 크기만 본다. 내용은 웹이 복원할 때 다시 맞춘다."""
    ok = (isinstance(run, dict) and run.get("v") == 1
          and isinstance(run.get("eventIds"), list) and 0 < len(run["eventIds"]) <= 200
          and all(isinstance(x, str) for x in run["eventIds"])
          and isinstance(run.get("items"), list) and 0 < len(run["items"]) <= RUN_MAX_ITEMS
          and all(isinstance(x, str) for x in run["items"])
          and isinstance(run.get("results"), list) and len(run["results"]) <= RUN_MAX_ITEMS
          and all(isinstance(r, dict) for r in run["results"]))
    if not ok:
        raise HTTPException(status_code=422, detail="이어풀기 판 모양이 올바르지 않습니다.")
    if len(json.dumps(run, ensure_ascii=False).encode("utf-8")) > RUN_MAX_BYTES:
        raise HTTPException(status_code=422, detail="이어풀기 판이 너무 큽니다.")
    return run


class RunIn(BaseModel):
    run: dict[str, Any]


@router.get("/jokbo/run")
def jokbo_run(
    slot: str = Query(...),
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """끝나지 않은 판. 없으면 `run: null`."""
    slot = _run_slot(slot)
    # 학번을 옮긴 사람의 옛 판. 그 칸이 지금 학번에 안 열려 있으면 이어 풀 것도 없다(줄은 지우지 않는다).
    if slot.startswith("event:") and not cohorts.events_shown(db, [slot[len("event:"):]]):
        return {"run": None, "updatedAt": None}
    row = db.get(JokboRun, (user.id, slot))
    return {"run": row.payload if row else None, "updatedAt": _iso(row.updated_at) if row else None}


@router.put("/jokbo/run")
def put_jokbo_run(
    payload: RunIn,
    slot: str = Query(...),
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """판을 덮어쓴다. 두 기기가 같은 판을 쓰면 나중 것이 남는다."""
    slot = _run_slot(slot)
    run = _check_run(payload.run)
    row = db.get(JokboRun, (user.id, slot))
    if row is None:
        row = JokboRun(user_id=user.id, slot=slot, payload=run)
        db.add(row)
    else:
        row.payload = run
        row.updated_at = _now()
    db.commit()
    return {"ok": True, "updatedAt": _iso(row.updated_at)}


@router.delete("/jokbo/run")
def delete_jokbo_run(
    slot: str = Query(...),
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """끝 화면에 닿은 판을 지운다. 없어도 성공."""
    row = db.get(JokboRun, (user.id, _run_slot(slot)))
    if row is not None:
        db.delete(row)
        db.commit()
    return {"ok": True}
