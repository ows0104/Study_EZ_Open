"""회원 탈퇴(app/withdrawal.py): 기록은 익명 ID로 남고, 설정·StudyEZ 권한은 지워지고, 땡시와 로그인 계정은 그대로,
공용 글은 작성자만 「탈퇴한 사용자」로. 다른 사람 것은 건드리지 않는다. 사용자를 가리키는 새 칸이 생기면 분류를 요구한다."""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="studyez-withdrawal-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(_TMP / 'withdrawal.db').as_posix()}")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.bank_retention import archive_state  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    AppGrant, BankStateArchive, Notice, Profile, RootControl, RootEvent, SiteFeedback, SpotterRecord,
    StudyHiddenLecture, UserNote, UserPreferences, UserShortcuts,
)
from app.models.accounts import APP_SPOTTER  # noqa: E402
from app.study_retention import digest  # noqa: E402
from app.withdrawal import ANON_PREFIX, AUTHOR_COLUMNS, DELETED, KEPT, SPECIAL, WITHDRAWN, anonymized_tables, user_tables  # noqa: E402

PATH = "/api/me/withdraw"


def member(name: str) -> CurrentUser:
    return CurrentUser(id=name, email=f"{name}@example.com", is_admin=False, apps={APP_STUDYEZ: ROLE_MEMBER})


def seed(db, name: str) -> None:
    email = f"{name}@example.com"
    db.add(Profile(id=name, email=email, name="홍길동", preview_prompt="내 예습 프롬프트", review_prompt="내 복습 프롬프트"))
    db.add_all([AppGrant(user_id=name, app=APP_STUDYEZ), AppGrant(user_id=name, app=APP_SPOTTER)])
    db.add(UserShortcuts(user_id=name, bindings={"reveal": ["Space"]}))
    db.add(UserPreferences(user_id=name, prefs={"studyez:quiz-timer": "off"}))
    db.add(UserNote(id=f"note-{name}", user_id=name, title="노트"))
    db.add(StudyHiddenLecture(user_id=name, lecture_key="과목/run"))
    db.add(RootEvent(user_id=name, request_id="r1", session_id=f"s-{name}", subject="과목", run_id="run", revision="v1", kind="answer", payload={}, result={}))
    db.add(SpotterRecord(user_id=name, score=3, total=5))
    db.add(SiteFeedback(user_id=name, email=email, message="버튼이 안 눌려요"))
    db.add(Notice(title=f"{name} 공지", body="본문", created_by=email))
    db.flush()
    archive_state(db, name, "과목", "run", "b1", {"cards": 1})


def schema_guard() -> None:
    # user_id를 가진 표는 모두 분류된다(익명화가 기본). 분류 목록에 없는 이름은 오타다.
    tables = set(user_tables())
    assert (DELETED | SPECIAL) <= tables, (DELETED | SPECIAL) - tables
    assert set(anonymized_tables()) == tables - DELETED - KEPT - SPECIAL
    # user_id가 아닌 이름으로 사람을 적는 칸은 AUTHOR_COLUMNS에 넣거나 여기에 사람이 아니라고 적는다.
    not_people = {("lecture", "author"), ("profile", "email")}  # 필기자 이름(관리자가 적는 글자) / 로그인 계정 자체(남긴다)
    found = {(t.name, c.name) for t in Base.metadata.tables.values() for c in t.columns
             if c.name != "user_id" and re.search(r"user|email|_by$|author|owner|actor|writer|reporter", c.name)}
    known = set(AUTHOR_COLUMNS) | not_people | {("root_control", "allowed_users")}
    assert found <= known, found - known


def main() -> None:
    schema_guard()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db, "student-a")
        seed(db, "student-b")
        db.add(RootControl(subject="과목", run_id="run", enabled=True, allowed_users=["student-a", "student-b"]))
        db.add(Profile(id="boss", email="boss@example.com", is_admin=True))
        db.commit()
    old_archive = digest(["student-a", "과목", "run", "b1", {"cards": 1}])

    client = TestClient(app)
    user = member("student-a")
    app.dependency_overrides[get_current_user] = lambda: user

    # 확인 이메일이 다르면 아무것도 바꾸지 않는다.
    assert client.post(PATH, json={"email": "student-b@example.com"}).status_code == 422
    assert client.post(PATH, json={}).status_code == 422
    with SessionLocal() as db:
        assert db.get(UserShortcuts, "student-a") is not None

    assert client.post(PATH, json={"email": "Student-A@example.com "}).json() == {"ok": True}
    with SessionLocal() as db:
        # 설정은 지워지고 StudyEZ 권한만 빠진다. 땡시 권한·로그인 계정은 남는다.
        assert db.get(UserShortcuts, "student-a") is None
        assert db.get(UserPreferences, "student-a") is None
        assert set(db.scalars(select(AppGrant.app).where(AppGrant.user_id == "student-a"))) == {APP_SPOTTER}
        profile = db.get(Profile, "student-a")
        assert profile.email == "student-a@example.com" and profile.preview_prompt == "" and profile.review_prompt == ""
        assert profile.name == ""  # 이름도 지운다(2026-12-17-signup-name)
        # 기록은 하나의 익명 ID로 남는다 — 원래 ID로는 하나도 안 잡힌다.
        note = db.get(UserNote, "note-student-a")
        anon = note.user_id
        assert anon.startswith(ANON_PREFIX) and anon != "student-a"
        assert db.scalars(select(StudyHiddenLecture.user_id).where(StudyHiddenLecture.lecture_key == "과목/run")).all().count(anon) == 1
        assert db.get(RootEvent, (anon, "r1")) is not None and db.get(RootEvent, ("student-a", "r1")) is None
        feedback = db.scalars(select(SiteFeedback).where(SiteFeedback.message == "버튼이 안 눌려요")).all()
        assert sorted((f.user_id == anon, f.email) for f in feedback) == [(False, "student-b@example.com"), (True, WITHDRAWN)]
        # 보관본 id는 원래 ID로 다시 계산해도 안 맞는다.
        assert db.get(BankStateArchive, old_archive) is None
        assert db.get(BankStateArchive, digest([anon, "과목", "run", "b1", {"cards": 1}])).user_id == anon
        # 땡시 기록은 그대로다.
        assert db.scalars(select(SpotterRecord.user_id)).all().count("student-a") == 1
        # 공지는 남고 작성자만 바뀐다. 문항 열람 허용 목록에서 빠진다.
        assert db.scalars(select(Notice.created_by).where(Notice.title == "student-a 공지")).one() == WITHDRAWN
        assert db.get(RootControl, ("과목", "run")).allowed_users == ["student-b"]
        # 원래 ID로 남은 줄이 어느 표에도 없다(땡시 표 제외).
        for name in user_tables():
            if name in KEPT or name == "app_grant":
                continue
            table = Base.metadata.tables[name]
            assert db.execute(select(table).where(table.c.user_id == "student-a")).first() is None, name
        # 다른 사람 것은 그대로다.
        assert db.get(UserShortcuts, "student-b") is not None
        assert db.get(UserNote, "note-student-b").user_id == "student-b"
        assert db.scalars(select(Notice.created_by).where(Notice.title == "student-b 공지")).one() == "student-b@example.com"
        assert len(db.scalars(select(AppGrant).where(AppGrant.user_id == "student-b")).all()) == 2

    # 탈퇴하면 StudyEZ 권한이 없다 — 다시 부르면 막힌다.
    user = CurrentUser(id="student-a", email="student-a@example.com", is_admin=False, apps={APP_SPOTTER: ROLE_MEMBER})
    assert client.post(PATH, json={"email": "student-a@example.com"}).status_code == 403

    # 플랫폼 관리자는 탈퇴하지 못한다.
    user = CurrentUser(id="boss", email="boss@example.com", is_admin=True, apps={APP_STUDYEZ: ROLE_MEMBER})
    assert client.post(PATH, json={"email": "boss@example.com"}).status_code == 409

    app.dependency_overrides.clear()
    assert client.post(PATH, json={"email": "x@example.com"}).status_code == 401
    print("withdrawal ok")


if __name__ == "__main__":
    main()
