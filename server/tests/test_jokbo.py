"""족보 풀이(routes/jokbo.py): 러너 업로드 계약 검사, 그림 확인, 관리자 먼저 공개, 학생 읽기·서명 그림."""

import copy
import os
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-jokbo-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"))

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import TimetableEvent  # noqa: E402

RUNNER = {"Authorization": "Bearer runner-token"}
DOC = {
    "schema": "jokbo-solve/1",
    "lecture": {"eventId": "ev18", "runId": "261109_01", "number": "18", "title": "헤모필루스",
                "currentProfessors": ["갑"], "professorSource": "notes"},
    "sections": [{"kind": "same", "professors": ["갑"], "years": ["2025"], "itemIds": ["a"]},
                 {"kind": "other", "professors": ["을"], "years": ["2020"], "itemIds": ["b"]}],
    "items": [
        {"id": "a", "year": 2025, "number": 1, "stem": "발문", "choices": ["1", "2"], "answers": [1],
         "answerMode": "one_of", "answerStatus": "key", "verification": "pending", "explanation": None,
         "figures": [{"file": "a-1.png", "w": 1, "h": 1}]},
        {"id": "b", "year": 2020, "number": 2, "stem": "발문", "choices": ["1", "2"], "answers": [2],
         "answerMode": "one_of", "answerStatus": "key", "verification": "pending", "explanation": None},
    ],
}


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add(TimetableEvent(id="ev18", date=date(2026, 11, 9), start_time="09:00", end_time="09:50",
                              title="감염과 면역 18", category="lecture", course="감염과 면역"))
        db.commit()
    client = TestClient(app)

    def login(admin=False):
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id="admin" if admin else "student", email="x@example.com", is_admin=admin,
            apps={APP_STUDYEZ: ROLE_MEMBER})

    # 업로드 전: 없음
    login()
    assert client.get("/api/jokbo/events/ev18/summary").status_code == 404

    # 계약 위반·경로 불일치·없는 칸·그림 없음은 거절
    bad = copy.deepcopy(DOC)
    bad["sections"].reverse()
    assert client.put("/api/admin/jokbo/events/ev18", json=bad, headers=RUNNER).status_code == 422
    assert client.put("/api/admin/jokbo/events/nope", json=DOC, headers=RUNNER).status_code == 404
    r = client.put("/api/admin/jokbo/events/ev18", json=DOC, headers=RUNNER)
    assert r.status_code == 409 and r.json()["detail"]["files"] == ["a-1.png"], r.text

    # 그림 → 문서. 기본은 관리자에게만.
    assert client.get("/api/admin/jokbo/figures/a-1.png", headers=RUNNER).json()["size"] is None
    assert client.put("/api/admin/jokbo/figures/a-1.png", content=b"\x89PNG", headers=RUNNER).json()["size"] == 4
    assert client.put("/api/admin/jokbo/figures/..%2Fx.png", content=b"x", headers=RUNNER).status_code in (404, 422)
    r = client.put("/api/admin/jokbo/events/ev18", json=DOC, headers=RUNNER)
    assert r.status_code == 200 and r.json()["audience"] == "admin" and r.json()["sameItems"] == 1, r.text

    assert client.get("/api/jokbo/events/ev18/summary").status_code == 404  # 학생에게는 아직 안 보인다
    login(admin=True)
    got = client.get("/api/jokbo/events/ev18").json()
    assert got["otherItems"] == 1 and got["doc"]["items"][0]["figures"][0]["url"], got

    # 모두에게 연다
    assert client.put("/api/admin/jokbo/events/ev18?audience=all", json=DOC, headers=RUNNER).status_code == 200
    login()
    s = client.get("/api/jokbo/events/ev18/summary").json()
    assert s == {"eventId": "ev18", "audience": "all", "items": 2, "sameItems": 1, "otherItems": 1, "unknownItems": 0}, s
    assert client.get("/api/jokbo/events/ev18").json()["doc"]["items"][1]["answers"] == [2]
    # 여러 칸 요약(족보 모아풀기 2026-11-18): 있는 칸만, 겹침·모양 틀린 ID는 빠진다. 1–200개.
    summaries = lambda ids: client.post("/api/jokbo/summaries", json={"eventIds": ids})
    assert summaries(["ev18", "nope", "ev18", "../x"]).json() == {"summaries": [{**s, "sameSeen": 0}]}
    assert summaries([]).status_code == 422
    assert summaries([f"e{i}" for i in range(201)]).status_code == 422

    # 학생은 올릴 수 없다
    assert client.put("/api/admin/jokbo/events/ev18", json=DOC).status_code in (401, 403)

    # ── 오답노트(2026-11-14)
    assert client.get("/api/jokbo/wrong-notes").json() == {"items": [], "missing": 0}
    ans = lambda item, result: client.post(f"/api/jokbo/events/ev18/items/{item}/answer", json={"result": result})
    mark = lambda item, band: client.put(f"/api/jokbo/events/ev18/items/{item}/mark", json={"band": band})
    assert ans("zz", "wrong").status_code == 404  # 없는 문항
    assert ans("a", "maybe").status_code == 422
    # 족보 풀이 Z로 고른 답 취소(2026-11-24): answer가 준 before로 돌리고 횟수를 뺀다
    undo = lambda item, result, before: client.post(f"/api/jokbo/events/ev18/items/{item}/answer/undo",
                                                    json={"result": result, "before": before})
    m = ans("a", "wrong").json()
    assert m["band"] == "high" and m["before"] == {"band": None, "markedAt": None, "lastResult": None, "answeredAt": None}, m
    # 「오늘」의 미열람 족보(2026-12-08-today-planner): 같은 교수 문제 중 푼 수. 다른 교수 문제는 세지 않는다.
    assert ans("b", "correct").status_code == 200
    assert summaries(["ev18"]).json()["summaries"][0]["sameSeen"] == 1
    assert undo("b", "correct", {"band": None, "markedAt": None, "lastResult": None, "answeredAt": None}).status_code == 200
    assert undo("a", "correct", m["before"]).status_code == 409  # 마지막 풀이가 아니다
    assert undo("a", "wrong", {"band": "top"}).status_code == 422
    u = undo("a", "wrong", m["before"])
    assert u.status_code == 200 and u.json()["wrongCount"] == 0 and u.json()["band"] is None, u.text
    assert client.get("/api/jokbo/marks?eventId=ev18").json()["marks"] == []  # 처음 푼 문항은 기록이 없던 상태
    assert summaries(["ev18"]).json()["summaries"][0]["sameSeen"] == 0
    assert undo("a", "wrong", m["before"]).status_code == 409
    # 사람이 붙인 표시 위에서 틀렸다가 취소하면 그 표시·시각으로 돌아간다
    marked = mark("a", "mid").json()
    m = ans("a", "wrong").json()
    assert m["band"] == "high" and m["before"]["band"] == "mid"
    u = undo("a", "wrong", m["before"]).json()
    assert u["band"] == "mid" and u["markedAt"] == marked["markedAt"] and u["wrongCount"] == 0 and u["answeredAt"] is None, u
    assert mark("a", None).json()["band"] is None
    # 맞히면 기록만, 표시는 안 붙는다
    m = ans("a", "correct").json()
    assert m["band"] is None and m["rightCount"] == 1 and m["lastResult"] == "correct", m
    assert client.get("/api/jokbo/wrong-notes").json()["items"] == []
    # 틀리면 「틀림」이 붙고, 다시 맞혀도 떼지 않는다
    assert ans("b", "wrong").json()["band"] == "high"
    m = ans("b", "correct").json()
    assert m["band"] == "high" and m["wrongCount"] == 1 and m["rightCount"] == 1, m
    # 두 번째 풀이만 취소: 앞 풀이의 결과·시각은 남는다
    u = undo("b", "correct", m["before"]).json()
    assert (u["rightCount"], u["wrongCount"], u["band"], u["lastResult"]) == (0, 1, "high", "wrong"), u
    assert u["answeredAt"] == m["before"]["answeredAt"] is not None, u
    m = ans("b", "correct").json()
    assert m["wrongCount"] == 1 and m["rightCount"] == 1, m
    # 손으로 표시: a를 「헷갈림」
    assert mark("a", "low").json()["band"] == "low"
    assert mark("a", "top").status_code == 422
    notes = client.get("/api/jokbo/wrong-notes").json()
    assert [e["item"]["id"] for e in notes["items"]] == ["b", "a"], notes  # 상 → 하
    first = notes["items"][0]
    assert first["kind"] == "other" and first["professors"] == ["을"] and first["lecture"]["eventId"] == "ev18"
    assert notes["items"][1]["item"]["figures"][0]["url"]
    # 떼면 빠지고, 푼 기록은 남는다
    m = mark("b", None).json()
    assert m["band"] is None and m["wrongCount"] == 1, m
    assert [e["item"]["id"] for e in client.get("/api/jokbo/wrong-notes").json()["items"]] == ["a"]
    assert len(client.get("/api/jokbo/marks?eventId=ev18").json()["marks"]) == 2
    # 족보 회독: 마무리 화면에 닿을 때마다 한 줄. 시간표 칸에 실린다.
    def rounds_on_timetable(event_id="ev18"):
        events = client.get("/api/timetable").json()["events"]
        return next(e["jokboRounds"] for e in events if e["id"] == event_id)
    assert rounds_on_timetable() == 0
    assert client.post("/api/jokbo/events/ev18/rounds").json() == {"jokboRounds": 1}
    assert client.post("/api/jokbo/events/ev18/rounds").json() == {"jokboRounds": 2}
    assert rounds_on_timetable() == 2
    assert client.post("/api/jokbo/events/nope/rounds").status_code == 404
    assert next(e for e in client.get("/api/timetable?include_study=false").json()["events"]
                if e["id"] == "ev18")["jokboRounds"] == 0

    # ── 같은 족보를 쓰는 칸(2026-12-10-jokbo-shared-sync): 둘째 칸은 첫 칸 문서 사본(alsoOf). 하나만 풀어도 함께.
    with SessionLocal() as db:
        for eid, start in (("ev18b", "10:00"), ("ev19", "11:00")):
            db.add(TimetableEvent(id=eid, date=date(2026, 11, 9), start_time=start, end_time=start[:3] + "50",
                                  title="감염과 면역 18" if eid == "ev18b" else "감염과 면역 19",
                                  category="lecture", course="감염과 면역"))
        db.commit()
    twin = copy.deepcopy(DOC)
    twin["lecture"].update(eventId="ev18b", alsoOf="ev18")
    other = copy.deepcopy(DOC)
    other["lecture"]["eventId"] = "ev19"
    for item, new in zip(other["items"], ("c", "d")):
        item.update(id=new, figures=[])
    other["sections"][0]["itemIds"], other["sections"][1]["itemIds"] = ["c"], ["d"]
    for eid, doc in (("ev18b", twin), ("ev19", other)):
        assert client.put(f"/api/admin/jokbo/events/{eid}?audience=all", json=doc, headers=RUNNER).status_code == 200
    marks_of = lambda eid: sorted(m["itemId"] for m in client.get(f"/api/jokbo/marks?eventId={eid}").json()["marks"])
    assert marks_of("ev18b") == ["a", "b"] and marks_of("ev19") == []  # 첫 칸에서 푼 기록이 둘째 칸에도
    seen = {s["eventId"]: s["sameSeen"] for s in summaries(["ev18", "ev18b", "ev19"]).json()["summaries"]}
    assert seen == {"ev18": 1, "ev18b": 1, "ev19": 0}, seen
    assert client.post("/api/jokbo/events/ev18b/items/b/answer", json={"result": "correct"}).status_code == 200
    assert marks_of("ev18") == ["a", "b"]  # 둘째 칸에서 풀어도 첫 칸에 남는다
    assert client.put("/api/jokbo/events/ev18b/items/a/star", json={"starred": True}).status_code == 200
    assert [n["itemId"] for n in client.get("/api/jokbo/notes?eventId=ev18").json()["notes"]] == ["a"]
    assert client.get("/api/jokbo/notes?eventId=ev19").json()["notes"] == []
    assert client.put("/api/jokbo/events/ev18b/items/a/star", json={"starred": False}).status_code == 200
    # 회독: 둘째 칸에서 끝내면 첫 칸에도 하나. 같은 날 다른 족보 칸은 그대로.
    assert client.post("/api/jokbo/events/ev18b/rounds").json() == {"jokboRounds": 1}
    assert (rounds_on_timetable("ev18"), rounds_on_timetable("ev18b"), rounds_on_timetable("ev19")) == (3, 1, 0)
    assert client.post("/api/jokbo/events/ev18/rounds").json() == {"jokboRounds": 4}
    assert (rounds_on_timetable("ev18"), rounds_on_timetable("ev18b"), rounds_on_timetable("ev19")) == (4, 2, 0)

    # 남의 기록은 안 보인다
    login(admin=True)
    assert client.get("/api/jokbo/marks").json()["marks"] == []
    assert rounds_on_timetable() == 0
    # 족보를 관리자 전용으로 되돌리면 학생 오답노트에서는 빠지고 missing으로 센다
    assert client.put("/api/admin/jokbo/events/ev18", json=DOC, headers=RUNNER).status_code == 200
    login()
    assert client.get("/api/jokbo/wrong-notes").json() == {"items": [], "missing": 1}
    assert summaries(["ev18"]).json() == {"summaries": []}  # 관리자만 족보는 학생 목록에 안 보인다
    login(admin=True)
    assert [x["eventId"] for x in summaries(["ev18"]).json()["summaries"]] == ["ev18"]
    login()
    assert ans("a", "wrong").status_code == 404
    assert client.post("/api/jokbo/events/ev18/rounds").status_code == 404  # 안 보이는 족보에는 못 더한다
    print("jokbo: 모두 통과")


if __name__ == "__main__":
    main()
