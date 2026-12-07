"""쓸기가 풀이용 족보를 스스로 만들어 올리고 해설 일꾼을 띄운다 (docs/changes/2026-12-08-jokbo-solve-auto)."""
import json
from datetime import date
from pathlib import Path

import pytest

fitz = pytest.importorskip("fitz")

from runner import jokbo_solve, jokbo_solve_auto, jokbo_solve_explain, jokbo_solve_source
from tests.runner.test_jokbo_pdf_auto import SUBJECT, _book, _cut

RUN = "261207_01"
TODAY = date(2026, 12, 8)


def _setup(tmp: Path) -> tuple[Path, dict]:
    book = tmp / "2026" / "족보.pdf"
    book.parent.mkdir()
    _book(book)
    slice_md = _cut(tmp, book)
    cut = slice_md.parent.parent.parent
    (cut.parent / "current").write_text(cut.name, encoding="utf-8")
    cache = tmp / RUN / "bank" / "jokbo.json"
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps({"cut": str(cut), "slice": str(slice_md)}), encoding="utf-8")
    timetable = tmp / "timetable.json"
    timetable.write_text(json.dumps([{"id": "official-aaa", "title": SUBJECT, "date": "2026-12-07", "startTime": "09:00",
                                      "details": "가상 강의\n홍길동", "professor": "홍길동"}], ensure_ascii=False),
                         encoding="utf-8")
    return timetable, {RUN: {"title": "가상 강의", "date": "2026-12-07", "notes": []}}


def _sweep(tmp, timetable, lectures, sent, spawned, **kw):
    def upload(root, api, token, audience, only, edition):
        index = json.loads((root / edition / "index.json").read_text(encoding="utf-8"))
        docs = [json.loads((root / edition / l["file"]).read_text(encoding="utf-8")) for l in index["lectures"]
                if l["eventId"] in only]
        sent.append({"audience": audience, "docs": docs})
        return {"figuresSent": 0, "figuresSkipped": 0, "lectures": [{"number": d["lecture"]["number"]} for d in docs]}
    return jokbo_solve_auto.sweep(tmp, SUBJECT, lectures, timetable, None, "http://api", "token", today=TODAY,
                                  upload=upload, spawn=lambda *a: spawned.append(a), **kw)


@pytest.fixture(autouse=True)
def _no_auto_edition():
    yield
    jokbo_solve.EDITIONS.pop(jokbo_solve.AUTO, None)


def test_쓸기가_원천을_만들고_학생_공개로_올린_뒤_해설_일꾼을_띄운다(tmp_path, monkeypatch):
    monkeypatch.setattr("runner.deck.jokbo_dir", lambda runs, subject: next(
        p for p in (Path(runs) / "_materials" / subject).iterdir() if (p / "cut.json").is_file()))
    timetable, lectures = _setup(tmp_path)
    sent, spawned = [], []
    lines = _sweep(tmp_path, timetable, lectures, sent, spawned)
    assert len(sent) == 1 and sent[0]["audience"] == "all"
    doc = sent[0]["docs"][0]
    assert doc["schema"] == "jokbo-solve/1" and doc["lecture"]["eventId"] == "official-aaa" and doc["edition"] == "auto"
    # 가상 문항 「첫째…」「둘째…」는 발문이 거의 같고 선지가 같아 한 문제로 합쳐진다(빌드의 중복 합침)
    assert [it["answers"] for it in doc["items"]] == [[1], [1]] and len(doc["items"][0]["mergedFrom"]) == 1
    assert all(it["id"].startswith(jokbo_solve_source.prefix_of(SUBJECT) + "_1_") and len(it["choices"]) == 5
               for it in doc["items"])
    assert doc["sections"][0]["kind"] == "same"                       # 올해 교수(시간표)가 낸 해가 앞
    assert len(spawned) == 1 and any("올림(학생 공개)" in l for l in lines) and any("해설 일꾼" in l for l in lines)
    root = tmp_path / "_materials" / SUBJECT / "jokbo-solve"
    assert (root / "source" / "regions" / f"{doc['items'][0]['id']}.png").is_file()
    assert not (root / jokbo_solve_auto.LOCK).exists()

    # 둘째 회차: 바뀐 것이 없으면 원천도 다시 안 만들고 올리지도 않는다
    stamp = (root / "source" / "report.json").stat().st_mtime_ns
    sent.clear()
    _sweep(tmp_path, timetable, lectures, sent, spawned)
    assert sent == [] and (root / "source" / "report.json").stat().st_mtime_ns == stamp

    # 해설 일꾼이 쓰면 다음 회차가 그 강의를 다시 올린다
    def ask(prompt, images, label):
        rows = json.loads(prompt.split("## 문항\n", 1)[1].split("\n\n## 필기 글", 1)[0])
        assert len(images) == len(rows) and "가상 강의" in prompt
        return json.dumps({"items": [{
            "id": r["id"], "text": "해설", "choiceNotes": ["정답." if i == 0 else "오답." for i in range(5)],
            "caution": None, "basisKind": "knowledge", "basisPages": [3], "answerCheck": "agree",
            "proposedAnswers": [2], "lecture": None} for r in rows]})
    result = jokbo_solve_explain.work(tmp_path, SUBJECT, ask=ask, log=lambda *a, **k: None)
    assert result["accepted"] == 3 and result["explained"] == 3 and result["calls"] == 1
    spawned.clear()
    _sweep(tmp_path, timetable, lectures, sent, spawned)
    explained = sent[0]["docs"][0]["items"]
    assert all(it["explanation"]["text"] == "해설" and it["explanation"]["basis"] == {"kind": "knowledge", "pages": []}
               and "proposedAnswers" not in it["explanation"] for it in explained)
    assert spawned == []                                              # 다 썼으면 일꾼을 다시 띄우지 않는다


def test_손으로_만든_과목과_지나간_블럭과_사람_폴더는_건드리지_않는다(tmp_path, monkeypatch):
    monkeypatch.setattr("runner.deck.jokbo_dir", lambda runs, subject: next(
        p for p in (Path(runs) / "_materials" / subject).iterdir() if (p / "cut.json").is_file()))
    timetable, lectures = _setup(tmp_path)
    sent, spawned = [], []
    root = tmp_path / "_materials" / SUBJECT / "jokbo-solve"
    # 지나간 블럭
    assert jokbo_solve_auto.sweep(tmp_path, SUBJECT, lectures, timetable, None, "http://api", "token",
                                  today=date(2027, 1, 20), spawn=lambda *a: spawned.append(a)) == []
    assert not root.exists()
    # 손으로 만든 판이 있는 과목
    monkeypatch.setitem(jokbo_solve.EDITIONS, "hand-1", {"block": SUBJECT, "source": "source", "subject": SUBJECT})
    assert _sweep(tmp_path, timetable, lectures, sent, spawned) == [] and not root.exists()
    monkeypatch.delitem(jokbo_solve.EDITIONS, "hand-1")
    with pytest.raises(ValueError):
        jokbo_solve.register_auto("감염과 면역")
    # 사람이 만들던 폴더(쓸기 표시 없음)
    (root / "explain").mkdir(parents=True)
    assert _sweep(tmp_path, timetable, lectures, sent, spawned) == [] and sent == [] and spawned == []


def test_해설_일꾼은_계약에_안_맞는_답을_두_번까지만_묻고_있는_해설은_안_덮는다(tmp_path, monkeypatch):
    monkeypatch.setattr("runner.deck.jokbo_dir", lambda runs, subject: next(
        p for p in (Path(runs) / "_materials" / subject).iterdir() if (p / "cut.json").is_file()))
    timetable, lectures = _setup(tmp_path)
    _sweep(tmp_path, timetable, lectures, [], [])
    root = tmp_path / "_materials" / SUBJECT / "jokbo-solve"
    s = jokbo_solve_explain.source_sets(root / "source")[0]
    first = s["items"][0]["pastExamItemId"]
    jokbo_solve.write_json(root / "explain" / f"{s['id']}.json", {first: {"text": "사람이 쓴 해설"}})
    calls = []

    def ask(prompt, images, label):
        rows = json.loads(prompt.split("## 문항\n", 1)[1].split("\n\n## 필기 글", 1)[0])
        calls.append([r["id"] for r in rows])
        return json.dumps({"items": [{"id": r["id"], "text": "해설", "choiceNotes": ["정답."], "caution": None,
                                      "basisKind": "notes", "basisPages": [1], "answerCheck": "agree",
                                      "proposedAnswers": [], "lecture": None} for r in rows]})   # 선지 노트가 1개뿐
    result = jokbo_solve_explain.work(tmp_path, SUBJECT, ask=ask, log=lambda *a, **k: None)
    assert len(calls) == jokbo_solve_explain.ATTEMPTS and all(first not in ids for ids in calls)
    assert result["accepted"] == 0 and result["gaveUp"] == 2 and result["explained"] == 1
    assert json.loads((root / "explain" / f"{s['id']}.json").read_text(encoding="utf-8"))[first]["text"] == "사람이 쓴 해설"
    assert not (root / "explain-auto" / jokbo_solve_explain.LOCK).exists()
    # 사용량 한도는 세지 않고 내려간다
    jokbo_solve.write_json(root / "explain-auto" / "state.json", {})

    def limited(prompt, images, label):
        raise RuntimeError("You've hit your usage limit. try again at 3:00 PM")
    result = jokbo_solve_explain.work(tmp_path, SUBJECT, ask=limited, log=lambda *a, **k: None)
    assert result["calls"] == 1 and result["gaveUp"] == 0 and "한도" in result["stopped"]


def test_변환기는_소수에서_잘린_뒷부분을_붙이고_발문에_붙은_선지를_나눈다():
    qs = [{"year": "2025", "no": "3", "stem": "교차비가", "pages": [1]},
          {"year": "2025", "no": "0", "stem": "69 이었다. 옳은 해석은?", "pages": [1], "options": ["① 가", "② 나"]},
          {"year": "2025", "no": "0", "stem": "표의 행", "pages": [1]},
          {"year": "2025", "no": "4", "stem": "①번 해설 줄", "pages": [1]}]
    kept, notes, artifacts, merged = jokbo_solve_source.clean_questions(qs)
    assert [q["stem"] for q in kept] == ["교차비가 0.69 이었다. 옳은 해석은?"] and kept[0]["options"] == ["① 가", "② 나"]
    assert len(notes) == 1 and len(artifacts) == 1 and len(merged) == 1
    assert jokbo_solve_source.split_inline_options("옳은 것은? ➀ 가 ➁ 나 ➂ 다") == ("옳은 것은?", ["가", "나", "다"])
    assert jokbo_solve_source.split_inline_options("값은 1.5 이다") == ("값은 1.5 이다", [])
