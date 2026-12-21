"""StudyEZ 회원 탈퇴(2026-12-08, docs/changes/2026-12-08-settings-layout-fold).

사용자 2026-12-08 결정:
- 로그인 계정은 남긴다. 땡시(Spotter)가 같은 계정을 쓰고, 땡시는 그대로 쓸 수 있어야 한다 — spotter_* 표와
  profile(로그인 계정 자체)은 건드리지 않는다. StudyEZ 이용 권한(app_grant의 studyez 줄)만 지운다.
- StudyEZ 기록은 익명화해서 남긴다. 기록의 user_id를 이 탈퇴에만 쓰는 새 익명 ID로 바꾼다 — 기록끼리의 묶음은
  남고, 계정으로 되짚어 갈 길은 없다. 익명 ID와 원래 ID의 대응은 어디에도 적지 않는다.
- 여러 사람이 보는 글(공지·문항 피드백·사이트 피드백)은 남기고 작성자 표시만 「탈퇴한 사용자」로 바꾼다.
- 계정 설정(단축키·화면 스위치·예습/복습 프롬프트)은 기록이 아니라 지운다.

다시 로그인하면 새 사람처럼 승인 대기부터 시작한다. 플랫폼 관리자는 탈퇴하지 못한다(관리 주체가 사라지지 않게).

새 표에 user_id를 두면 아래 셋 중 어디에 넣을지 정해야 한다 — tests/test_withdrawal.py가 빠진 표를 잡는다.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.database import Base
from app.models import AppGrant, BankStateArchive, Profile, RootControl
from app.models.accounts import APP_STUDYEZ
from app.study_retention import digest

WITHDRAWN = "탈퇴한 사용자"
ANON_PREFIX = "withdrawn-"

# 계정 설정. 기록이 아니므로 지운다.
DELETED = frozenset({"user_shortcuts", "user_preferences"})
# 땡시와 로그인 계정. 땡시는 계속 쓴다.
KEPT = frozenset({"spotter_record", "spotter_wrong", "spotter_report", "spotter_thread", "spotter_comment"})
# app_grant는 studyez 줄만 지운다(땡시 줄은 남는다). bank_state_archive는 id가 user_id를 품은 digest라 따로 다시 단다.
SPECIAL = frozenset({"app_grant", "bank_state_archive"})
# 작성자를 글자로 적는 칸(이메일 또는 ID, 앞에 「manual:」이 붙기도 한다). 같은 사람이면 「탈퇴한 사용자」로.
AUTHOR_COLUMNS = (
    ("notice", "created_by"),
    ("site_feedback", "email"),
    ("quiz_bank", "responded_by"),
    ("card_edit", "edited_by"),
    ("prequiz_job", "requested_by"),
    ("quiz_bank_archive", "deleted_by"),
)


def user_tables() -> list[str]:
    """user_id 칸을 가진 표 전부."""
    return sorted(t.name for t in Base.metadata.tables.values() if "user_id" in t.columns)


def anonymized_tables() -> list[str]:
    """기록을 남기고 user_id만 익명 ID로 바꾸는 표."""
    return [name for name in user_tables() if name not in DELETED | KEPT | SPECIAL]


class WithdrawalBlocked(Exception):
    pass


def withdraw(db: Session, user_id: str, email: str) -> str:
    """탈퇴 처리. 한 트랜잭션 안에서 하고, 커밋은 부르는 쪽이 한다. 새 익명 ID를 돌려준다(검사용 — 화면에 내지 않는다)."""
    profile = db.get(Profile, user_id)
    if profile is not None and profile.is_admin:
        raise WithdrawalBlocked("플랫폼 관리자는 탈퇴할 수 없습니다.")
    anon = f"{ANON_PREFIX}{uuid.uuid4().hex}"
    tables = Base.metadata.tables

    for name in anonymized_tables():
        table = tables[name]
        db.execute(update(table).where(table.c.user_id == user_id).values(user_id=anon))

    for row in db.scalars(select(BankStateArchive).where(BankStateArchive.user_id == user_id)).all():
        new_id = digest([anon, row.subject, row.run_id, row.build_id, row.state])
        db.execute(update(BankStateArchive).where(BankStateArchive.id == row.id).values(id=new_id, user_id=anon))

    for name in DELETED:
        table = tables[name]
        db.execute(delete(table).where(table.c.user_id == user_id))
    db.execute(delete(AppGrant).where(AppGrant.user_id == user_id, AppGrant.app == APP_STUDYEZ))

    for control in db.scalars(select(RootControl)).all():
        if user_id in (control.allowed_users or []):
            control.allowed_users = [u for u in control.allowed_users if u != user_id]

    marks = {v for v in (user_id, email) if v}
    for name, column in AUTHOR_COLUMNS:
        table = tables[name]
        col = table.c[column]
        if marks:
            db.execute(update(table).where(col.in_(marks)).values({column: WITHDRAWN}))
            db.execute(update(table).where(or_(*(col == f"manual:{m}" for m in marks))).values({column: f"manual:{WITHDRAWN}"}))

    if profile is not None:
        profile.preview_prompt = ""
        profile.review_prompt = ""
        profile.name = ""
    db.flush()
    return anon
