"""족보 문항 사이트 교정(routes/jokbo.py `/api/admin/jokbo/events/{event}/items/{item}/fix`, docs/changes/2026-12-10-jokbo-site-fix).

관리자가 고친 것은 족보 문서(R2)가 아니라 표 `jokbo_item_fix`에 있고, 문서·오답노트를 내려줄 때 얹힌다.
러너가 족보를 다시 올려도 남고, 다시 올린 문서와 안 맞게 된 교정은 얹지 않는다. 되돌리면 원문이다.
"""

import os
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-jokbo-fix-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"))

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import JokboItemFix, JokboMark, JokboNote, TimetableEvent  # noqa: E402

RUNNER = {"Authorization": "Bearer runner-token"}
NOTES = ["오답 1", "근거상 정답일 수 있음. 2", "정답. (답안지 기준) 3"]


def doc(choices=("가", "나", "다")) -> dict:
    explanation = {"text": "답안지는 3이나 근거상 2다.", "choiceNotes": NOTES[:len(choices)], "caution": "답안지 오기로 보인다.",
                   "basis": {"kind": "knowledge"}, "answerCheck": "doubt"}
    return {
        "schema": "jokbo-solve/1",
        "lecture": {"eventId": "ev1", "runId": None, "number": "1", "title": "강의 1",
                    "currentProfessors": ["갑"], "professorSource": "notes"},
        "sections": [{"kind": "same", "professors": ["갑"], "years": ["2022"], "itemIds": ["a", "b"]}],
        "items": [
            {"id": "a", "year": 2022, "number": 14, "stem": "이 연구의 설계는?", "choices": list(choices), "answers": [len(choices)],
             "answerMode": "one_of", "answerStatus": "key", "verification": "pending", "explanation": explanation},
            {"id": "b", "year": 2022, "number": 15, "stem": "발문", "choices": ["1", "2"], "answers": [1],
             "answerMode": "one_of", "answerStatus": "key", "verification": "pending", "explanation": None},
        ],
    }


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add(TimetableEvent(id="ev1", date=date(2026, 12, 1), start_time="09:00", end_time="09:50",
                              title="강의 1", category="lecture", course="과목"))
        db.commit()
    client = TestClient(app)

    def login(uid, admin=False):
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id=uid, email=f"{uid}@example.com", is_admin=admin, apps={APP_STUDYEZ: ROLE_MEMBER})

    def upload(body):
        r = client.put("/api/admin/jokbo/events/ev1?audience=all", json=body, headers=RUNNER)
        assert r.status_code == 200, r.text

    def item(item_id="a"):
        got = client.get("/api/jokbo/events/ev1").json()["doc"]["items"]
        return next(it for it in got if it["id"] == item_id)

    upload(doc())
    fix = "/api/admin/jokbo/events/ev1/items/a/fix"

    # 학생 둘이 풀었다: 하나는 답안지 답(3)으로 맞고, 하나는 2를 골라 틀렸다. 메모도 하나.
    for uid, result in (("s1", "correct"), ("s2", "wrong")):
        login(uid)
        assert client.post("/api/jokbo/events/ev1/items/a/answer", json={"result": result}).status_code == 200
        assert client.post("/api/jokbo/events/ev1/items/b/answer", json={"result": "wrong"}).status_code == 200
    assert client.put("/api/jokbo/events/ev1/items/a/memo", json={"text": "내 메모"}).status_code == 200

    # 학생은 못 고친다
    assert client.put(fix, json={"note": "x", "answers": [2]}).status_code == 403
    assert client.delete(fix).status_code == 403

    login("boss", admin=True)
    # 사유 없음 · 바뀐 것 없음 · 선지 밖 답 · 없는 문항
    assert client.put(fix, json={"note": "", "answers": [2]}).status_code == 422
    assert client.put(fix, json={"note": "같음", "answers": [3], "stem": "이 연구의 설계는?"}).status_code == 422
    assert client.put(fix, json={"note": "범위 밖", "answers": [4]}).status_code == 422
    assert client.put("/api/admin/jokbo/events/ev1/items/zz/fix", json={"note": "x", "answers": [1]}).status_code == 404
    assert client.delete(fix).status_code == 404
    with SessionLocal() as db:
        assert db.query(JokboItemFix).count() == 0

    # 답만 고친다(풀이 기록은 그대로). 폼은 지금 값 전부를 보내고, 서버는 다른 칸만 남긴다.
    r = client.put(fix, json={"note": "답안지 오기: 코호트 내 환자-대조군 연구", "stem": "이 연구의 설계는?",
                              "choices": ["가", "나", "다"], "answers": [2], "answerMode": "one_of", "allCorrect": False})
    assert r.status_code == 200 and r.json()["clearedMarks"] == 0, r.text
    with SessionLocal() as db:
        row = db.get(JokboItemFix, ("ev1", "a"))
        assert row.patch == {"answers": [2]} and row.original == {"answers": [3]} and row.editor_id == "boss"
        assert db.query(JokboMark).count() == 4
    got = item()
    assert got["answers"] == [2] and got["originalAnswers"] == [3] and got["answerStatus"] == "key"
    assert got["verification"] == "corrected" and got["siteFixed"] is True
    assert got["correctionNote"] == "답안지 오기: 코호트 내 환자-대조군 연구"
    assert got["explanation"]["answerCheck"] == "agree"          # 사람이 답을 정했다
    assert got["explanation"]["choiceNotes"] == NOTES             # 해설은 안 고쳤으니 그대로
    assert "siteFixed" not in item("b") and item("b")["verification"] == "pending"
    assert r.json()["item"] == got

    # 학생에게도 같은 문항이 보이고, 오답노트의 문항도 교정된 것이다
    login("s2")
    assert item()["answers"] == [2]
    notes = {e["item"]["id"]: e["item"] for e in client.get("/api/jokbo/wrong-notes").json()["items"]}
    assert notes["a"]["answers"] == [2] and notes["a"]["originalAnswers"] == [3] and notes["b"]["answers"] == [1]

    # 발문·선지·해설까지 고치고 풀이 기록을 지운다 — 그 문항 것만, 메모는 남는다
    login("boss", admin=True)
    r = client.put(fix, json={
        "note": "답안지 오기", "stem": "이 연구의 설계는 무엇인가?", "choices": ["가", "나나", "다"], "answers": [2],
        "explanation": {"text": "코호트 안에서 환자·대조군을 뽑았다.", "choiceNotes": ["오답 1", "정답. 2", "오답 3"], "caution": ""},
        "resetMarks": True})
    assert r.status_code == 200 and r.json()["clearedMarks"] == 2, r.text
    got = item()
    assert got["stem"] == "이 연구의 설계는 무엇인가?" and got["choices"][1] == "나나"
    assert got["explanation"]["text"] == "코호트 안에서 환자·대조군을 뽑았다." and "caution" not in got["explanation"]
    assert got["explanation"]["choiceNotes"][1] == "정답. 2" and got["explanation"]["basis"] == {"kind": "knowledge"}
    with SessionLocal() as db:
        assert sorted((m.user_id, m.item_id) for m in db.query(JokboMark)) == [("s1", "b"), ("s2", "b")]
        assert db.query(JokboNote).count() == 1 and db.query(JokboItemFix).count() == 1
        assert set(db.get(JokboItemFix, ("ev1", "a")).patch) == {"stem", "choices", "answers", "explanation"}

    # 선지별 해설 수가 선지 수와 다르면 저장하지 않는다(앞 교정이 그대로 남는다)
    r = client.put(fix, json={"note": "x", "answers": [2], "explanation": {"choiceNotes": ["하나"]}})
    assert r.status_code == 422 and "choiceNotes" in r.text, r.text
    assert item()["stem"] == "이 연구의 설계는 무엇인가?"

    # 전원 정답 처리 · 답 없음으로
    r = client.put(fix, json={"note": "전원 정답", "allCorrect": True})
    assert r.status_code == 200 and r.json()["item"]["answerStatus"] == "all-correct" and r.json()["item"]["answers"] == []
    assert item()["originalAnswers"] == [3]
    r = client.put(fix, json={"note": "답 미상", "answers": []})
    assert r.status_code == 200 and r.json()["item"]["answerStatus"] == "missing"
    assert r.json()["item"]["explanation"]["answerCheck"] == "no-key"

    # 러너가 족보를 다시 올려도 교정은 남는다
    assert client.put(fix, json={"note": "답안지 오기", "answers": [2]}).status_code == 200
    upload(doc())
    assert item()["answers"] == [2]
    # 다시 올린 문서와 안 맞게 된 교정(선지가 둘로 줄어 답 2는 되지만 … 여기선 선지 1개)은 얹지 않고 원문을 낸다
    upload(doc(choices=("가",)))
    got = item()
    assert got["answers"] == [1] and "siteFixed" not in got
    upload(doc())
    assert item()["answers"] == [2]

    # 되돌리기: 원문으로, 풀이 기록은 그대로
    r = client.delete(fix)
    assert r.status_code == 200 and r.json()["item"]["answers"] == [3] and "siteFixed" not in r.json()["item"]
    got = item()
    assert got["answers"] == [3] and got["verification"] == "pending" and got["explanation"]["answerCheck"] == "doubt"
    with SessionLocal() as db:
        assert db.query(JokboItemFix).count() == 0 and db.query(JokboMark).count() == 2

    # 같은 족보를 쓰는 칸(alsoOf): 둘째 칸에서 고쳐도 첫 칸에 보이고, 기록 지우기는 어느 칸에서 풀었든 지운다
    with SessionLocal() as db:
        db.add(TimetableEvent(id="ev1b", date=date(2026, 12, 1), start_time="10:00", end_time="10:50",
                              title="강의 1", category="lecture", course="과목"))
        db.commit()
    twin = doc()
    twin["lecture"].update(eventId="ev1b", alsoOf="ev1")
    assert client.put("/api/admin/jokbo/events/ev1b?audience=all", json=twin, headers=RUNNER).status_code == 200
    twin_fix = "/api/admin/jokbo/events/ev1b/items/a/fix"
    login("s1")
    assert client.post("/api/jokbo/events/ev1/items/a/answer", json={"result": "correct"}).status_code == 200
    login("boss", admin=True)
    r = client.put(twin_fix, json={"note": "답안지 오기", "answers": [2], "resetMarks": True})
    assert r.status_code == 200 and r.json()["clearedMarks"] == 1, r.text
    assert item()["answers"] == [2]
    twin_item = next(it for it in client.get("/api/jokbo/events/ev1b").json()["doc"]["items"] if it["id"] == "a")
    assert twin_item["answers"] == [2] and twin_item["siteFixed"] is True
    with SessionLocal() as db:
        assert [row.event_id for row in db.query(JokboItemFix)] == ["ev1"]
        assert db.query(JokboMark).filter(JokboMark.item_id == "a").count() == 0
        assert db.query(JokboMark).filter(JokboMark.item_id == "b").count() == 2
    assert client.delete(fix).status_code == 200  # 첫 칸에서 되돌려도 같은 교정이다
    assert client.delete(twin_fix).status_code == 404
    assert item()["answers"] == [3]

    # 로그인 없으면 거절
    app.dependency_overrides.pop(get_current_user, None)
    assert client.put(fix, json={"note": "x", "answers": [2]}).status_code in (401, 403)
    print("jokbo fix OK")


if __name__ == "__main__":
    main()
