"""강의별 족보 풀이 자료 빌더(runner.jokbo_solve). 문항은 지어낸 것이다."""
import json
from pathlib import Path

import pytest

from runner import jokbo_solve as js
from studyez_contracts.jokbo import JokboSolveError, validate_lecture


def _w(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _item(iid, year, answers=(2,), **kw):
    return {"pastExamItemId": iid, "year": year, "number": 1, "stem": f"{iid} 발문",
            "choices": [f"{iid}-{c}" for c in "가나다라마"], "answer": answers[0] if answers else None,
            "answers": list(answers), "verification": "pending", **kw}


def _explain(n=5, **kw):
    return {"text": "해설", "choiceNotes": [f"선지{i}" for i in range(n)],
            "basis": {"kind": "notes", "pages": [3]}, "answerCheck": "agree", **kw}


@pytest.fixture
def env(tmp_path):
    amgi = tmp_path / "amgi"
    px = amgi / "data" / "pastexam"
    sets = [
        {"id": "pes_b_18", "ref": "18", "lectures": [18], "title": "헤모필루스",
         "groups": [{"professors": ["방예지"], "years": ["2025"], "from": 0, "count": 1},
                    {"professors": ["김동현"], "years": ["2022"], "from": 1, "count": 2}],
         "items": [_item("pe_2025_18_001", 2025), _item("pe_2022_18_002", 2022, answers=()),
                   _item("pe_2022_18_003", 2022, answerText="전원정답", answers=())]},
        {"id": "pes_b_25-26", "ref": "25-26", "lectures": [25, 26], "title": "묶음",
         "groups": [{"professors": ["김현제", "조남혁"], "years": ["2025"], "from": 0, "count": 2}],
         "items": [_item("pe_2025_25_001", 2025), _item("pe_2025_25_002", 2025)]},
        {"id": "pes_b_0a", "ref": "0a", "lectures": [], "title": "★ CBL 1. 세균감염",
         "groups": [{"professors": [], "years": ["2025"], "from": 0, "count": 1}],
         "items": [_item("pe_2025_0a_001", 2025)]},
    ]
    for s in sets:
        _w(px / f"{s['id']}.json", s)
    _w(px / "index.json", {"sets": [{"file": f"{s['id']}.json"} for s in sets]})
    _w(amgi / "data" / "lecture-map.json", {"lectures": []})
    figs = amgi / "webapp" / "public" / "pastexam-figures"
    _w(figs / "index.json", {"pe_2025_18_001": [{"file": "pe_2025_18_001.png", "w": 1, "h": 1}]})
    (figs / "pe_2025_18_001.png").write_bytes(b"png")
    tt = tmp_path / "tt.json"
    _w(tt, [
        {"id": "ev18", "date": "2026-11-09", "startTime": "09:00", "title": "감염과 면역 18",
         "details": "미생물학) 헤모필루스\n방예지", "professor": "방예지"},
        {"id": "ev25", "date": "2026-11-11", "startTime": "09:00", "title": "감염과 면역 25",
         "details": "파르보\n김현제", "professor": "김현제"},
        {"id": "ev26", "date": "2026-11-11", "startTime": "10:00", "title": "감염과 면역 26",
         "details": "피코르나\n조남혁", "professor": "조남혁"},
        {"id": "evc1", "date": "2026-11-09", "startTime": "14:00", "title": "감염과 면역 CBL 1",
         "details": "세균 감염", "professor": ""},
    ])
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "[261109_01]헤모필루스(방예지)_필기자v1.pdf").write_bytes(b"")
    root = tmp_path / "root"
    return amgi, root, tt, notes


def _lecture(root, event_id):
    return json.loads((root / js.EDITION / "lectures" / f"{event_id}.json").read_text(encoding="utf-8"))


def test_sections_same_professor_first_and_answers_untouched(env):
    amgi, root, tt, notes = env
    js.build(amgi, root, tt, notes)
    doc = _lecture(root, "ev18")
    validate_lecture(doc)
    assert doc["lecture"]["runId"] == "261109_01"
    assert doc["lecture"]["professorSource"] == "notes"
    assert [s["kind"] for s in doc["sections"]] == ["same", "other"]
    assert doc["sections"][0]["itemIds"] == ["pe_2025_18_001"]
    by_id = {it["id"]: it for it in doc["items"]}
    assert by_id["pe_2025_18_001"]["answers"] == [2]
    assert by_id["pe_2022_18_002"]["answerStatus"] == "missing"
    assert by_id["pe_2022_18_003"]["answerStatus"] == "all-correct"
    assert by_id["pe_2025_18_001"]["figures"][0]["file"] == "pe_2025_18_001.png"
    assert (root / js.EDITION / "figures" / "pe_2025_18_001.png").exists()


def test_explain_is_merged_and_survives_rebuild(env):
    amgi, root, tt, notes = env
    _w(root / "explain" / "pes_b_18.json", {
        "_meta": {"schema": "jokbo-explain/1"},
        "pe_2025_18_001": _explain(),
        "pe_2022_18_002": _explain(answerCheck="no-key", proposedAnswers=[3], caution="추정"),
    })
    js.build(amgi, root, tt, notes)
    js.build(amgi, root, tt, notes)
    by_id = {it["id"]: it for it in _lecture(root, "ev18")["items"]}
    assert by_id["pe_2025_18_001"]["explanation"]["source"] == "studyez"
    assert by_id["pe_2022_18_002"]["explanation"]["proposedAnswers"] == [3]
    assert by_id["pe_2022_18_002"]["answers"] == []  # 추정 답은 정답표가 되지 않는다
    assert (root / "explain" / "pes_b_18.json").exists()


def test_bad_explain_is_dropped_and_reported(env):
    amgi, root, tt, notes = env
    _w(root / "explain" / "pes_b_18.json", {"pe_2025_18_001": _explain(n=3)})
    summary = js.build(amgi, root, tt, notes)
    assert _lecture(root, "ev18")["items"][0]["explanation"] is None
    assert any("해설 무시" in p for p in summary["problems"])


def test_combined_set_split_by_assign(env):
    amgi, root, tt, notes = env
    js.build(amgi, root, tt, notes)
    assert len(_lecture(root, "ev25")["items"]) == 2 == len(_lecture(root, "ev26")["items"])
    _w(root / "assign" / "pes_b_25-26.json", {"pe_2025_25_001": "25", "pe_2025_25_002": ["25", "26"]})
    js.build(amgi, root, tt, notes)
    assert [it["id"] for it in _lecture(root, "ev25")["items"]] == ["pe_2025_25_001", "pe_2025_25_002"]
    assert [it["id"] for it in _lecture(root, "ev26")["items"]] == ["pe_2025_25_002"]
    # 공동 담당은 올해 교수와 한 명만 겹쳐도 같은 교수 구획이다
    assert _lecture(root, "ev26")["sections"][0]["kind"] == "same"


def test_cbl_attaches_by_title_with_unknown_professor(env):
    amgi, root, tt, notes = env
    summary = js.build(amgi, root, tt, notes)
    doc = _lecture(root, "evc1")
    assert doc["lecture"]["professorSource"] == "none"
    assert [s["kind"] for s in doc["sections"]] == ["unknown"]
    assert summary["unattachedSets"] == []


def test_check_reports_missing_and_unassigned(env):
    amgi, root, tt, _ = env
    r = js.check(amgi, root, "pes_b_25-26")
    assert r["missingExplain"] == ["pe_2025_25_001", "pe_2025_25_002"]
    assert r["unassigned"] == ["pe_2025_25_001", "pe_2025_25_002"]


def test_fixes_correct_answer_choices_figures_and_move(env):
    amgi, root, tt, notes = env
    _w(root / "fixes" / "pes_b_18.json", {
        "pe_2025_18_001": {"note": "답안지 오기", "evidence": "족보 p.1", "answers": [3],
                           "figures": [], "choices": ["가", "나", "다", "라"]},
        "pe_2022_18_003": {"note": "다른 강의 문항", "evidence": "족보 p.2", "moveTo": ["25"]},
        "pe_2022_18_002": {"note": "근거 없음"},  # evidence 없음 → 무시
    })
    summary = js.build(amgi, root, tt, notes)
    assert any("교정 무시 pe_2022_18_002" in p for p in summary["problems"])
    doc18 = _lecture(root, "ev18")
    validate_lecture(doc18)
    fixed = {it["id"]: it for it in doc18["items"]}["pe_2025_18_001"]
    assert fixed["answers"] == [3] and fixed["originalAnswers"] == [2]
    assert fixed["verification"] == "corrected" and fixed["correctionEvidence"] == "족보 p.1"
    assert fixed["choices"] == ["가", "나", "다", "라"] and fixed["figures"] == []
    assert "pe_2022_18_003" not in {it["id"] for it in doc18["items"]}
    moved = {it["id"]: it for it in _lecture(root, "ev25")["items"]}["pe_2022_18_003"]
    assert moved["movedFrom"] == "pes_b_18"
    # 옮겨 간 강의(25)의 세트에는 2022 구획이 없다 — 문항 자신의 교수(김동현)로 가른다(미상이 아니다)
    sec = next(x for x in _lecture(root, "ev25")["sections"] if "pe_2022_18_003" in x["itemIds"])
    assert sec["kind"] == "other" and sec["professors"] == ["김동현"]


def test_duplicates_merge_and_variants_group():
    def it(i, year, stem, choices, answers=(1,), status="key"):
        return {"id": i, "setId": "s", "yearLabel": year, "number": 1, "stem": stem, "choices": list(choices),
                "answers": list(answers), "answerStatus": status}
    base = ["가나다", "라마바", "사아자", "차카타", "파하"]
    entries = [
        (it("a25", "2025", "다음 중 옳은 것은?", base, (2,)), ["갑"]),
        (it("a23", "2023", "다음 중  옳은 것은 ?", list(reversed(base)), (4,)), ["을"]),  # 같은 문제, 선지 순서만 다름
        (it("a21", "2021", "다음 중 옳은 것은?", base[:4] + ["새 선지"], (2,)), ["을"]),   # 선지 하나만 바뀐 변형
        (it("b", "2022", "전혀 다른 발문이다", base), ["을"]),
    ]
    out, review = js.merge_duplicates(entries, ["을"])
    ids = [e[0]["id"] for e in out]
    assert ids == ["a25", "a21", "b"]
    merged = out[0][0]
    assert merged["years"] == ["2025", "2023"] and merged["mergedFrom"][0]["answers"] == [2]
    assert "keyConflict" not in merged
    assert out[0][1] == ["을"]  # 같은 교수가 낸 해가 있으면 같은 교수 구획
    assert merged["variantGroup"] == out[1][0]["variantGroup"]
    assert "variantGroup" not in out[2][0]
    # 사람이 「다른 문제」로 정하면 합치지 않는다
    out2, _ = js.merge_duplicates(entries, ["을"], {frozenset(("a25", "a23")): "distinct"})
    assert [e[0]["id"] for e in out2][:2] == ["a25", "a23"]


def test_duplicate_key_conflict_is_flagged():
    base = ["가나다", "라마바", "사아자", "차카타", "파하"]
    a = {"id": "x1", "setId": "s", "yearLabel": "2025", "number": 1, "stem": "같은 발문", "choices": base, "answers": [1], "answerStatus": "key"}
    b = {**a, "id": "x2", "yearLabel": "2023", "answers": [3]}
    out, review = js.merge_duplicates([(a, ["갑"]), (b, ["갑"])], ["갑"])
    assert out[0][0]["keyConflict"] is True and review[0]["kind"] == "key-conflict"


def test_second_edition_reads_its_own_source_and_keeps_first(env, tmp_path):
    """2차 판(2026-11-23): 원천은 root/source-2(amgi 꼴), 산출은 root/2026-2. 1차 산출물은 그대로."""
    amgi, root, tt, notes = env
    js.build(amgi, root, tt, notes)
    first = (root / "2026-1" / "lectures" / "ev18.json").read_bytes()
    src = js.edition_source(root, "2026-2", amgi)
    assert src == root / "source-2"
    assert js.edition_source(root, "2026-1", amgi) == amgi
    px = src / "data" / "pastexam"
    s = {"id": "pes_c_49", "ref": "49", "lectures": [49], "title": "면역약리학",
         "groups": [{"professors": ["이창한"], "years": ["2025"], "from": 0, "count": 1},
                    {"professors": ["예상규"], "years": ["2022"], "from": 1, "count": 1}],
         "items": [_item("pe_2025_49_018", 2025, answers=(3,)), _item("pe_2022_49_010", 2022, answers=(3,))]}
    _w(px / "pes_c_49.json", s)
    _w(px / "index.json", {"sets": [{"file": "pes_c_49.json"}]})
    _w(src / "data" / "lecture-map.json", {"lectures": []})
    _w(src / "webapp" / "public" / "pastexam-figures" / "index.json", {})
    tt2 = tmp_path / "tt2.json"
    _w(tt2, json.loads(tt.read_text(encoding="utf-8")) + [
        {"id": "ev49", "date": "2026-11-23", "startTime": "09:00", "title": "감염과 면역 49",
         "details": "면역약리학\n이창한", "professor": "이창한"}])
    summary = js.build(src, root, tt2, notes, "2026-2")
    assert summary["edition"] == "2026-2" and summary["block"] == "감염과 면역 2차"
    doc = json.loads((root / "2026-2" / "lectures" / "ev49.json").read_text(encoding="utf-8"))
    validate_lecture(doc)
    assert (doc["edition"], doc["block"]) == ("2026-2", "감염과 면역 2차")
    assert doc["lecture"]["runId"] == "261123_01" and doc["lecture"]["professorSource"] == "timetable"
    assert [s["kind"] for s in doc["sections"]] == ["same", "other"]
    assert (root / "2026-1" / "lectures" / "ev18.json").read_bytes() == first


def test_default_root_follows_sibling_worktree_to_main_repo(tmp_path, monkeypatch):
    main = tmp_path / "Study_EZ_Open"
    (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
    wt = tmp_path / "Study_EZ_wt"
    wt.mkdir()
    (wt / ".git").write_text(f"gitdir: {(main / '.git' / 'worktrees' / 'wt').as_posix()}\n", encoding="utf-8")
    monkeypatch.setattr(js, "REPO", wt)
    assert js.default_root() == main.resolve() / "runs" / "_materials" / js.SUBJECT / "jokbo-solve"


def test_keyed_edition_attaches_by_events_file(tmp_path):
    """생식·성장·발달 1(2026-12-01): 시간표 칸 제목이 강의 제목이라 원천의 events.json(run_id → 칸)으로 붙인다.
    한 세트를 두 칸에 붙이고 assign으로 가른다. 분반 칸(TBL)은 올해 교수 없음. 과목·블럭은 판의 것."""
    root = tmp_path / "root"
    src = js.edition_source(root, "repro-1", tmp_path / "amgi")
    assert src == root / "source"
    px = src / "data" / "pastexam"
    sets = [
        {"id": "rp-L11", "ref": "11", "lectures": ["261130_08", "261202_02"], "title": "유전양식",
         "groups": [{"professors": ["박찬욱", "고정민"], "years": ["2025"], "from": 0, "count": 2}],
         "items": [_item("rp_11_2025_1", 2025), _item("rp_11_2025_2", 2025)]},
        {"id": "rp-LTBL", "ref": "TBL", "lectures": ["261203_01"], "title": "가계도",
         "groups": [{"professors": [], "years": ["2023"], "from": 0, "count": 1}],
         "items": [_item("rp_TBL_2023_1", 2023)]},
    ]
    for s in sets:
        _w(px / f"{s['id']}.json", s)
    _w(px / "index.json", {"sets": [{"file": f"{s['id']}.json"} for s in sets]})
    _w(src / "data" / "lecture-map.json", {"lectures": []})
    _w(src / "webapp" / "public" / "pastexam-figures" / "index.json", {})
    _w(src / "data" / "events.json", {
        "261130_08": {"eventId": "evI", "title": "유전양식(I) 멘델성", "group": False, "also": ["evI2"]},
        "261202_02": {"eventId": "evII", "title": "유전양식(II) 비멘델성", "group": False},
        "261203_01": {"eventId": "evT", "title": "TBL 가계도", "group": True}})
    tt = tmp_path / "tt.json"
    _w(tt, [{"id": "evI", "date": "2026-11-30", "startTime": "16:00", "title": "유전질환의 유전양식(I)",
             "details": "멘델성 유전질환\n박찬욱", "professor": "박찬욱"},
            {"id": "evI2", "date": "2026-11-30", "startTime": "17:00", "title": "유전질환의 유전양식(I)",
             "details": "멘델성 유전질환\n박찬욱", "professor": "박찬욱"},
            {"id": "evII", "date": "2026-12-02", "startTime": "10:00", "title": "유전질환의 유전양식(II)",
             "details": "비멘델성 유전질환\n고정민", "professor": "고정민"},
            {"id": "evT", "date": "2026-12-03", "startTime": "09:00", "title": "TBL",
             "details": "고정민\n문장섭", "professor": "고정민 문장섭"}])
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "[261130_08] 유전질환의 유전양식(I) 멘델성 유전질환(박찬욱)_필기자v1.pdf").write_bytes(b"")
    _w(root / "assign" / "rp-L11.json", {"rp_11_2025_1": "261130_08", "rp_11_2025_2": "261202_02"})
    _w(root / "dup-decisions" / "rp-L11.json",
       [{"ids": ["rp_11_2025_1", "rp_11_2025_2"], "decision": "distinct", "note": "가계도가 다르다"}])
    summary = js.build(src, root, tt, notes, "repro-1")
    assert summary["subject"] == "생식성장발달 1" and summary["unattachedSets"] == []
    assert summary["problems"] == []
    out = root / "repro-1" / "lectures"
    one = json.loads((out / "evI.json").read_text(encoding="utf-8"))
    two = json.loads((out / "evII.json").read_text(encoding="utf-8"))
    tbl = json.loads((out / "evT.json").read_text(encoding="utf-8"))
    for doc in (one, two, tbl):
        validate_lecture(doc)
    assert one["subject"] == "생식성장발달 1" and one["block"] == "생식·성장·발달 1"
    assert one["lecture"]["title"] == "유전양식(I) 멘델성"
    # 파일명 제목의 「(I)」를 교수로 읽지 않는다
    assert (one["lecture"]["currentProfessors"], one["lecture"]["professorSource"]) == (["박찬욱"], "notes")
    assert (two["lecture"]["currentProfessors"], two["lecture"]["professorSource"]) == (["고정민"], "timetable")
    assert [it["id"] for it in one["items"]] == ["rp_11_2025_1"]
    assert [it["id"] for it in two["items"]] == ["rp_11_2025_2"]
    assert (tbl["lecture"]["professorSource"], [s["kind"] for s in tbl["sections"]]) == ("none", ["unknown"])
    # 2시간째 칸(also)에는 같은 문서를 그 칸 id로 둔다. 문항 id가 같아 기록을 함께 쓴다.
    hour2 = json.loads((out / "evI2.json").read_text(encoding="utf-8"))
    validate_lecture(hour2)
    assert (hour2["lecture"]["eventId"], hour2["lecture"]["runId"], hour2["lecture"]["alsoOf"]) == ("evI2", "261130_09", "evI")
    assert hour2["items"] == one["items"] and hour2["sections"] == one["sections"]
    rows = {l["eventId"]: l for l in summary["lectures"]}
    assert rows["evI2"]["file"] == "lectures/evI2.json" and rows["evI2"]["items"] == rows["evI"]["items"]


def test_note_professor_skips_title_parentheses():
    assert js._note_professor_text("[261130_08] 유전양식(I) 멘델성(박찬욱)_필기자v1.pdf", "I") == "박찬욱"
    assert js._note_professor_text("[261109_01]헤모필루스(방예지)_필기자v1.pdf", "방예지") == "방예지"
    assert js._note_professor_text("[261109_02]공동(김현제, 조남혁)_필기자.pdf", "김현제, 조남혁") == "김현제, 조남혁"
    assert js._note_professor_text("[261109_03] 무명(TBA)_필기자.pdf", "TBA") == "TBA"


def test_research_edition_reads_its_own_subject_folder(tmp_path):
    assert js.edition_subject("research-1") == "의학연구 1"
    assert js.EDITIONS["research-1"]["block"] == "의학연구 1"
    assert js.edition_source(tmp_path, "research-1", tmp_path / "amgi") == tmp_path / "source"
    assert js.edition_notes("research-1").parts[-3:] == ("의학연구 1", "필기", "2026")


def _research_build_source():
    import importlib.util
    path = Path(js.__file__).resolve().parents[1] / "docs/changes/2026-12-07-research-jokbo-solve/build_source.py"
    spec = importlib.util.spec_from_file_location("research_build_source", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_research_source_rejoins_decimal_split_and_drops_appraisal_essays():
    mod = _research_build_source()
    seen = {}

    def clean(questions, norm):
        seen["q"] = questions
        return questions, [], [], []

    questions = [
        {"year": "2022", "no": "10", "stem": "… (OR: 0.16, 95% CI:", "options": [], "pages": [9]},
        {"year": "2022", "no": "0", "stem": "11-0.24 for men). 1) 사례군 연구 2) 단면연구 3) 코호트 연구", "options": [], "pages": [10]},
        {"year": "2019", "no": "19", "stem": "논문을 읽고 다음 물음에 답하는 문제입니다. (논문은 …)", "options": [], "pages": [12]},
        {"year": "2022", "no": "11", "stem": "다음 문항", "options": ["① 가", "② 나"], "pages": [10]},
    ]
    out, _, artifacts, _ = mod.repaired(clean)(questions, lambda s: s)
    assert [q["no"] for q in out] == ["10", "11"]
    assert out[0]["stem"].endswith("95% CI: 0.11-0.24 for men). 1) 사례군 연구 2) 단면연구 3) 코호트 연구")
    assert out[0]["pages"] == [9, 10]
    assert [q["no"] for q in artifacts] == ["19"]
    assert questions[0]["stem"] == "… (OR: 0.16, 95% CI:"      # 입력은 그대로


def test_research_source_reads_old_circled_marks():
    mod = _research_build_source()
    assert "➀ 개조 ➁ 변조 ➂ 위조".translate(mod.DINGBATS) == "① 개조 ② 변조 ③ 위조"


def test_subjective_answer_text_is_carried_not_called_out_of_range():
    """주관식(서술·계산)의 답안지 답은 answerText로 싣고 「선지 범위 밖」 메모를 달지 않는다(2026-12-08)."""
    problems: list[str] = []
    e = {"pastExamItemId": "x_2023_1", "year": 2023, "number": 1, "stem": "교차비를 계산하시오.",
         "choices": [], "answers": [], "answerText": "1/24", "verification": "pending"}
    item = js.convert_item(e, "s", {}, {}, problems)
    assert item["answerStatus"] == "missing" and item["answers"] == []
    assert item["answerText"] == "1/24"
    assert "answerNote" not in item and problems == []
    # 선지가 있는데 답이 글뿐이면 예전처럼 채점 제외 메모를 남긴다.
    e2 = {**e, "pastExamItemId": "x_2023_2", "choices": ["가", "나"], "answerText": "다"}
    item2 = js.convert_item(e2, "s", {}, {}, problems)
    assert "answerText" not in item2 and "선지 범위 밖" in item2["answerNote"]


def test_stem_replace_tolerates_line_breaks_from_recut(tmp_path):
    """절단기가 보기 줄 앞 줄바꿈을 남긴 뒤(2026-12-09) 다시 자른 판에도 공백으로 적은 교정이 걸린다."""
    e = {"pastExamItemId": "x", "stem": "틀린 것은?\n가. 연구윤리 회의\n나. 실험 중단"}
    problems: list[str] = []
    fixed, _, _ = js.apply_fix(e, {"note": "오타", "evidence": "족보 p.1", "stemReplace": [["회의 나. 실험", "회의 나. 실험(교정)"]]},
                               {}, {}, tmp_path, problems)
    assert problems == []
    assert fixed["stem"] == "틀린 것은?\n가. 연구윤리 회의 나. 실험(교정) 중단"
    missing: list[str] = []
    js.apply_fix(e, {"note": "n", "evidence": "e", "stemReplace": [["없는 글", "x"]]}, {}, {}, tmp_path, missing)
    assert missing and "교정 글자 없음" in missing[0]
    glued = {"pastExamItemId": "y", "stem": "가장 적절한 연구설계를 고르시오. Background: Few"}
    ok: list[str] = []
    fixed, _, _ = js.apply_fix(glued, {"note": "n", "evidence": "e",
                                       "stemReplace": [["고르시 오. Background", "고르시오.\nBackground"]]},
                               {}, {}, tmp_path, ok)
    assert ok == [] and fixed["stem"] == "가장 적절한 연구설계를 고르시오.\nBackground: Few"
