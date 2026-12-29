"""학번의 사람들: 본인 학번 변경, 운영자, 학번 관리(docs/changes/2026-12-07-cohort-spaces, PR 3).

진짜 로그인 경로(`get_current_user`)를 지난다 — 계정 줄을 읽고 권한 줄에서 운영자를 계산하는 자리가 거기다.
토큰 검증만 갈아 끼운다(토큰 글자가 곧 계정 id).

지키는 것:
- 학번은 본인이 바꾼다. 승인은 따라가고(2026-12-07 결정), 보이는 것은 옮겨 간 학번의 것으로 바뀐다.
- 운영자는 자기 학번의 사람·강의·공지만 다룬다. 운영자 역할은 그 역할에 적힌 학번에서만 선다.
- 학번을 가로지르는 일(학번 등록·러너 토큰·운영자 지정·전체 공지·전체 설정·사이트 피드백·Spotter)은 플랫폼 관리자만 한다.
"""

from __future__ import annotations

import os
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-cohort-people-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"),
                  STUDYEZ_ADMIN_EMAILS="boss@example.com")

from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    APP_STUDYEZ,
    FIRST_COHORT,
    ROLE_ADMIN,
    ROLE_MEMBER,
    AppGrant,
    Cohort,
    Lecture,
    Notice,
    Profile,
    TimetableEvent,
)

SECOND = "b2"
FIRST_MARK, SECOND_MARK = "ZZFIRST", "ZZSECOND"
TODAY = date(2026, 1, 1)


class RealLogin:
    """로컬 시험 모드의 고정 계정 대신 진짜 로그인 경로를 타게 한다. 나머지 설정은 그대로 넘긴다."""

    local_test_mode = False

    def __init__(self, settings) -> None:
        self._settings = settings

    def __getattr__(self, name: str):
        return getattr(self._settings, name)


_settings = RealLogin(auth.get_settings())
auth.get_settings = lambda: _settings
PEOPLE = {"boss", "newbie", "m1", "op", "p2", "nocohort", "old", "form", "badform"}
# 가입 폼에서 적은 값. Supabase가 토큰의 user_metadata로 싣는다(2026-12-29-signup-form).
FORM = {"form": {"name": "  김  가입 ", "cohort": "b2"},
        "badform": {"name": "홍\n길동", "cohort": "nope", "is_admin": True}}


def _decode(token: str) -> dict:
    if token not in PEOPLE:
        raise ValueError("모르는 토큰")  # 진짜 검증이 서명 틀린 토큰에 하는 일
    return {"sub": token, "email": f"{token}@example.com",
            **({"user_metadata": FORM[token]} if token in FORM else {})}


auth._decode = _decode


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add_all([
            Cohort(id=FIRST_COHORT, label="첫 학번", auto_main_quiz=True),
            Cohort(id=SECOND, label="둘째 학번"),
            # 첫 학번의 회원, 둘째 학번의 회원(운영자가 될 사람)·대기자, 학번을 안 고른 사람.
            Profile(id="m1", email="m1@example.com", cohort=FIRST_COHORT, name="m1 이름"),
            Profile(id="op", email="op@example.com", cohort=SECOND, name="op 이름"),
            Profile(id="p2", email="p2@example.com", cohort=SECOND, name="p2 이름"),
            Profile(id="nocohort", email="nocohort@example.com"),
            # 학번이 안 적힌 admin 역할(옛 줄). 이것만으로는 운영자가 아니다. 이름 칸이 생기기 전에 가입해 이름도 없다.
            Profile(id="old", email="old@example.com", cohort=FIRST_COHORT),
            AppGrant(user_id="m1", app=APP_STUDYEZ, role=ROLE_MEMBER),
            AppGrant(user_id="op", app=APP_STUDYEZ, role=ROLE_MEMBER),
            AppGrant(user_id="old", app=APP_STUDYEZ, role=ROLE_ADMIN),
            TimetableEvent(id="e-first", cohort=FIRST_COHORT, date=TODAY, start_time="09:00", end_time="09:50",
                           title=f"{FIRST_MARK}칸", category="lecture", course="가", course_key="가", slot=1),
            TimetableEvent(id="e-second", cohort=SECOND, date=TODAY, start_time="09:00", end_time="09:50",
                           title=f"{SECOND_MARK}칸", category="lecture", course="나", course_key="나", slot=1),
            Lecture(subject="가", run_id="260101_01", cohort=FIRST_COHORT, uid="u1", date=TODAY, slot=1, slot_end=1,
                    start_time="09:00", title=f"{FIRST_MARK}강의", professors=[], timetable_event_id="e-first"),
            Lecture(subject="나", run_id="260101_02", cohort=SECOND, uid="u2", date=TODAY, slot=1, slot_end=1,
                    start_time="09:00", title=f"{SECOND_MARK}강의", professors=[], timetable_event_id="e-second"),
            Notice(title="전체공지", body="모두"),
        ])
        db.commit()


def bearer(user: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {user}"}


class Site:
    def __init__(self) -> None:
        self.client = TestClient(app, raise_server_exceptions=False)

    def call(self, method: str, user: str, path: str, expect: int = 200, **body):
        response = self.client.request(method, path, headers=bearer(user), **({"json": body} if body else {}))
        assert response.status_code == expect, f"{method} {path} [{user}] → {response.status_code} {response.text[:300]}"
        return response.json() if response.content and expect != 204 else None

    def get(self, user, path, expect=200):
        return self.call("GET", user, path, expect)

    def put(self, user, path, expect=200, **body):
        return self.call("PUT", user, path, expect, **body)

    def post(self, user, path, expect=200, **body):
        return self.call("POST", user, path, expect, **body)

    def text(self, user: str, path: str) -> str:
        response = self.client.get(path, headers=bearer(user))
        assert response.status_code == 200, f"GET {path} [{user}] → {response.status_code} {response.text[:300]}"
        return response.text

    def move(self, user: str, cohort: str) -> None:
        self.put(user, "/api/me/cohort", cohort=cohort)

    def emails(self, user: str) -> set[str]:
        return {row["email"] for row in self.get(user, "/api/admin/users")}


def choosing(site: Site) -> None:
    """가입한 사람이 학번을 고른다. 승인 전에도 고를 수 있다."""
    me = site.get("newbie", "/api/me")
    assert me["cohort"] is None and not me["isApproved"] and not me["isAdmin"] and not me["canManage"], me
    assert site.get("newbie", "/api/cohorts") == [
        {"id": FIRST_COHORT, "label": "첫 학번"}, {"id": SECOND, "label": "둘째 학번"}]
    site.put("newbie", "/api/me/cohort", expect=404, cohort="nope")
    assert site.put("newbie", "/api/me/cohort", cohort=SECOND) == {"cohort": {"id": SECOND, "label": "둘째 학번"}}
    me = site.get("newbie", "/api/me")
    assert me["cohort"] == {"id": SECOND, "label": "둘째 학번"} and not me["isApproved"], me
    # 고른 것만으로 자료가 열리지는 않는다.
    site.get("newbie", "/api/timetable", expect=403)
    print("PASS: 가입한 사람이 승인 전에 학번을 고르고, 고른 것만으로는 아무것도 안 열린다")


def platform_admin(site: Site) -> None:
    """플랫폼 관리자도 자기 학번의 사람만 본다. 다른 학번은 자기 학번을 바꿔서 본다."""
    me = site.get("boss", "/api/me")  # 첫 로그인: 환경 변수의 관리자 메일
    assert me["isAdmin"] and me["canManage"] and me["cohort"]["id"] == FIRST_COHORT, me
    assert me["multiCohort"] is True
    seen = site.emails("boss")
    assert {"m1@example.com", "old@example.com", "boss@example.com", "nocohort@example.com"} <= seen, seen
    assert not seen & {"op@example.com", "p2@example.com", "newbie@example.com"}, seen
    site.put("boss", "/api/admin/users/newbie/approval", expect=404, isApproved=True)
    site.put("boss", "/api/admin/users/op/operator", expect=404, isOperator=True)

    site.move("boss", SECOND)
    seen = site.emails("boss")
    assert {"op@example.com", "p2@example.com", "newbie@example.com", "nocohort@example.com"} <= seen, seen
    assert "m1@example.com" not in seen, seen
    site.put("boss", "/api/admin/users/p2/operator", expect=400, isOperator=True)  # 승인 안 된 사람
    assert site.put("boss", "/api/admin/users/op/operator", isOperator=True) == {
        "id": "op", "isOperator": True, "cohort": SECOND}
    rows = {row["id"]: row for row in site.get("boss", "/api/admin/users")}
    assert rows["op"]["isOperator"] and rows["op"]["cohort"] == SECOND and not rows["p2"]["isOperator"], rows
    assert rows["nocohort"]["cohort"] is None
    site.put("boss", "/api/admin/users/nocohort/operator", expect=400, isOperator=True)  # 학번을 안 고른 사람
    site.move("boss", FIRST_COHORT)
    print("PASS: 플랫폼 관리자는 자기 학번 사람과 학번 안 고른 사람만 보고, 학번을 옮겨 가서 운영자를 세운다")


def operator(site: Site) -> None:
    me = site.get("op", "/api/me")
    assert me["canManage"] and not me["isAdmin"] and me["isApproved"], me

    # 사람: 자기 학번만. 학번을 안 고른 사람도 안 보인다.
    assert site.emails("op") == {"op@example.com", "p2@example.com", "newbie@example.com"}
    assert site.put("op", "/api/admin/users/p2/approval", isApproved=True)["isApproved"] is True
    site.get("p2", "/api/timetable")
    for other in ("m1", "boss", "nocohort"):
        site.put("op", f"/api/admin/users/{other}/approval", expect=404, isApproved=False)
    site.put("op", "/api/admin/users/p2/approval", expect=403, isApproved=True, app="spotter")
    site.put("op", "/api/admin/users/p2/operator", expect=403, isOperator=True)

    # 강의·사용 현황: 자기 학번만.
    overview = site.text("op", "/api/admin/overview")
    assert SECOND_MARK in overview and FIRST_MARK not in overview, overview[:300]
    usage = {row["email"] for row in site.get("op", "/api/admin/usage")["users"]}
    assert usage == {"op@example.com", "p2@example.com", "newbie@example.com"}, usage
    site.get("op", "/api/admin/usage/m1", expect=404)
    site.get("op", "/api/admin/usage/m1/timeline", expect=404)
    site.get("op", "/api/admin/usage/p2")

    # 학번: 자기 줄만 보고, 자동 Main-Quiz만 켠다.
    cohorts = site.get("op", "/api/admin/cohorts")
    assert [row["id"] for row in cohorts] == [SECOND] and cohorts[0]["operators"] == ["op@example.com"], cohorts
    assert cohorts[0]["autoMainQuiz"] is False and cohorts[0]["runnerToken"] == "none" and cohorts[0]["people"] == 3
    assert site.put("op", f"/api/admin/cohorts/{SECOND}/auto-main-quiz", on=True) == {"id": SECOND, "autoMainQuiz": True}
    site.put("op", f"/api/admin/cohorts/{FIRST_COHORT}/auto-main-quiz", expect=404, on=False)
    site.post("op", "/api/admin/cohorts", expect=403, id="c9", label="몰래")
    site.put("op", f"/api/admin/cohorts/{SECOND}", expect=403, label="바꿈")
    site.post("op", f"/api/admin/cohorts/{SECOND}/runner-token", expect=403)

    # 학번으로 안 갈리는 것은 닫혀 있다.
    site.get("op", "/api/admin/preview-prompt")  # 공통 대화를 만들 때 읽는다
    site.put("op", "/api/admin/preview-prompt", expect=403, prompt="운영자가 고침")
    site.get("op", "/api/admin/feedback", expect=403)
    site.get("op", "/api/spotter/admin/reports", expect=403)
    print("PASS: 운영자는 자기 학번의 사람·강의·사용 현황·자동 출제만 다루고, 학번을 가로지르는 일은 403이다")


def notices(site: Site) -> None:
    made = site.post("op", "/api/admin/notices", title="둘째 학번 공지", body="")
    assert made["everyCohort"] is False
    site.post("op", "/api/admin/notices", expect=403, title="전체로", body="", everyCohort=True)
    with SessionLocal() as db:
        everyone = db.query(Notice).filter(Notice.title == "전체공지").one().id
        assert db.get(Notice, made["id"]).cohort == SECOND
    site.put("op", f"/api/admin/notices/{everyone}", expect=403, title="운영자가 고침", body="")
    site.call("DELETE", "op", f"/api/admin/notices/{everyone}", expect=403)
    site.put("op", f"/api/admin/notices/{made['id']}", expect=403, title="전체로 넓힘", body="", everyCohort=True)
    assert site.put("op", f"/api/admin/notices/{made['id']}", title="둘째 학번 공지 2", body="")["everyCohort"] is False
    assert {row["title"] for row in site.get("p2", "/api/notices")} == {"둘째 학번 공지 2", "전체공지"}
    assert {row["title"] for row in site.get("m1", "/api/notices")} == {"전체공지"}

    # 플랫폼 관리자: 안 말하면 자기 학번에만, 말하면 전체. 고칠 때 안 말하면 범위는 그대로다.
    mine = site.post("boss", "/api/admin/notices", title="첫 학번 공지", body="")
    assert mine["everyCohort"] is False
    assert site.put("boss", f"/api/admin/notices/{everyone}", title="전체공지", body="고침")["everyCohort"] is True
    wide = site.put("boss", f"/api/admin/notices/{mine['id']}", title="첫 학번 공지", body="", everyCohort=True)
    assert wide["everyCohort"] is True
    assert "첫 학번 공지" in {row["title"] for row in site.get("p2", "/api/notices")}
    site.put("boss", f"/api/admin/notices/{mine['id']}", title="첫 학번 공지", body="", everyCohort=False)
    assert "첫 학번 공지" not in {row["title"] for row in site.get("p2", "/api/notices")}
    site.put("boss", f"/api/admin/notices/{made['id']}", expect=404, title="남의 학번 공지", body="")
    print("PASS: 운영자의 공지는 자기 학번에만 서고, 전체 공지는 플랫폼 관리자만 쓰고 고친다")


def moving(site: Site) -> None:
    """학번은 본인이 바꾼다. 승인은 따라가고, 운영자 역할은 안 따라간다."""
    assert FIRST_MARK in site.text("m1", "/api/timetable")
    site.move("m1", SECOND)
    me = site.get("m1", "/api/me")
    assert me["isApproved"] and me["cohort"]["id"] == SECOND and not me["canManage"], me
    moved = site.text("m1", "/api/timetable")
    assert SECOND_MARK in moved and FIRST_MARK not in moved
    assert "m1@example.com" in site.emails("op")  # 옮겨 온 사람은 그 학번 운영자에게 보인다
    site.move("m1", FIRST_COHORT)
    assert FIRST_MARK in site.text("m1", "/api/timetable")
    assert "m1@example.com" not in site.emails("op")

    site.move("op", FIRST_COHORT)
    me = site.get("op", "/api/me")
    assert me["isApproved"] and not me["canManage"] and not me["isAdmin"], me  # 옮겨 간 학번에서는 운영자가 아니다
    site.get("op", "/api/admin/users", expect=403)
    site.get("op", "/api/admin/overview", expect=403)
    assert FIRST_MARK in site.text("op", "/api/timetable")
    rows = {row["id"]: row for row in site.get("boss", "/api/admin/users")}
    assert rows["op"]["isOperator"] is False, rows["op"]  # 첫 학번의 목록에서도 운영자로 안 보인다
    site.move("op", SECOND)
    assert site.get("op", "/api/me")["canManage"] is True  # 돌아오면 다시 운영자다

    # 학번이 안 적힌 admin 역할은 운영자가 아니다.
    me = site.get("old", "/api/me")
    assert me["isApproved"] and not me["canManage"] and not me["isAdmin"], me
    site.get("old", "/api/admin/users", expect=403)
    print("PASS: 학번을 옮기면 승인은 따라가고 보이는 것은 바뀐다. 운영자 역할은 적힌 학번에서만 선다")


def cohort_management(site: Site) -> None:
    site.post("boss", "/api/admin/cohorts", expect=400, id="c-3", label="칸 id에 못 붙는 글자")
    assert site.post("boss", "/api/admin/cohorts", id="c3", label="셋째 학번") == {"id": "c3", "label": "셋째 학번"}
    site.post("boss", "/api/admin/cohorts", expect=400, id="c3", label="다시")
    assert site.put("boss", "/api/admin/cohorts/c3", label="셋째") == {"id": "c3", "label": "셋째"}
    site.put("boss", "/api/admin/cohorts/nope", expect=400, label="없는 학번")
    rows = {row["id"]: row for row in site.get("boss", "/api/admin/cohorts")}
    assert set(rows) == {FIRST_COHORT, SECOND, "c3"}, rows
    assert rows[FIRST_COHORT]["mine"] and rows[FIRST_COHORT]["runnerToken"] == "environment"
    assert rows[FIRST_COHORT]["autoMainQuiz"] is True and rows["c3"]["autoMainQuiz"] is False
    assert rows[SECOND]["autoMainQuiz"] is True  # 운영자가 켠 것

    site.post("boss", f"/api/admin/cohorts/{FIRST_COHORT}/runner-token", expect=400)
    issued = site.post("boss", "/api/admin/cohorts/c3/runner-token")
    assert issued["replaced"] is False and len(issued["token"]) >= 32
    with SessionLocal() as db:
        assert issued["token"] not in str(db.get(Cohort, "c3").runner_token_hash)  # 표에는 해시만
    claim = site.client.post("/api/admin/prequiz-jobs/claim", headers={"Authorization": f"Bearer {issued['token']}"})
    assert claim.status_code == 200, claim.text
    again = site.post("boss", "/api/admin/cohorts/c3/runner-token")
    assert again["replaced"] is True and again["token"] != issued["token"]
    dead = site.client.post("/api/admin/prequiz-jobs/claim", headers={"Authorization": f"Bearer {issued['token']}"})
    assert dead.status_code == 401, dead.text
    rows = {row["id"]: row for row in site.get("boss", "/api/admin/cohorts")}
    assert rows["c3"]["runnerToken"] == "issued" and rows["c3"]["runnerSeenAt"], rows["c3"]

    # 학번 러너는 그 학번 운영자만큼이다. 학번으로 안 갈리는 Spotter 올리기는 첫 학번 러너(환경 변수 토큰)만 한다.
    cohort_runner = {"Authorization": f"Bearer {again['token']}"}
    refused = site.client.get("/api/spotter/admin/subjects/x/manifest", headers=cohort_runner)
    assert refused.status_code == 403, refused.text
    first_runner = site.client.get("/api/spotter/admin/subjects/x/manifest", headers=bearer("runner-token"))
    assert first_runner.status_code != 403, first_runner.text

    # 운영자를 내리면 그 길로 관리 화면이 닫힌다.
    site.move("boss", SECOND)
    site.put("boss", "/api/admin/users/op/operator", isOperator=False)
    site.move("boss", FIRST_COHORT)
    me = site.get("op", "/api/me")
    assert me["isApproved"] and not me["canManage"] and not me["isAdmin"], me
    site.get("op", "/api/admin/users", expect=403)
    print("PASS: 학번 등록·이름·러너 토큰은 플랫폼 관리자가 하고, 학번 러너는 학번을 가로지르는 경로에 못 들어간다")


def naming(site: Site) -> None:
    """가입한 사람이 승인 전에 이름을 적는다. 이름은 본인과 관리 화면의 계정 목록에만 나간다(2026-12-17-signup-name)."""
    assert site.get("newbie", "/api/me")["name"] == ""
    # 비운 이름·너무 긴 이름·줄바꿈은 받지 않는다. 공백은 다듬는다.
    site.put("newbie", "/api/me/name", expect=422, name="   ")
    site.put("newbie", "/api/me/name", expect=422, name="가" * 41)
    site.put("newbie", "/api/me/name", expect=422, name="홍\n길동")
    assert site.put("newbie", "/api/me/name", name="  홍   길동 ") == {"name": "홍 길동"}
    me = site.get("newbie", "/api/me")
    assert me["name"] == "홍 길동" and not me["isApproved"], me
    # 이름을 적어도 승인은 따로다.
    site.get("newbie", "/api/timetable", expect=403)
    # 그 학번을 보는 관리자의 계정 목록에 이름이 같이 온다. 안 적은 사람은 빈 문자열이고 승인·이용에 지장이 없다.
    site.move("boss", SECOND)
    names = {row["email"]: row["name"] for row in site.get("boss", "/api/admin/users")}
    site.move("boss", FIRST_COHORT)
    assert names["newbie@example.com"] == "홍 길동" and names["nocohort@example.com"] == "", names
    # 이름·학번을 안 적은 계정은 승인하지 못한다(2026-12-30-require-name-cohort). 학번을 대신 정해 주지도 않는다.
    refused = site.put("boss", "/api/admin/users/nocohort/approval", expect=409, isApproved=True)
    assert "이름과 학번" in refused["detail"], refused
    with SessionLocal() as db:
        assert db.get(Profile, "nocohort").cohort is None and db.get(AppGrant, ("nocohort", APP_STUDYEZ)) is None
    # 이름 칸이 생기기 전에 승인된 사람도 이름을 적어야 쓴다. 자기 상태 읽기와 적는 길은 열려 있다.
    assert site.get("old", "/api/me")["name"] == "" and site.get("old", "/api/me")["isApproved"]
    blocked = site.get("old", "/api/timetable", expect=403)
    assert blocked["detail"]["code"] == "profile_incomplete", blocked
    assert site.put("old", "/api/me/name", name="옛 사람") == {"name": "옛 사람"}
    assert site.get("old", "/api/timetable") is not None
    # 승인된 사람도 나중에 고친다.
    assert site.put("m1", "/api/me/name", name="김하나") == {"name": "김하나"}
    assert site.put("m1", "/api/me/name", name="김둘") == {"name": "김둘"}
    # 일반 회원은 계정 목록을 못 읽는다 — 남의 이름이 나가는 곳은 관리 화면뿐이다.
    site.get("m1", "/api/admin/users", expect=403)
    print("PASS: 승인 전에 이름을 적고, 이름은 본인과 관리 화면에만 나가며, 이름·학번이 비면 승인도 이용도 막힌다")


def signup_form(site: Site) -> None:
    """가입 폼에서 적은 이름·학번이 첫 로그인 때 계정에 옮겨진다(2026-12-29-signup-form)."""
    # 가입 폼은 로그인 전이다. 학번 목록만 열려 있고 고르기는 닫혀 있다.
    listed = site.client.get("/api/cohorts")
    assert listed.status_code == 200 and listed.json()[1] == {"id": SECOND, "label": "둘째 학번"}, listed.text
    assert all(set(row) == {"id", "label"} for row in listed.json()), listed.text
    assert site.client.put("/api/me/cohort", json={"cohort": SECOND}).status_code == 401
    me = site.get("form", "/api/me")
    assert me["name"] == "김 가입" and me["cohort"]["id"] == SECOND and not me["isApproved"], me
    site.get("form", "/api/timetable", expect=403)
    # 나중에 고친 값은 토큰의 옛 값으로 되돌아가지 않는다.
    site.put("form", "/api/me/name", name="김고침")
    site.move("form", FIRST_COHORT)
    me = site.get("form", "/api/me")
    assert me["name"] == "김고침" and me["cohort"]["id"] == FIRST_COHORT, me
    # 못 쓰는 값은 비워 두고 로그인은 막지 않는다. 권한은 여기서 오지 않는다.
    me = site.get("badform", "/api/me")
    assert me["name"] == "" and me["cohort"] is None and not me["isAdmin"] and not me["isApproved"], me
    with SessionLocal() as db:  # 뒤 검사의 사람 수에 섞이지 않게
        for user in FORM:
            db.delete(db.get(Profile, user))
        db.commit()
    print("PASS: 가입 폼의 이름·학번이 첫 로그인 때 계정에 옮겨지고, 승인·권한은 그대로 따로다")


def main() -> None:
    seed()
    site = Site()
    signup_form(site)
    choosing(site)
    naming(site)
    platform_admin(site)
    operator(site)
    notices(site)
    moving(site)
    cohort_management(site)
    with SessionLocal() as db:
        assert db.get(Profile, "boss").cohort == FIRST_COHORT


if __name__ == "__main__":
    main()
