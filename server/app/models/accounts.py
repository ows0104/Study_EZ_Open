"""계정, 앱별 사용 권한, 공지사항."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DDL,
    JSON,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column
from studyez_contracts.cohorts import FIRST_COHORT, FIRST_COHORT_LABEL  # noqa: F401 - 여기서 다시 내보낸다

from app.database import Base
from app.models.base import _now


# ─────────────────────────────────────────────────────────────────────
# 학번. 시간표·강의·일감·운영자가 갈리는 단위다(docs/changes/2026-12-07-cohort-spaces).
# ─────────────────────────────────────────────────────────────────────

# FIRST_COHORT: 학번이 생기기 전부터 있던 줄 전부가 속하는 학번. 열을 붙일 때의 기본값이라 코드에 있다.
# 러너도 같은 값을 써야 해서 정의는 `studyez_contracts/cohorts.py`에 있다.
# 화면에 보이는 이름은 `cohort.label`이다 — 이 글자는 키일 뿐이다.


class Cohort(Base):
    """학번 하나. 격리 판정은 `app/cohorts.py`가 한다.

    runner_token_hash  이 학번 러너 토큰의 SHA-256. 값 자체는 두지 않는다.
    auto_main_quiz     올해 필기가 처음 올라온 강의에 Main-Quiz 요청을 자동으로 넣는가.
                       강의 자료가 외부 모델로 나가고 학생에게 공개되는 일이라 학번마다 그 운영자가 켠다."""

    __tablename__ = "cohort"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    label: Mapped[str] = mapped_column(Text, nullable=False, default="")
    runner_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    auto_main_quiz: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


event.listen(Cohort.__table__, "after_create",
             DDL("ALTER TABLE cohort ENABLE ROW LEVEL SECURITY").execute_if(dialect="postgresql"))


NAME_MAX = 40


class Profile(Base):
    """계정과 플랫폼 관리자 여부. 앱 사용 권한은 AppGrant가 관리한다.

    is_approved는 권한 이관 전의 보존 칼럼이며 현재 접근 판정에 쓰지 않는다."""

    __tablename__ = "profile"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # Supabase auth.users.id
    email: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # 이 사람의 학번. NULL은 「아직 안 골랐다」이고 어느 학번의 것도 안 보인다 — 「전부 보인다」가 아니다.
    cohort: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 본인이 적은 이름(2026-12-17-signup-name). 가입 승인 때 운영자가 「누구인가」를 알아보는 데만 쓴다.
    # **관리 화면의 계정 목록과 본인에게만 나간다** — 다른 학생에게 보이는 응답에 싣지 않는다.
    # 비어 있으면 「아직 안 적었다」다. 학번 전에 가입한 사람은 비어 있고, 비어 있어도 아무것도 막지 않는다.
    name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False, default="", server_default="")
    # 예습을 시작할 때 AI에 보내는 프롬프트. 사람마다 예습하는 방식이 달라서
    # 각자 고쳐 쓴다. **비어 있으면 화면의 기본값을 쓴다** — 여기에 기본 문구를
    # 복사해 두면 기본이 바뀌어도 옛 문구를 든 사람만 남는다.
    preview_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    review_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")


# ─────────────────────────────────────────────────────────────────────
# 형제 앱들. 계정은 하나, 문은 앱마다.
# ─────────────────────────────────────────────────────────────────────

APP_STUDYEZ = "studyez"
APP_SPOTTER = "spotter"

# 누가 들어오나. **앱을 더할 때 정하는 것은 이 값 하나다.**
#
#   auto    로그인하면 열린다. 우리가 만든 것을 우리 학년에 여는 앱.
#   manual  사람이 승인해야 열린다. 남이 만든 자료를 내보내는 앱.
#
# 전에는 이 갈림이 `profile.is_approved` 불리언 하나였고, 그 불리언은 이름이
# 전역인데 뜻은 Study_EZ 전용이었다. 앱이 셋이 되면 `is_approved_xxx`가 줄줄이
# 늘어난다 — 그래서 표로 옮겼다.
POLICY_AUTO = "auto"
POLICY_MANUAL = "manual"
APP_POLICY = {APP_STUDYEZ: POLICY_MANUAL, APP_SPOTTER: POLICY_AUTO}
ROLE_MEMBER = "member"
ROLE_ADMIN = "admin"


class AppGrant(Base):
    """사용자별 앱 접근 권한. 플랫폼 관리자를 정하는 profile.is_admin과 별개다."""

    __tablename__ = "app_grant"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    app: Mapped[str] = mapped_column(String(32), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default=ROLE_MEMBER)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # admin 역할이 미치는 학번(운영자). 계정의 학번이 이것과 같을 때만 운영자다 —
    # 학번은 본인이 바꿀 수 있어서, 역할에 학번을 박아 두지 않으면 옮겨 간 학번의 운영자가 된다.
    cohort: Mapped[str | None] = mapped_column(String(16), nullable=True)

    __table_args__ = (Index("ix_app_grant_app", "app", "role"),)


class UserShortcuts(Base):
    """풀이 화면 단축키(2026-12-03, docs/changes/2026-12-03-custom-shortcuts). 계정마다 한 줄.

    bindings는 기본값에서 바꾼 행동만 담는다: {행동 ID: [키, …]}. 빈 목록은 「키 없음」이다.
    **기본값을 여기에 복사해 두지 않는다** — 안 바꾼 행동은 화면의 기본값을 따라가야 한다.
    행동 목록과 「같은 Phase에서 같은 키 금지」 판정은 화면(web/src/shortcuts)의 책임이고 서버는 모양만 본다."""

    __tablename__ = "user_shortcuts"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bindings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


# Supabase 공개 API에서는 못 읽는다. 서버 DB 역할은 RLS를 우회하고 HTTP 경로가 소유자를 확인한다.
event.listen(UserShortcuts.__table__, "after_create",
             DDL("ALTER TABLE user_shortcuts ENABLE ROW LEVEL SECURITY").execute_if(dialect="postgresql"))


class UserPreferences(Base):
    """화면 스위치·보기 선택(2026-12-08, docs/changes/2026-12-08-account-switches). 계정마다 한 줄.

    prefs는 한 번이라도 누른 것만 담는다: {키: 값}. 켜짐/꺼짐은 "1"/"0", 그 밖은 화면이 정한 짧은 글자다.
    **기본값을 여기에 복사해 두지 않는다** — 안 누른 스위치는 화면의 기본값을 따라가야 한다.
    키 목록과 허용값은 화면(web/src/preferences.ts를 쓰는 곳)의 책임이고 서버는 모양만 본다."""

    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    prefs: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


event.listen(UserPreferences.__table__, "after_create",
             DDL("ALTER TABLE user_preferences ENABLE ROW LEVEL SECURITY").execute_if(dialect="postgresql"))


class Notice(Base):
    """관리자가 쓰는 공지사항. pinned는 목록 순서이며 읽음 표시는 브라우저가 관리한다.

    cohort가 NULL이면 전체 공지, 아니면 그 학번에만 보인다."""

    __tablename__ = "notice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    cohort: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
