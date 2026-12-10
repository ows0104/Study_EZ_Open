"""자유 노트의 「메모 모음」: 퀴즈·족보 「내 메모」를 강의별로 모은 읽기 전용 글.

docs/changes/2026-12-10-memo-collection, 사용자(12-10) 「족보/퀴즈 메모에 한 메모가 자유메모(전체)에서 모아서 볼 수 있는
게시글이 자동으로 생겼으면 … 대제목으로 각 단원(강의록)의 제목 … 중제목으로 퀴즈인지 족보 메모인지 … 추가한 순서대로」.

저장하는 글이 아니다. 열 때마다 두 곳의 메모를 읽어 모은다 — 메모를 고치면 따라 바뀌고, 여기에는 쓰는 경로가 없다.
강의는 날짜순. 퀴즈 판의 강의와 족보의 시간표 칸이 같은 강의면(lecture.timetable_event_id) 한 제목 아래에 선다.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser, require_approved_user
from app.database import get_db
from app.models import TimetableEvent
from app.routes import jokbo, root_learning

router = APIRouter()

QUESTION_MAX = 160


def _utc(value: datetime) -> datetime:
    # sqlite는 시간대를 버린다. 저장값은 언제나 UTC다.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _question(text: str) -> str:
    """어느 문제의 메모인지 알아볼 한 줄: 첫 줄만, 굵게 표시(**)는 떼고, 길면 자른다."""
    line = next((part.strip() for part in (text or "").replace("**", "").splitlines() if part.strip()), "")
    return line if len(line) <= QUESTION_MAX else line[:QUESTION_MAX - 1].rstrip() + "…"


def _entries(memos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # 순서는 두 출처가 정해 온 그대로다(퀴즈: 처음 쓴 때, 족보: 마지막으로 고친 때).
    return [{"id": m["id"], "question": _question(m["question"]), "text": m["text"], "at": _utc(m["at"]).isoformat()} for m in memos]


@router.get("/me/memo-collection")
def memo_collection(user: CurrentUser = Depends(require_approved_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    lectures: dict[str, dict[str, Any]] = {}
    latest: datetime | None = None

    def touch(memos: list[dict[str, Any]]) -> None:
        nonlocal latest
        for memo in memos:
            when = _utc(memo["updated"])
            latest = when if latest is None or when > latest else latest

    for found in root_learning.memo_lectures(db, user):
        key = f"event:{found['eventId']}" if found["eventId"] else f"lecture:{found['subject']}/{found['runId']}"
        lectures[key] = {"key": key, "title": found["title"], "date": found["date"], "quiz": _entries(found["memos"]), "jokbo": []}
        touch(found["memos"])
    for found in jokbo.memo_events(db, user):
        key = f"event:{found['eventId']}"
        entry = lectures.get(key)
        if entry is None:
            date = found["date"]
            if not date:
                event = db.get(TimetableEvent, found["eventId"])
                date = event.date.isoformat() if event else ""
            entry = lectures[key] = {"key": key, "title": found["title"], "date": date, "quiz": [], "jokbo": []}
        entry["jokbo"] = _entries(found["memos"])
        touch(found["memos"])
    ordered = sorted(lectures.values(), key=lambda l: (l["date"] or "9999", l["key"]))
    return {"updatedAt": latest.isoformat() if latest else "", "lectures": ordered}
