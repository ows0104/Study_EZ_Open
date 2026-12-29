"""학번 격리(docs/changes/2026-12-07-cohort-spaces). 다른 학번의 것은 없는 줄과 같아야 한다.

첫 학번에 표식(ZZCA)이 든 줄을 **강의 키·시간표 칸을 가진 표 전부**에 심고, 둘째 학번 계정으로
앱에 등록된 읽기 경로를 전부 돈다. 응답 어디에도 표식이 없어야 한다.

- 표와 경로는 손으로 적지 않고 모델·`app.routes`에서 뽑는다. 새 표·새 API가 생기면 저절로 검사에 든다.
- 경로 인자를 못 채운 경로는 실패다(「안 돌았다」를 통과로 읽지 않는다).
- 둘째 학번 사용자는 첫 학번 강의에 **자기 기록**을 갖고 있다. 학번을 옮긴 사람이 그렇다 —
  「내 기록」 조회가 옛 학번의 것을 끌고 오지 않는지가 여기서 걸린다.
- 줄의 내용은 엉터리다(모양을 안 맞춘 표식). 둘째 학번에게는 읽히지 않아야 하므로 5xx도 실패로 센다.
- 엉터리 줄로는 Main-Quiz 화면이 안 열린다. 그래서 첫 학번 강의 하나에는 진짜 Main-Quiz를 게시하고,
  둘째 학번 사람이 「옮기기 전에」 그 강의를 푼 회차까지 만든 뒤 같은 쓸기를 한 번 더 돈다.
- 두 학번은 거르는 조건이 다르다(`cohorts.inherits`). 그래서 반대 방향도 돈다: 둘째 학번 강의에 표식(ZZCB)을 심고
  첫 학번 계정으로 같은 경로를 돈다. 강의 줄이 없는 옛 줄은 첫 학번만 보는지도 표마다 센다.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-cohort-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"),
                  STUDYEZ_ROOT_LEARNING_ENABLED="true")

from tests import root_support  # noqa: E402 - 환경을 세운 뒤에 불러야 이 파일의 DB를 쓴다

os.environ["STUDYEZ_ROOT_POLICY"] = json.dumps(root_support.POLICY)

from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import (  # noqa: E402
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    Integer,
    func,
    insert,
    select,
)

from app import cohorts  # noqa: E402
from app.auth import (  # noqa: E402
    APP_STUDYEZ,
    ROLE_MEMBER,
    CurrentUser,
    get_current_user,
)
from app.cli import seed_timetable  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    FIRST_COHORT,
    AppGrant,
    Cohort,
    CourseAlias,
    JokboRun,
    Lecture,
    Notice,
    PrequizJob,
    Profile,
    StudyHiddenLecture,
    TimetableEvent,
)

MARK, OWN = "ZZCA", "ZZCB"  # 첫 학번의 표식, 둘째 학번의 표식
# 진짜 Main-Quiz 견본 문서(tests/contracts/root_fixture.py)에 든 글자. 문서를 고치면 지문이 달라져 그대로 쓴다.
REAL_MARKS = ("Synthetic root", "Synthetic question", "synthetic paragraph")
REAL_SUBJECT, REAL_RUN = "test", "demo"  # 견본 문서의 lecture_id가 이 강의다
SECOND = "b2"
SUBJECT_A, RUN_A, EVENT_A = f"{MARK}subject", "260101_01", f"{MARK}-event"
SUBJECT_B, RUN_B, EVENT_B = f"{OWN}subject", "260101_02", f"{OWN}-event"
USER_A, USER_B, ADMIN_B, PENDING = "user-a", "user-b", "admin-b", "user-pending"
NOW, TODAY = datetime.now(UTC), date(2026, 1, 1)
RUNNER = {"Authorization": "Bearer runner-token"}  # 환경 변수의 토큰 = 첫 학번 러너
RUNNER_B = {"Authorization": "Bearer second-runner-token"}  # 둘째 학번에 발급한 토큰(표에는 해시만)

JOKBO = {
    "schema": "jokbo-solve/1",
    "lecture": {"eventId": EVENT_A, "runId": RUN_A, "number": "1", "title": f"{MARK}족보",
                "currentProfessors": ["갑"], "professorSource": "notes"},
    "sections": [{"kind": "same", "professors": ["갑"], "years": ["2025"], "itemIds": ["a"]}],
    "items": [{"id": "a", "year": 2025, "number": 1, "stem": f"{MARK}발문", "choices": ["1", "2"], "answers": [1],
               "answerMode": "one_of", "answerStatus": "key", "verification": "pending", "explanation": None}],
}


def filler(column, row: int, user: str, mark: str, subject: str, run_id: str, event: str):
    """표식이 든 아무 값. 글자 칸은 전부 표식으로 시작한다."""
    name = column.name
    fixed = {"subject": subject, "run_id": run_id, "event_id": event, "timetable_event_id": event, "user_id": user}
    if name in fixed:
        return fixed[name]
    kind = column.type
    if isinstance(kind, JSON):
        return {"mark": MARK}
    if isinstance(kind, Boolean):
        return False
    if isinstance(kind, Integer):
        return row + 1  # 유일해야 하는 숫자 칸(일감 번호)이 있다
    if isinstance(kind, Float):
        return 1.0
    if isinstance(kind, DateTime):
        return NOW
    if isinstance(kind, Date):
        return TODAY
    text = f"{mark}{row}{name}"
    length = getattr(kind, "length", None)
    return text[:length] if length else text


def seed_keyed(mark: str = MARK, subject: str = SUBJECT_A, run_id: str = RUN_A, event: str = EVENT_A,
               first_row: int = 0) -> dict[str, dict]:
    """강의 키·시간표 칸을 가진 표 전부에 그 강의의 줄을 심는다. 사람 칸이 있으면 두 학번 사람 것을 하나씩.

    `first_row`는 유일해야 하는 칸(일감 번호, 글자 id)이 앞서 심은 줄과 안 겹치게 민다."""
    by_lecture, by_event = cohorts._keyed()
    seeded: dict[str, dict] = {}
    failed = []
    for model in by_lecture + by_event:
        table = model.__table__
        owners = [USER_A, USER_B] if "user_id" in table.c else [USER_A]
        for row, user in enumerate(owners, start=first_row):
            values = {
                column.name: filler(column, row, user, mark, subject, run_id, event) for column in table.columns
                if not (column.primary_key and isinstance(column.type, Integer) and len(table.primary_key.columns) == 1)
            }
            try:
                with engine.begin() as connection:
                    connection.execute(insert(table).values(**values))
                seeded[table.name] = values
            except Exception as cause:  # noqa: BLE001 - 어느 표가 왜 안 심겼는지 전부 모아 보인다
                failed.append(f"{table.name}[{user}]: {str(cause)[:160]}")
    assert not failed, "표식 줄을 못 심은 표:\n  " + "\n  ".join(failed)
    assert len(by_lecture) >= 30 and len(by_event) >= 3, (len(by_lecture), len(by_event))
    return seeded


def seed() -> dict[str, dict]:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add_all([
            Cohort(id=FIRST_COHORT, label="첫 학번", auto_main_quiz=True), Cohort(id=SECOND, label="둘째 학번", runner_token_hash=cohorts.token_hash("second-runner-token")),
            Profile(id=USER_A, email="a@example.com", cohort=FIRST_COHORT),
            Profile(id=USER_B, email="b@example.com", cohort=SECOND),
            Profile(id=ADMIN_B, email="admin-b@example.com", cohort=SECOND, is_admin=True),
            Profile(id=PENDING, email="p@example.com"),
            *(AppGrant(user_id=user, app=APP_STUDYEZ, role=ROLE_MEMBER) for user in (USER_A, USER_B, ADMIN_B)),
            TimetableEvent(id=EVENT_A, cohort=FIRST_COHORT, date=TODAY, start_time="09:00", end_time="09:50",
                           title=f"{MARK}칸 1", category="lecture", course=f"{MARK}과목", course_key=f"{MARK}과목", slot=1),
            TimetableEvent(id=EVENT_B, cohort=SECOND, date=TODAY, start_time="09:00", end_time="09:50",
                           title=f"{OWN}칸 1", category="lecture", course=f"{OWN}과목", course_key=f"{OWN}과목", slot=1),
            Lecture(subject=SUBJECT_A, run_id=RUN_A, cohort=FIRST_COHORT, uid=f"{MARK}uid", date=TODAY, slot=1, slot_end=1,
                    start_time="09:00", title=f"{MARK}강의", professors=[f"{MARK}교수"], timetable_event_id=EVENT_A),
            Lecture(subject=SUBJECT_B, run_id=RUN_B, cohort=SECOND, uid=f"{OWN}uid", date=TODAY, slot=1, slot_end=1,
                    start_time="09:00", title=f"{OWN}강의", professors=[f"{OWN}교수"], timetable_event_id=EVENT_B),
            CourseAlias(cohort=FIRST_COHORT, course_key=f"{MARK}과목", course=f"{MARK}과목", subject=SUBJECT_A),
            Notice(title=f"{MARK}공지", body="첫 학번만", cohort=FIRST_COHORT),
            Notice(title=f"{OWN}공지", body="둘째 학번만", cohort=SECOND),
            Notice(title="전체공지", body="모두"),
            # 학번을 옮긴 사람이 옛 학번에 남긴 것.
            JokboRun(user_id=USER_B, slot=f"event:{EVENT_A}", payload={"mark": MARK}),
            StudyHiddenLecture(user_id=USER_B, lecture_key=f"{SUBJECT_A}/{RUN_A}"),
        ])
        db.commit()
    return seed_keyed()


def login(user: str | None, *, cohort: str | None = SECOND, admin: bool = False) -> None:
    if user is None:
        app.dependency_overrides.pop(get_current_user, None)
        return
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user, email=f"{user}@example.com", is_admin=admin, apps={APP_STUDYEZ: ROLE_MEMBER}, cohort=cohort)


def leaked(response) -> bool:
    text = response.text + response.headers.get("location", "")
    return any(mark in text for mark in (MARK, *REAL_MARKS))


def routes() -> list[tuple[str, APIRoute]]:
    """Study_EZ의 경로. 땡시(/api/spotter)는 뺀다 — 강의 키를 안 쓰는 별도 앱이고 이번 범위 밖이다(intent.md)."""
    return [(method, route) for route in app.routes if isinstance(route, APIRoute)
            and not route.path.startswith("/api/spotter") for method in sorted(route.methods)]


def fill(route: APIRoute, params: dict[str, str]) -> tuple[str | None, list[str]]:
    missing: list[str] = []

    def one(match: re.Match) -> str:
        name = match.group(1)
        if name not in params:
            missing.append(name)
            return "x"
        return str(params[name])

    path = re.sub(r"\{(\w+)(?::\w+)?\}", one, route.path)
    query = {}
    for field in route.dependant.query_params:
        if field.required:
            if field.name not in params:
                missing.append(f"?{field.name}")
            else:
                query[field.name] = params[field.name]
    if query:
        path += "?" + "&".join(f"{key}={value}" for key, value in query.items())
    return (None if missing else path), missing


def publish_real(client: TestClient) -> dict[str, str]:
    """첫 학번 강의 하나에 진짜 Main-Quiz를 게시하고, 둘째 학번 사람이 옮기기 전에 푼 회차를 만든다."""
    from app.routes import root_learning

    root_learning.now = lambda: root_support.NOW
    with SessionLocal() as db:
        db.add(Lecture(subject=REAL_SUBJECT, run_id=REAL_RUN, cohort=FIRST_COHORT, uid="root-demo", date=TODAY, slot=2,
                       slot_end=2, start_time="10:00", title=f"{MARK}진짜강의", professors=[], author="", version=1))
        db.commit()
    document = root_support.document()
    base = f"/api/root-learning/lectures/{REAL_SUBJECT}/{REAL_RUN}"
    admin = f"/api/admin/root-learning/lectures/{REAL_SUBJECT}/{REAL_RUN}"
    login(USER_A, cohort=FIRST_COHORT, admin=True)
    assert client.post(admin, json=document).status_code == 200
    published = client.put(admin + "/publication", json={"revision": document["revision"], "reviewed": True, "enabled": True})
    assert published.status_code == 200, published.text
    login(USER_B, cohort=FIRST_COHORT)  # 아직 첫 학번이던 때
    started = client.post(base + "/sessions", json={"requestId": "before-move"})
    assert started.status_code == 200, started.text
    return {"subject": REAL_SUBJECT, "run_id": REAL_RUN, "session_id": started.json()["sessionId"],
            "revision": document["revision"], "question_id": document["tasks"][0]["question_id"]}


def sweep_reads(client: TestClient, params: dict[str, str]) -> None:
    """둘째 학번의 세 사람(회원·관리자·학번 없는 사람)으로 읽기 경로 전부."""
    unfilled, problems = [], []
    visitors = (("회원", USER_B, SECOND, False), ("관리자", ADMIN_B, SECOND, True), ("학번 없음", PENDING, None, False))
    reads = [route for method, route in routes() if method == "GET"]
    for route in reads:
        path, missing = fill(route, params)
        if path is None:
            unfilled.append(f"{route.path} ← {missing}")
            continue
        for label, user, cohort, admin in visitors:
            login(user, cohort=cohort, admin=admin)
            response = client.get(path, follow_redirects=False)
            if leaked(response):
                problems.append(f"샘 [{label}] {route.path} → {response.status_code} {response.text[:200]}")
            elif response.status_code >= 500 or response.status_code == 422:
                problems.append(f"{response.status_code} [{label}] {route.path} → {response.text[:200]}")
    assert not unfilled, "경로 인자를 못 채웠다(검사 안 된 경로):\n  " + "\n  ".join(unfilled)
    assert not problems, f"읽기 경로 {len(reads)}개 중 문제:\n  " + "\n  ".join(problems)
    print(f"PASS: 읽기 경로 {len(reads)}개 × 둘째 학번 세 사람 — 첫 학번 표식 없음")


def sweep_writes(client: TestClient, params: dict[str, str]) -> None:
    """강의·칸을 경로로 받는 쓰기 경로. 다른 학번의 것이면 본문을 보기도 전에 404다."""
    problems, count = [], 0
    for method, route in routes():
        if method == "GET" or not ({"subject", "run_id"} <= set(re.findall(r"\{(\w+)", route.path))
                                   or "{event_id}" in route.path):
            continue
        path, missing = fill(route, params)
        assert path is not None, (route.path, missing)
        count += 1
        if "require_runner" in _dependency_names(route):
            # 러너 경로. 러너 토큰은 첫 학번 것이라 둘째 학번 강의 경로에는 못 쓴다.
            # (이 문은 사람의 세션을 직접 읽어서 검사에서 사람을 갈아 끼울 수 없다. 사람 쪽은 같은 `_enter_cohort`를 지난다.)
            login(None)
            own, _ = fill(route, {**params, "subject": SUBJECT_B, "run_id": RUN_B, "event_id": EVENT_B})
            response = client.request(method, own, json={}, headers=RUNNER, follow_redirects=False)
            if response.status_code != 404:
                problems.append(f"{response.status_code} [첫 학번 러너] {method} {route.path} → {response.text[:160]}")
            continue
        for label, user, admin, allowed in (("회원", USER_B, False, {403, 404}), ("관리자", ADMIN_B, True, {404})):
            login(user, admin=admin)
            response = client.request(method, path, json={}, follow_redirects=False)
            if response.status_code not in allowed or leaked(response):
                problems.append(f"{response.status_code} [{label}] {method} {route.path} → {response.text[:160]}")
    assert count >= 60, count
    assert not problems, f"쓰기 경로 {count}개 중 문제:\n  " + "\n  ".join(problems)
    print(f"PASS: 강의·칸 경로를 받는 쓰기 {count}개 — 다른 학번이면 404")


def _dependency_names(route: APIRoute) -> str:
    names: list[str] = []

    def walk(dependant) -> None:
        for sub in dependant.dependencies:
            names.append(getattr(sub.call, "__qualname__", repr(sub.call)))
            walk(sub)

    walk(route.dependant)
    return " ".join(names)


def control(client: TestClient, params: dict[str, str], real: dict[str, str]) -> None:
    """표식이 실제로 닿는 줄인지. 첫 학번 사람에게는 보여야 한다 — 안 보이면 위의 통과가 빈 통과다."""
    shown: set[str] = set()
    for user, admin, each in ((USER_A, True, params), (USER_A, True, real), (USER_B, False, real)):
        login(user, cohort=FIRST_COHORT, admin=admin)  # USER_B는 옮기기 전의 자기 회차를 본다
        for method, route in routes():
            if method != "GET":
                continue
            path, _ = fill(route, each)
            if path and leaked(client.get(path, follow_redirects=False)):
                shown.add(route.path)
    families = ("/api/timetable", "/api/notices", "/api/lectures/{subject}/{run_id}", "/api/admin/overview",
                "/api/admin/prequiz-jobs", "/api/jokbo/events/{event_id}", "/api/root-learning",
                "/api/root-learning/lectures/{subject}/{run_id}", "/api/root-learning/sessions/{session_id}")
    missing = [path for path in families if path not in shown]
    assert not missing, f"첫 학번 사람에게도 표식이 안 보이는 화면(빈 통과): {missing}\n보이는 것: {sorted(shown)}"
    assert len(shown) >= 30, f"첫 학번 사람에게 표식이 보이는 경로가 {len(shown)}개뿐이다: {sorted(shown)}"
    print(f"PASS: 첫 학번 사람에게는 표식이 {len(shown)}개 경로에서 보인다(대조)")

    login(USER_B)
    timetable = client.get("/api/timetable").text
    assert OWN in timetable and MARK not in timetable
    notices = client.get("/api/notices").text
    assert OWN in notices and "전체공지" in notices and MARK not in notices
    me = client.get("/api/me").json()
    assert me["cohort"] == {"id": SECOND, "label": "둘째 학번"}, me
    login(PENDING, cohort=None)
    assert client.get("/api/timetable").json()["events"] == []
    assert client.get("/api/me").json()["cohort"] is None
    print("PASS: 둘째 학번은 자기 것과 전체 공지만, 학번 없는 사람은 아무 강의도 안 본다")


def sweep_back(client: TestClient, params: dict[str, str]) -> None:
    """반대 방향. 둘째 학번 강의의 표식이 첫 학번 사람에게 안 보이는가(첫 학번은 「다른 학번 것만 뺀다」로 거른다)."""
    reads = [route for method, route in routes() if method == "GET"]
    problems, shown = [], set()
    for route in reads:
        path, missing = fill(route, params)
        assert path is not None, (route.path, missing)
        for label, admin in (("회원", False), ("관리자", True)):
            login(USER_A, cohort=FIRST_COHORT, admin=admin)
            response = client.get(path, follow_redirects=False)
            if OWN in response.text + response.headers.get("location", ""):
                problems.append(f"샘 [첫 학번 {label}] {route.path} → {response.status_code} {response.text[:200]}")
        login(ADMIN_B, admin=True)
        if OWN in client.get(path, follow_redirects=False).text:
            shown.add(route.path)
    assert not problems, f"읽기 경로 {len(reads)}개 중 문제:\n  " + "\n  ".join(problems)
    for family in ("/api/timetable", "/api/lectures/{subject}/{run_id}", "/api/admin/prequiz-jobs", "/api/jokbo/events/{event_id}"):
        assert family in shown, f"둘째 학번 관리자에게도 자기 표식이 안 보인다(빈 통과): {family}\n보이는 것: {sorted(shown)}"
    assert len(shown) >= 15, f"둘째 학번에게 자기 표식이 보이는 경로가 {len(shown)}개뿐이다: {sorted(shown)}"
    print(f"PASS: 읽기 경로 {len(reads)}개 × 첫 학번 두 사람 — 둘째 학번 표식 없음(둘째 학번에게는 {len(shown)}개 경로에서 보인다)")


def unowned() -> None:
    """강의 줄이 없는 줄(외래키 없는 표의 옛 기록, 사라진 칸의 족보 기록)은 첫 학번이 물려받는다. 둘째 학번·학번 없는 사람은 못 본다.

    강의 키가 빈 줄은 계정의 것이라 어느 학번에서나 보인다(Optional 제외 설정이 거기 산다)."""
    orphan, blank = f"{MARK}orphan", ""
    seed_keyed(MARK, orphan, "x", f"{MARK}-gone", first_row=20)
    seed_keyed(MARK, blank, blank, f"{MARK}-gone2", first_row=30)
    by_lecture, by_event = cohorts._keyed()
    wrong = []
    for viewer, sees_orphan in ((FIRST_COHORT, True), (SECOND, False), (None, False)):
        with SessionLocal() as db:
            cohorts.enter(db, viewer)
            for model in by_lecture:
                for subject, expected in ((orphan, sees_orphan), (blank, True)):
                    seen = db.scalar(select(func.count()).select_from(model).where(model.subject == subject)) > 0
                    if seen != expected:
                        wrong.append(f"{model.__tablename__} subject={subject!r} 학번={viewer}: 보임={seen}")
            for model in by_event:
                seen = db.scalar(select(func.count()).select_from(model).where(model.event_id == f"{MARK}-gone")) > 0
                if seen != sees_orphan:
                    wrong.append(f"{model.__tablename__} 사라진 칸 학번={viewer}: 보임={seen}")
    assert not wrong, "주인 없는 줄의 판정이 다르다:\n  " + "\n  ".join(wrong)
    print(f"PASS: 강의 줄 없는 줄은 첫 학번만(표 {len(by_lecture) + len(by_event)}개), 강의 키가 빈 줄은 어느 학번에서나")


def account_settings(client: TestClient) -> None:
    """강의에 안 묶인 계정 설정은 학번과 무관하게 남는다."""
    login(USER_B)
    saved = client.put("/api/root-learning/optional", json={"requestId": "second-optional", "exclude": True})
    assert saved.status_code == 200 and saved.json() == {"exclude": True}, saved.text
    assert client.get("/api/root-learning/optional").json() == {"exclude": True}
    login(USER_A, cohort=FIRST_COHORT)
    assert client.get("/api/root-learning/optional").json() == {"exclude": False}
    print("PASS: Optional 제외 설정은 둘째 학번 사람에게도 저장되고 남의 것과 안 섞인다")


def unauthenticated() -> None:
    """로그인 없이 열리는 경로는 학번을 못 가린다. 늘어나면 여기서 멈춘다.

    `/api/cohorts`는 가입 폼이 읽는다(2026-12-29-signup-form). 학번 id와 이름뿐이고 학번 안의 것은 없다."""
    open_paths = sorted(route.path for _, route in routes() if not any(
        gate in _dependency_names(route) for gate in ("get_current_user", "require_runner", "require_admin", "require_app")))
    assert open_paths == ["/api/cohorts", "/api/health", "/api/local-storage/{object_key:path}", "/api/local-storage/{object_key:path}",
                          "/robots.txt"], open_paths
    spotter = [route.path for route in app.routes if isinstance(route, APIRoute) and route.path.startswith("/api/spotter")]
    assert all("run_id" not in path and "event_id" not in path for path in spotter), "땡시가 강의·칸 경로를 갖게 됐다"
    lone = sorted(table.name for table in Base.metadata.tables.values()
                  if "subject" in table.c and "run_id" not in table.c)
    assert lone == ["course_alias", "spotter_thread"], f"과목만 있고 강의 키가 없는 새 표: {lone} — 학번을 어떻게 가릴지 정한다"
    print("PASS: 로그인 없는 경로·강의 키 없는 과목 표가 늘지 않았다")


def writes_by_key(client: TestClient) -> None:
    """강의 키는 학번을 가리지 않고 하나다. 다른 학번이 쓰는 키로는 올리지 못한다."""
    row = {"subject": SUBJECT_A, "runId": RUN_A, "uid": "x", "date": "2026-01-01", "slot": 1, "startTime": "09:00",
           "title": "빼앗기", "professors": [], "author": ""}
    login(None)
    taken = client.post("/api/admin/lectures", json=[row], headers=RUNNER_B)
    assert taken.status_code == 409 and taken.json()["detail"]["code"] == "lecture_key_taken", taken.text
    fresh = client.post("/api/admin/lectures", json=[{**row, "subject": f"{OWN}새과목", "title": f"{OWN}새강의"}], headers=RUNNER_B)
    assert fresh.status_code == 200, fresh.text
    # 둘째 학번 러너는 첫 학번의 일감을 집지 못하고(줄에 없는 것과 같다), 첫 학번 강의에 올리지도 못한다.
    with SessionLocal() as db:
        db.add(PrequizJob(subject=REAL_SUBJECT, run_id=REAL_RUN, kind="pre", state="queued"))
        db.commit()
    assert client.post("/api/admin/prequiz-jobs/claim?worker=w1", headers=RUNNER_B).json() == {"job": None}
    assert client.put(f"/api/admin/lectures/{SUBJECT_A}/{RUN_A}/preview", json={}, headers=RUNNER_B).status_code == 404
    mine = client.post("/api/admin/prequiz-jobs/claim?worker=w1", headers=RUNNER).json()["job"]
    assert mine and mine["runId"] == REAL_RUN, mine  # 첫 학번 러너는 그 일감을 집는다
    login(ADMIN_B, admin=True)
    with SessionLocal() as db:
        assert db.get(Lecture, (SUBJECT_A, RUN_A)).title == f"{MARK}강의"
        assert db.get(Lecture, (f"{OWN}새과목", RUN_A)).cohort == SECOND
    # 과목 별칭: 같은 과목 이름을 학번마다 다른 폴더에 잇는다.
    saved = client.put("/api/admin/course-aliases", json=[{"courseKey": f"{MARK}과목", "course": "x", "subject": SUBJECT_B}])
    assert saved.status_code == 200, saved.text
    with SessionLocal() as db:
        assert db.get(CourseAlias, (FIRST_COHORT, f"{MARK}과목")).subject == SUBJECT_A
        assert db.get(CourseAlias, (SECOND, f"{MARK}과목")).subject == SUBJECT_B
    # 승인: 이름·학번을 안 적은 사람은 승인하지 못하고, 승인하는 사람의 학번으로 대신 들이지도 않는다(2026-12-30-require-name-cohort).
    # 다른 학번의 사람은 플랫폼 관리자에게도 없는 사람이다 — 그 학번으로 옮겨 가서 다룬다(tests/test_cohort_people.py).
    assert client.put(f"/api/admin/users/{PENDING}/approval", json={"isApproved": True}).status_code == 409
    assert client.put(f"/api/admin/users/{USER_A}/approval", json={"isApproved": True}).status_code == 404
    with SessionLocal() as db:
        assert db.get(Profile, PENDING).cohort is None and db.get(Profile, USER_A).cohort == FIRST_COHORT
    print("PASS: 겹치는 강의 키 409, 새 강의·별칭은 올린 쪽 학번, 승인은 승인자의 학번 안에서만")


def runners(client: TestClient) -> None:
    """러너는 학번마다 한 대다. 토큰이 학번을 정하고, 일감 줄·동시 실행 상한·박동·자동 출제가 학번마다 따로다."""
    from app.cli import cohort_auto, cohort_token
    from app.jobs.queue import MAX_RUNNING
    from app.models import RunnerBeat
    from app.routes import admin as admin_routes
    from app.routes.jokbo import _figure_key

    login(None)
    claim = "/api/admin/prequiz-jobs/claim?worker="
    assert client.post(claim + "w1", headers={"Authorization": "Bearer nobody-token"}).status_code == 401
    # 첫 학번이 상한까지 돌고 있어도 둘째 학번의 줄은 선다.
    own = (f"{OWN}새과목", RUN_A)
    with SessionLocal() as db:
        db.execute(PrequizJob.__table__.delete())
        for index in range(MAX_RUNNING):
            db.add(PrequizJob(subject=REAL_SUBJECT, run_id=REAL_RUN, kind="pre", state="running", worker=f"a{index}",
                              started_at=NOW))
        db.add(PrequizJob(subject=REAL_SUBJECT, run_id=REAL_RUN, kind="bank", state="queued"))
        db.add(PrequizJob(subject=own[0], run_id=own[1], kind="pre", state="queued"))
        db.commit()
    assert client.post(claim + "new", headers=RUNNER).json() == {"job": None}  # 첫 학번은 상한에 닿았다
    got = client.post(claim + "b1", headers=RUNNER_B).json()["job"]
    assert got and (got["subject"], got["runId"]) == own, got
    assert client.post(claim + "b2", headers=RUNNER_B).json() == {"job": None}  # 남은 것은 첫 학번의 줄뿐이다
    # 박동은 학번마다 한 줄. 첫 학번의 이름은 예전 그대로다.
    with SessionLocal() as db:
        beats = {beat.name: beat.note for beat in db.scalars(select(RunnerBeat))}
    assert set(beats) == {"local", f"local:{SECOND}"}, beats
    assert REAL_SUBJECT in beats["local"] and own[0] in beats[f"local:{SECOND}"], beats
    login(ADMIN_B, admin=True)
    board = client.get("/api/admin/prequiz-jobs").json()
    assert [job["runId"] for job in board["running"]] == [own[1]] and own[0] in board["runner"]["note"], board
    assert REAL_SUBJECT not in json.dumps(board, ensure_ascii=False)
    login(USER_A, cohort=FIRST_COHORT, admin=True)
    board = client.get("/api/admin/prequiz-jobs").json()
    assert len(board["running"]) == MAX_RUNNING and REAL_SUBJECT in board["runner"]["note"], board
    # 자동 Main-Quiz: 새 학번은 꺼진 채 시작하고 켜야 선다. 첫 학번은 켜져 있다.
    with SessionLocal() as db:
        assert cohorts.auto_main_quiz(db, FIRST_COHORT) and not cohorts.auto_main_quiz(db, SECOND)
        assert not cohorts.auto_main_quiz(db, None) and not cohorts.auto_main_quiz(db, "nope")
        cohorts.enter(db, SECOND)
        assert admin_routes._auto_main_job(db, db.get(Lecture, own), {"notes_current"}) is None
    cohort_auto(SECOND, True)
    with SessionLocal() as db:
        assert cohorts.auto_main_quiz(db, SECOND)
    cohort_auto(SECOND, False)
    # 토큰을 다시 내면 앞의 토큰은 죽는다.
    login(None)
    cohort_token(SECOND)
    assert client.post(claim + "b1", headers=RUNNER_B).status_code == 401
    with SessionLocal() as db:
        db.get(Cohort, SECOND).runner_token_hash = cohorts.token_hash("second-runner-token")
        db.commit()
    assert client.post(claim + "b1", headers=RUNNER_B).status_code == 200
    # 족보 그림: 새 학번은 자기 자리에 둔다. 첫 학번의 키는 그대로다.
    assert _figure_key("a.png", FIRST_COHORT) == "jokbo-solve/figures/a.png"
    assert _figure_key("a.png", SECOND) == f"jokbo-solve/figures/{SECOND}/a.png"
    assert _figure_key("a.png", None) not in (_figure_key("a.png", FIRST_COHORT), _figure_key("a.png", SECOND))
    print("PASS: 러너 토큰이 학번을 정한다 — 일감 줄·상한·박동이 학번마다, 자동 Main-Quiz는 새 학번에서 꺼져 있다")


def timetable_seed() -> None:
    """둘째 학번 시간표를 넣어도 첫 학번 칸이 지워지지 않는다(파일에 없는 칸 지우기가 학번 안에서만 돈다)."""
    path = TMP / "second.json"
    path.write_text(json.dumps([{"id": "official-1", "date": "2026-01-02", "startTime": "09:00", "endTime": "09:50",
                                 "title": f"{OWN}과목 2", "category": "lecture"}]), encoding="utf-8")
    seed_timetable(path, SECOND)
    with SessionLocal() as db:
        assert db.get(TimetableEvent, EVENT_A) is not None, "첫 학번 칸이 지워졌다"
        assert db.get(TimetableEvent, EVENT_B) is None, "둘째 학번의 옛 칸은 지워져야 한다"
        made = db.get(TimetableEvent, f"{SECOND}-official-1")
        assert made is not None and made.cohort == SECOND
        assert db.scalar(select(func.count()).select_from(TimetableEvent).where(TimetableEvent.cohort == FIRST_COHORT)) == 1
    try:
        seed_timetable(path, "nope")
    except SystemExit:
        pass
    else:
        raise AssertionError("없는 학번에 시간표가 들어갔다")
    print("PASS: 시간표 넣기는 그 학번의 칸만 바꾸고, 없는 학번은 거절한다")


def main() -> None:
    seeded = seed()
    client = TestClient(app, raise_server_exceptions=False)
    stored = client.put(f"/api/admin/jokbo/events/{EVENT_A}?audience=all", json=JOKBO, headers=RUNNER)
    assert stored.status_code == 200, stored.text
    params = {
        "subject": SUBJECT_A, "run_id": RUN_A, "event_id": EVENT_A, "user_id": USER_B,
        "generation_id": seeded["root_generation"]["id"], "session_id": seeded["root_session"]["id"],
        "asset_id": seeded["asset"]["id"], "revision": seeded["root_content"]["revision"],
        "question_id": f"{MARK}question", "feedback_id": "1", "note_id": "x", "index": "0",
        "kind": "notes_current", "source_id": "S1", "name": "x.png",
        "object_key": f"lectures/{SUBJECT_A}/{RUN_A}/notes_current/x.pdf",
        "date": TODAY.isoformat(), "build_id": "x", "slot": f"event:{EVENT_A}",
        "quiz_kind": "main", "job_id": "1", "item_id": "a", "notice_id": "1", "mine_id": "x", "version": "1",
    }
    real = {**params, **publish_real(client)}
    unauthenticated()
    for each in (params, real):
        sweep_reads(client, each)
        sweep_writes(client, each)
    control(client, params, real)
    # 반대 방향: 둘째 학번 강의에도 줄을 심고 첫 학번으로 돈다. 앞의 쓸기가 끝난 뒤에 심는다(둘째 학번 자기 화면이 엉터리 줄로 안 깨지게).
    theirs = seed_keyed(OWN, SUBJECT_B, RUN_B, EVENT_B, first_row=10)
    login(None)
    stored = client.put(f"/api/admin/jokbo/events/{EVENT_B}?audience=all", json=json.loads(json.dumps(JOKBO).replace(MARK, OWN)),
                        headers=RUNNER_B)
    assert stored.status_code == 200, stored.text
    sweep_back(client, {
        **params, "subject": SUBJECT_B, "run_id": RUN_B, "event_id": EVENT_B, "user_id": USER_A,
        "generation_id": theirs["root_generation"]["id"], "session_id": theirs["root_session"]["id"],
        "asset_id": theirs["asset"]["id"], "revision": theirs["root_content"]["revision"],
        "question_id": f"{OWN}question", "object_key": f"lectures/{SUBJECT_B}/{RUN_B}/notes_current/x.pdf",
        "slot": f"event:{EVENT_B}",
    })
    unowned()
    account_settings(client)
    writes_by_key(client)
    runners(client)
    timetable_seed()
    print("학번 격리 검사 모두 통과")


if __name__ == "__main__":
    main()
