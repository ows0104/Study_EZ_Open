"""족보 내 메모·별표(routes/jokbo.py `/api/jokbo/notes`·`…/memo`·`…/star`, docs/changes/2026-12-03-jokbo-memo-star).

사람·문항마다 한 줄. 자기 것만. 메모와 별표는 서로 건드리지 않고, 둘 다 비면 줄이 없어진다.
풀이 기록(jokbo_mark)과 따로라 Z로 답을 취소해도 남는다. 오답노트 줄에 같이 실린다.
"""

import os
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-jokbo-note-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"))

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import JokboMark, JokboNote, TimetableEvent  # noqa: E402

RUNNER = {"Authorization": "Bearer runner-token"}


def doc(event_id: str, number: str, ids: list[str]) -> dict:
    return {
        "schema": "jokbo-solve/1",
        "lecture": {"eventId": event_id, "runId": None, "number": number, "title": f"강의 {number}",
                    "currentProfessors": ["갑"], "professorSource": "notes"},
        "sections": [{"kind": "same", "professors": ["갑"], "years": ["2025"], "itemIds": ids}],
        "items": [
            {"id": i, "year": 2025, "number": n, "stem": "발문", "choices": ["1", "2"], "answers": [1],
             "answerMode": "one_of", "answerStatus": "key", "verification": "pending", "explanation": None}
            for n, i in enumerate(ids, 1)
        ],
    }


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for n, event_id in enumerate(["ev1", "ev2"], 1):
            db.add(TimetableEvent(id=event_id, date=date(2026, 12, n), start_time="09:00", end_time="09:50",
                                  title=f"강의 {n}", category="lecture", course="과목"))
        db.commit()
    client = TestClient(app)

    def login(uid):
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id=uid, email=f"{uid}@example.com", is_admin=False, apps={APP_STUDYEZ: ROLE_MEMBER})

    for n, (event_id, ids) in enumerate([("ev1", ["a", "b"]), ("ev2", ["c", "d"])], 1):
        r = client.put(f"/api/admin/jokbo/events/{event_id}?audience=all", json=doc(event_id, str(n), ids), headers=RUNNER)
        assert r.status_code == 200, r.text

    login("me")
    assert client.get("/api/jokbo/notes").json() == {"notes": []}

    # 별표: 붙이기 → 읽기 → 다시 붙여도 그대로 → 떼면 줄이 없어진다
    r = client.put("/api/jokbo/events/ev1/items/a/star", json={"starred": True})
    assert r.status_code == 200 and r.json() == {"itemId": "a", "eventId": "ev1", "memo": "", "starred": True}, r.text
    with SessionLocal() as db:
        first = db.get(JokboNote, ("me", "a")).starred_at
    assert client.put("/api/jokbo/events/ev1/items/a/star", json={"starred": True}).json()["starred"] is True
    with SessionLocal() as db:
        assert db.get(JokboNote, ("me", "a")).starred_at == first  # 붙인 때는 처음 그대로
    assert client.put("/api/jokbo/events/ev1/items/a/star", json={"starred": False}).json()["starred"] is False
    with SessionLocal() as db:
        assert db.query(JokboNote).count() == 0

    # 메모: 앞뒤 공백을 떼고 저장, 별표와 서로 건드리지 않는다
    r = client.put("/api/jokbo/events/ev1/items/a/memo", json={"text": "  헷갈린 선지 3  "})
    assert r.status_code == 200 and r.json()["memo"] == "헷갈린 선지 3" and r.json()["starred"] is False, r.text
    assert client.put("/api/jokbo/events/ev1/items/a/star", json={"starred": True}).json()["memo"] == "헷갈린 선지 3"
    assert client.put("/api/jokbo/events/ev1/items/a/memo", json={"text": "고침"}).json() == {
        "itemId": "a", "eventId": "ev1", "memo": "고침", "starred": True}
    # 메모를 비워도 별표가 있으면 줄이 남는다
    assert client.put("/api/jokbo/events/ev1/items/a/memo", json={"text": "   "}).json() == {
        "itemId": "a", "eventId": "ev1", "memo": "", "starred": True}
    assert client.put("/api/jokbo/events/ev1/items/a/memo", json={"text": "다시"}).status_code == 200
    # 길이 상한·없는 문항·없는 칸
    assert client.put("/api/jokbo/events/ev1/items/a/memo", json={"text": "x" * 2001}).status_code == 422
    assert client.put("/api/jokbo/events/ev1/items/zzz/memo", json={"text": "x"}).status_code == 404
    assert client.put("/api/jokbo/events/ev1/items/zzz/star", json={"starred": True}).status_code == 404
    assert client.put("/api/jokbo/events/nope/items/a/star", json={"starred": True}).status_code == 404

    # 다른 칸(열쇠는 jokbo_mark처럼 사람·문항 ID다. 족보 ID는 원천 ID라 칸끼리 겹치지 않는다)
    assert client.put("/api/jokbo/events/ev2/items/c/star", json={"starred": True}).status_code == 200
    assert client.put("/api/jokbo/events/ev2/items/c/memo", json={"text": "둘째 칸"}).status_code == 200

    # 읽기: 전부 / 한 칸 / 별표만(붙인 순서)
    everything = client.get("/api/jokbo/notes").json()["notes"]
    assert sorted((n["eventId"], n["itemId"]) for n in everything) == [("ev1", "a"), ("ev2", "c")], everything
    assert client.get("/api/jokbo/notes?eventId=ev2").json()["notes"] == [
        {"itemId": "c", "eventId": "ev2", "memo": "둘째 칸", "starred": True}]
    assert [n["itemId"] for n in client.get("/api/jokbo/notes?starred=true").json()["notes"]] == ["a", "c"]
    assert client.put("/api/jokbo/events/ev2/items/c/star", json={"starred": False}).json()["memo"] == "둘째 칸"
    assert [n["itemId"] for n in client.get("/api/jokbo/notes?starred=true").json()["notes"]] == ["a"]

    # 풀이 기록과 따로: 답을 기록했다 Z로 취소해 jokbo_mark 줄이 지워져도 메모·별표는 남는다
    got = client.post("/api/jokbo/events/ev1/items/a/answer", json={"result": "wrong"}).json()
    assert client.post("/api/jokbo/events/ev1/items/a/answer/undo",
                       json={"result": "wrong", "before": got["before"]}).status_code == 200
    with SessionLocal() as db:
        assert db.get(JokboMark, ("me", "a")) is None
    assert client.get("/api/jokbo/notes?eventId=ev1").json()["notes"] == [
        {"itemId": "a", "eventId": "ev1", "memo": "다시", "starred": True}]

    # 오답노트 줄에 메모·별표가 같이 실린다
    assert client.post("/api/jokbo/events/ev1/items/a/answer", json={"result": "wrong"}).status_code == 200
    assert client.post("/api/jokbo/events/ev1/items/b/answer", json={"result": "wrong"}).status_code == 200
    notes = {e["item"]["id"]: e for e in client.get("/api/jokbo/wrong-notes").json()["items"]}
    assert (notes["a"]["memo"], notes["a"]["starred"]) == ("다시", True), notes["a"]
    assert (notes["b"]["memo"], notes["b"]["starred"]) == ("", False), notes["b"]
    # 블럭 거르기(2026-12-08-wrongnote-block): event=를 주면 그 칸의 것만, 없는 칸이면 빈 목록
    assert client.post("/api/jokbo/events/ev2/items/c/answer", json={"result": "wrong"}).status_code == 200
    def ids(query: str) -> list[str]:
        return sorted(e["item"]["id"] for e in client.get(f"/api/jokbo/wrong-notes{query}").json()["items"])
    assert ids("") == ["a", "b", "c"]
    assert ids("?event=ev1") == ["a", "b"]
    assert ids("?event=ev2") == ["c"]
    assert ids("?event=ev1&event=ev2") == ["a", "b", "c"]
    assert ids("?event=nowhere") == []

    # 남의 메모·별표는 안 보이고, 내 것을 건드리지 못한다
    login("someone-else")
    assert client.get("/api/jokbo/notes").json() == {"notes": []}
    assert client.put("/api/jokbo/events/ev1/items/a/star", json={"starred": False}).json()["starred"] is False
    login("me")
    assert client.get("/api/jokbo/notes?eventId=ev1").json()["notes"][0]["starred"] is True

    # 별표만 모아풀기 판의 자리
    run = {"v": 1, "eventIds": ["ev1"], "items": ["ev1~a"], "results": [], "shown": False, "full": False, "at": 1}
    assert client.put("/api/jokbo/run?slot=starred", json={"run": run}).status_code == 200
    assert client.get("/api/jokbo/run?slot=starred").json()["run"] == run
    assert client.get("/api/jokbo/run?slot=mix").json()["run"] is None

    # 로그인 없으면 거절
    app.dependency_overrides.pop(get_current_user, None)
    assert client.get("/api/jokbo/notes").status_code in (401, 403)
    assert client.put("/api/jokbo/events/ev1/items/a/star", json={"starred": True}).status_code in (401, 403)
    print("jokbo note OK")


if __name__ == "__main__":
    main()
