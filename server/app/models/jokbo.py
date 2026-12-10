"""족보 오답노트(2026-11-14). 사람·족보 문항마다 한 줄.

족보 문서는 R2에 있다(`routes/jokbo.py`). 여기에는 그 문항을 **이 사람이 어떻게 풀었고
오답노트에 어떤 표시를 했는지**만 둔다. 문항 id(`pe_2023_12_030`)는 족보 원천의 id라
족보를 다시 빌드해도 그대로다(합친 문제는 대표 문항의 `mergedFrom`에 남는다).

band  오답노트 표시. high 틀림 · mid 좁혀서 · low 헷갈림 · NULL 표시 없음.
      족보 퀴즈에서 틀리면 high가 붙고, 사람이 손으로 바꾸거나 뗀다.

`jokbo_round`(2026-11-14): 족보 1회독 = 한 줄. 진입 화면에서 고른 범위를 끝까지 풀고 마무리 화면에
닿으면 웹이 한 줄을 더한다(「틀린 문제 다시」는 세지 않는다). 시간표 칸(event_id)에 붙는다 — 족보가 칸에 붙으므로.

`jokbo_run`(2026-12-02-jokbo-run-sync): 끝나지 않은 족보 판(이어풀기) = 사람·자리마다 한 줄.
자리는 `mix`(모아풀기, 하나) 또는 `event:<칸>`(강의 하나 족보). payload는 웹의 저장 판(문항 키 순서·결과)이고
서버는 해석하지 않는다. 폰·PC가 같은 판을 이어 푼다. 끝 화면에 닿으면 웹이 지운다.

`jokbo_note`(2026-12-03-jokbo-memo-star): 사람·족보 문항마다 「내 메모」와 별표. 풀이 기록(`jokbo_mark`)과 따로 둔다 —
Z로 답을 취소해 풀이 줄이 지워져도 메모·별표는 남고, 표가 새것이라 옛 서버 코드가 읽는 표는 그대로다.

`jokbo_item_fix`(2026-12-10-jokbo-site-fix): 관리자가 사이트에서 고친 문항 = 칸·문항마다 한 줄. 족보 문서(R2)는 그대로 두고
문서를 내려줄 때 얹는다 — 러너가 족보를 다시 올려도 남는다. `patch`는 바꾼 칸만(계약 `studyez_contracts/jokbo/fix.py`),
`original`은 고칠 때 그 칸들의 원래 값(되짚어 보는 기록).
"""

from datetime import datetime

from sqlalchemy import DDL, JSON, DateTime, Index, Integer, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import _now

BANDS = ("high", "mid", "low")


class JokboMark(Base):
    __tablename__ = "jokbo_mark"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    band: Mapped[str | None] = mapped_column(String(8), nullable=True)
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    right_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_result: Mapped[str | None] = mapped_column(String(12), nullable=True)  # correct|wrong|ungraded
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (Index("ix_jokbo_mark_user_band", "user_id", "band"),)


class JokboRound(Base):
    __tablename__ = "jokbo_round"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    __table_args__ = (Index("ix_jokbo_round_user_event", "user_id", "event_id"),)


class JokboRun(Base):
    __tablename__ = "jokbo_run"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    slot: Mapped[str] = mapped_column(String(80), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class JokboNote(Base):
    __tablename__ = "jokbo_note"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    memo: Mapped[str | None] = mapped_column(Text, nullable=True)
    starred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    __table_args__ = (Index("ix_jokbo_note_user_event", "user_id", "event_id"),)


class JokboItemFix(Base):
    __tablename__ = "jokbo_item_fix"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    patch: Mapped[dict] = mapped_column(JSON, nullable=False)
    original: Mapped[dict] = mapped_column(JSON, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    editor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


# Supabase 공개 API에서는 못 읽는다. 서버 DB 역할은 RLS를 우회하고 HTTP 경로가 소유자를 확인한다.
for _table in (JokboMark.__table__, JokboRound.__table__, JokboRun.__table__, JokboNote.__table__,
               JokboItemFix.__table__):
    event.listen(_table, "after_create",
                 DDL(f"ALTER TABLE {_table.name} ENABLE ROW LEVEL SECURITY").execute_if(dialect="postgresql"))
