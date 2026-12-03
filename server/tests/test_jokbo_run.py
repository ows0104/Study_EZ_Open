"""족보 이어풀기 폰↔웹(routes/jokbo.py `/api/jokbo/run`, docs/changes/2026-12-02-jokbo-run-sync).

자리마다 한 판을 읽고·덮어쓰고·지운다. 자기 판만. 자리 형식·판 모양·크기 상한.
"""

import os
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-jokbo-run-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"))

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import JokboRun  # noqa: E402

RUN = {"v": 1, "eventIds": ["evA", "evB"], "items": ["evA~a1", "evB~b1", "evA~a2"],
       "results": [{"id": "evA~a1", "verdict": "correct", "picked": [1], "band": None}],
       "shown": False, "full": True, "at": 1}


def main():
    Base.metadata.create_all(engine)
    client = TestClient(app)

    def login(uid):
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id=uid, email=f"{uid}@example.com", is_admin=False, apps={APP_STUDYEZ: ROLE_MEMBER})

    login("phone-user")
    # 처음엔 없음
    assert client.get("/api/jokbo/run?slot=mix").json() == {"run": None, "updatedAt": None}

    # 저장 → 읽기(다른 기기도 같은 계정이면 같은 판)
    r = client.put("/api/jokbo/run?slot=mix", json={"run": RUN})
    assert r.status_code == 200 and r.json()["ok"], r.text
    got = client.get("/api/jokbo/run?slot=mix").json()
    assert got["run"] == RUN and got["updatedAt"], got

    # 덮어쓰기: 나중 것이 남는다
    later = {**RUN, "results": RUN["results"] + [{"id": "evB~b1", "verdict": "wrong", "picked": [2]}], "at": 2}
    assert client.put("/api/jokbo/run?slot=mix", json={"run": later}).status_code == 200
    assert client.get("/api/jokbo/run?slot=mix").json()["run"]["at"] == 2

    # 강의 하나 자리는 따로
    one = {**RUN, "eventIds": ["evA"], "items": ["a1", "a2"], "results": []}
    assert client.put("/api/jokbo/run?slot=event:evA", json={"run": one}).status_code == 200
    assert client.get("/api/jokbo/run?slot=event:evA").json()["run"]["items"] == ["a1", "a2"]
    assert client.get("/api/jokbo/run?slot=mix").json()["run"]["at"] == 2

    # 남의 판은 안 보인다
    login("someone-else")
    assert client.get("/api/jokbo/run?slot=mix").json()["run"] is None
    assert client.delete("/api/jokbo/run?slot=mix").json() == {"ok": True}  # 남의 것은 안 지운다
    login("phone-user")
    assert client.get("/api/jokbo/run?slot=mix").json()["run"]["at"] == 2

    # 자리 형식·판 모양·크기
    for slot in ("", "other", "event:", "event:a/b", "event:" + "x" * 65, "mix2"):
        assert client.get("/api/jokbo/run", params={"slot": slot}).status_code == 422, slot
    for bad in ({}, {**RUN, "v": 2}, {**RUN, "items": []}, {**RUN, "eventIds": [1]}, {**RUN, "results": "x"},
                {**RUN, "results": ["x"]}):
        assert client.put("/api/jokbo/run?slot=mix", json={"run": bad}).status_code == 422, bad
    huge = {**RUN, "items": ["evA~" + "x" * 60] * 5000}
    assert client.put("/api/jokbo/run?slot=mix", json={"run": huge}).status_code == 422
    assert client.put("/api/jokbo/run?slot=mix", json={"run": {**RUN, "items": ["k"] * 5001}}).status_code == 422
    assert client.get("/api/jokbo/run?slot=mix").json()["run"]["at"] == 2  # 거절된 쓰기는 남지 않는다

    # 지우기: 있으면 지우고, 없어도 성공
    assert client.delete("/api/jokbo/run?slot=mix").json() == {"ok": True}
    assert client.get("/api/jokbo/run?slot=mix").json()["run"] is None
    assert client.delete("/api/jokbo/run?slot=mix").json() == {"ok": True}
    with SessionLocal() as db:
        assert db.query(JokboRun).count() == 1  # event:evA만 남음

    # 로그인 없으면 거절
    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/api/jokbo/run?slot=mix").status_code in (401, 403)
    print("jokbo run OK")


if __name__ == "__main__":
    main()
