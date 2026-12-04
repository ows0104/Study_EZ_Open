"""선지(주관식 「선지 보기」·객관식 모드 공용, `root-mcq/2`): 출처 넷·표기 단서 검사·마지막 의학 검토·오답 풀 회전(모델은 가짜).

v1(`root-mcq/1`) 계약 함수는 이미 올라간 v1 asset을 읽기 위해 남아 있어 그 검사도 둔다.
"""
import json

import pytest

from quizbank import jokbo_pool, root_mcq
from studyez_contracts.roots import mcq as contract


def _q(qid, fmt="basic", answer="몸니", units=None, question=None, **extra):
    return {"question_id": qid, "format": fmt, "question": question or f"{qid} 매개체는?", "answer": answer,
            "answer_units": units if units is not None else [answer], "explanation": "해설", "options": [],
            "correct_option_ids": [], "source_refs": [], "sequence_items": [], "correct_order": [], **extra}


def _document():
    return {"revision": "rev-1", "title": "리케치아", "bank_snapshot": {"questions": [
        _q("B1", answer="Fe2+"),
        _q("L1", "list", "몸니, 벼룩", ["몸니", "벼룩"]),
        _q("C1", "cloze", "a", ["Fe2+", "산화"], question="{{c1}} 이온이 {{c2}}된다"),
        _q("C2", "cloze", "Fe2+", ["Fe2+"], question="{Fe2+} 이온"),
        _q("S1", "sequence", "", [], sequence_items=["흡착", "침입", "복제"], correct_order=["흡착", "침입", "복제"]),
        _q("O1", "ox", "O", ["O"]),
        {**_q("M1", "mcq", "A"), "options": [{"id": "A", "text": "x"}, {"id": "B", "text": "y"}], "correct_option_ids": ["A"]},
    ]}}


NO_JOKBO = {k: "" for k in contract.JOKBO_KEYS}


def _w(text="", parts=(), source="made", basis="Fe2+→Fe3+", jokbo=None):
    return {"text": text, "parts": list(parts), "source": source, "basis": basis, "why_tempting": "헷갈림",
            "why_wrong": "틀림", "jokbo": jokbo or NO_JOKBO}


def _good(qid):
    return {
        "B1": [_w("Fe3+"), _w("Cu2+", source="block", basis="Wilson"), _w("Zn2+", source="lecture", basis="다른 균"),
               _w("Mg2+"), _w("Ca2+"), _w("Mn2+", source="jokbo", basis="2022 족보 45번 ②",
                                           jokbo={**NO_JOKBO, "year": "2022", "number": "45", "professor": "김"})],
        "L1": [_w("털진드기", source="block", basis="쯔쯔가무시"), _w("모기", source="block", basis="말라리아"), _w("참진드기")],
        "C1": [{**_w("Fe3+"), "group": 0}, {**_w("Cu2+"), "group": 0}, {**_w("환원"), "group": 1}, {**_w("가수분해"), "group": 1}],
        "C2": [_w("Fe3+"), _w("Cu2+"), _w("Zn2+")],
        "S1": [_w(parts=["침입", "흡착", "복제"]), _w(parts=["흡착", "복제", "침입"])],
    }[qid]


def _fake(write, review=None, seen=None):
    def call(prompt, schema, work, model, label):
        rows = json.loads((work / "input.json").read_text(encoding="utf-8"))
        if "reviews" in schema["properties"]:
            text = json.dumps(rows, ensure_ascii=False)
            for hidden in ("basis", "why_wrong", "why_tempting", "source", "jokbo"):
                assert hidden not in text   # 쓴 쪽의 출처·근거·이유는 검토자에게 주지 않는다
            qs = rows["questions"]
            return (review(qs) if review else {"reviews": [{"question_id": q["question_id"], "invalid": []} for q in qs]}), {}
        if seen is not None:
            seen.append(rows)
        return write(rows), {"seconds": 1.0}
    return call


def _all_good(rows):
    return {"proposals": [{"question_id": q["question_id"], "wrong": _good(q["question_id"]), "skip_reason": ""}
                          for q in rows["questions"]]}


# ── 대상·정답 선지 ──────────────────────────────────────────────────────────

def test_형식별_대상과_정답_선지_cloze는_게시본의_중괄호_빈칸도_센다():
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    assert [qid for qid, q in doc.items() if contract.eligible(q)] == ["B1", "L1", "C1", "C2", "S1"]
    assert contract.blank_count(doc["C2"]) == 1   # 게시된 판의 `{답}` 꼴(2026-11-14 전에는 0으로 세어 cloze가 모두 빠졌다)
    assert contract.blank_count(_q("X", "cloze", question="{HSV-1} 와 {HSV-2}")) == 2
    assert contract.correct_texts(doc["C1"]) == ["Fe2+ / 산화"]
    assert contract.correct_texts(doc["S1"]) == ["흡착 → 침입 → 복제"]


@pytest.mark.parametrize("fmt", ["ox", "mcq"])
def test_자체_선지_형식은_대상이_아니다(fmt):
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    assert not contract.eligible(doc["O1" if fmt == "ox" else "M1"])


# ── 표기 단서(사용자 「4는 문체가 다른 경우 … 영어 vs 한국어」, 「1 적용」) ──────────────

def test_정답과_언어가_다른_오답은_뺀다():
    q = _q("Q", "list", "a", ["Necrotizing bronchitis", "Interstitial pneumonia"])
    assert contract.cue_errors(contract.correct_texts(q), "간질 보존을 동반한 기관지 점액 과다") == ["표기 언어가 정답과 다름"]
    assert contract.cue_errors(contract.correct_texts(q), "Diffuse alveolar damage") == []
    # 한국어 문장 속 영어 용어 하나, 짧은 한국어+약어는 언어가 다른 것이 아니다.
    assert contract.cue_errors(contract.correct_texts(_q("K", answer="바이러스 변이가 많다")), "핵 내 cccDNA가 남는다") == []
    assert contract.cue_errors(contract.correct_texts(_q("T", answer="TSST-1 독소")), "혈중으로 퍼진 균 자체") == []


def test_정답이_한글_영문_병기면_오답도_병기해야_한다():
    q = _q("Q", answer="폐렴사슬알균(S. pneumoniae)")
    assert contract.cue_errors(contract.correct_texts(q), "S. dysgalactiae") == ["표기 방식이 정답과 다름(정답은 한글·영문 병기)"]
    assert contract.cue_errors(contract.correct_texts(q), "고름사슬알균(S. pyogenes)") == []
    # 한글 용어에 라틴 글자가 섞여도 병기다(2026-12-03: 「X-연관열성유전(XR)」을 병기가 아니라고 보아 뺐다)
    q = _q("G", answer="상염색체 우성(AD)")
    assert contract.cue_errors(contract.correct_texts(q), "X-연관열성유전(XR)") == []
    assert contract.cue_errors(contract.correct_texts(q), "미토콘드리아 유전") == ["표기 방식이 정답과 다름(정답은 한글·영문 병기)"]
    q = _q("V", answer="Folic acid(엽산)")
    assert contract.cue_errors(contract.correct_texts(q), "Vitamin E(비타민 E)") == []          # 괄호 안에 라틴 글자가 섞여도 병기다
    assert contract.cue_errors(contract.correct_texts(q), "Tetralogy of Fallot(TOF, 팔로사징)") == []
    assert contract.cue_errors(contract.correct_texts(q), "Vitamin E") == ["표기 방식이 정답과 다름(정답은 한글·영문 병기)"]
    # 식의 괄호·문장 가운데의 괄호는 병기가 아니다
    q = _q("F", answer="가족 내 발생 / (가족 내 발생 + de novo 발생)")
    assert contract.cue_errors(contract.correct_texts(q), "가족 내 발생 / de novo 발생") == []
    q = _q("M", answer="산모의 aneuploidy(이수성) 또는 질환")
    assert contract.cue_errors(contract.correct_texts(q), "산모 혈청의 AFP 농도 상승") == []


def test_길이와_단정_표현_단서():
    q = _q("Q", answer="숙주세포에 대사적으로 의존한다")
    assert "길이가 정답과 크게 다름" in contract.cue_errors(contract.correct_texts(q), "독립")
    assert contract.cue_errors(contract.correct_texts(_q("S", answer="EBV")), "Cytomegalovirus") == []   # 짧은 정답은 길이를 보지 않는다
    assert contract.cue_errors(contract.correct_texts(q), "숙주세포 없이 항상 독립적으로 증식한다") == ["오답에만 단정 표현"]
    assert contract.cue_errors(contract.correct_texts(_q("B", answer="항상 숙주세포에 의존한다")), "항상 숙주세포 밖에서 증식한다") == []
    assert contract.cue_errors(contract.correct_texts(_q("A", answer="미호기성 세균")), "절대혐기성 세균") == []   # 용어 속 「절대」는 단정 표현이 아니다


# ── 오답 줄 검사·칸 ─────────────────────────────────────────────────────────

def test_출처·이유·족보_연도번호가_없으면_거절():
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    assert contract.row_errors(doc["B1"], {**_w("Fe3+"), "source": "other"})
    assert contract.row_errors(doc["B1"], {**_w("Fe3+"), "why_tempting": ""})
    assert contract.row_errors(doc["B1"], _w("Fe3+", source="jokbo"))   # 연도·번호 없음
    assert contract.row_errors(doc["S1"], _w(parts=["흡착", "침입", "X"]))
    assert contract.row_errors(doc["C1"], _w(parts=["Fe3+"]))
    assert contract.row_errors(doc["B1"], _w("Fe2+")) == ["정답과 같은 오답"]


def test_괜찮은_오답이_2개_미만이면_칸을_만들지_않고_ID로는_정답을_알_수_없다():
    """사용자 2026-11-14 「해도 0개이거나 1개이면 그냥 선택지가 안 보이게 해줘」."""
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    with pytest.raises(ValueError, match="최소 2개"):
        contract.entry_v2(doc["B1"], [_w("Fe3+"), _w("Fe3+"), _w("x", source="other")])   # 중복·결함을 빼면 1개
    entry = contract.entry_v2(doc["B1"], [_w("Fe3+"), _w("Cu2+")])
    assert contract.entry_errors_v2(doc["B1"], entry) == []
    assert contract.entry_errors_v2(doc["B1"], {**entry, "wrong": entry["wrong"][:1]}) == ["오답 부족"]
    picked = contract.select(doc["B1"], entry, "seed")
    assert len(picked["choices"]) == 3 and all(c["id"].startswith("k") and len(c["id"]) == 9 for c in picked["choices"])
    # 묶음 문항은 한 묶음이라도 2개 미만이면 문항 전체가 선지 없이 나간다.
    with pytest.raises(ValueError, match="빈칸 2"):
        contract.entry_v2(doc["C1"], [{**_w("Fe3+"), "group": 0}, {**_w("Cu2+"), "group": 0}, {**_w("환원"), "group": 1}])


# ── 회전(사용자 「5 4-5개 정도 … 괜찮은 오답이 나오는 만큼」) ─────────────────────

def test_같은_씨앗이면_같은_선지_다른_씨앗이면_다른_조합_정답은_늘_전부():
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    entry = contract.entry_v2(doc["B1"], _good("B1"))
    assert len(entry["wrong"]) == 6
    first = contract.select(doc["B1"], entry, "u1|B1|2026-11-14")
    assert first == contract.select(doc["B1"], entry, "u1|B1|2026-11-14")
    assert len(first["choices"]) == 1 + contract.SHOW["basic"]
    combos = {frozenset(c["id"] for c in contract.select(doc["B1"], entry, f"u1|B1|day{d}")["choices"]) for d in range(20)}
    assert len(combos) > 1
    correct = contract.choice_id("B1", "Fe2+")
    assert all(correct in combo for combo in combos)
    assert set(first["notes"]) == {c["id"] for c in first["choices"]} - {correct}
    jokbo = next(w for w in entry["wrong"] if w["source"] == "jokbo")
    assert contract.source_label(jokbo) == "2022 족보 45번"


def test_list는_정답_단위_전부와_오답_4개까지():
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    entry = contract.entry_v2(doc["L1"], _good("L1"))
    picked = contract.select(doc["L1"], entry, "s")
    assert len(picked["correct_ids"]) == 2 and len(picked["choices"]) == 5


# ── 생성기 ──────────────────────────────────────────────────────────────────

def test_모두_통과하면_전부_싣고_v2로_검증된다(tmp_path):
    document, seen = _document(), []
    context = {"block": "감염과 면역", "lectures": [{"title": "포도알균", "facts": ["coagulase"]}]}
    asset = root_mcq.build(document, tmp_path, "261110_03", context=context, call=_fake(_all_good, seen=seen))
    assert asset["schema"] == "root-mcq/2"
    assert sorted(asset["questions"]) == ["B1", "C1", "C2", "L1", "S1"]
    assert asset["counts"]["written"] == 5 and asset["skipped"] == {}
    assert asset["counts"]["sources"]["jokbo"] == 1
    assert seen[0]["block_pool"] == context["lectures"]
    contract.validate_v2(json.loads((tmp_path / "mcq.json").read_text(encoding="utf-8")), document)


def test_표기_단서로_빠진_오답은_기록되고_남은_오답이_없으면_이유를_주고_다시_쓴다(tmp_path):
    document, seen = _document(), []

    def write(rows):
        second = len(seen) > 1
        out = []
        for q in rows["questions"]:
            wrong = _good(q["question_id"])
            if q["question_id"] == "L1" and not second:
                wrong = [_w("Mosquito"), _w("Flea")]   # 정답은 한국어인데 영어 → 모두 빠진다
            out.append({"question_id": q["question_id"], "wrong": wrong, "skip_reason": ""})
        return {"proposals": out}

    asset = root_mcq.build(document, tmp_path, "r", call=_fake(write, seen=seen))
    assert [q["question_id"] for q in seen[1]["questions"]] == ["L1"]
    assert {r["reason"] for r in seen[1]["questions"][0]["previous_rejected"]} == {"표기 언어가 정답과 다름"}
    assert "L1" in asset["questions"] and asset["counts"]["removedByStyle"] == 2


def test_검토가_전부_뺀_문항만_다시_쓰고_일부만_뺀_문항은_남은_오답으로_싣는다(tmp_path):
    document, seen = _document(), []

    def review(qs):
        first = len(seen) == 1
        return {"reviews": [{"question_id": q["question_id"], "invalid": (
            [{"text": t, "reason": "정답일 수 있음"} for t in q["wrong"]] if first and q["question_id"] == "C2"
            else [{"text": "Fe3+", "reason": "불확실"}] if q["question_id"] == "B1" else [])} for q in qs]}

    asset = root_mcq.build(document, tmp_path, "r", call=_fake(_all_good, review, seen))
    assert [q["question_id"] for q in seen[1]["questions"]] == ["C2"]
    assert "Fe3+" not in [w["text"] for w in asset["questions"]["B1"]["wrong"]] and len(asset["questions"]["B1"]["wrong"]) == 5


def test_실패한_묶음은_빠지고_나머지는_싣는다(tmp_path):
    def write(rows):
        raise RuntimeError("끊김")
    asset = root_mcq.build(_document(), tmp_path, "r", call=_fake(write), rounds=1)
    assert asset["questions"] == {} and asset["counts"]["failedBatches"] == 1


def test_족보는_직접_연결_이_강의_다른_강의_순으로_입력에_들어간다():
    item = {"year": "2022", "professor": "김", "number": "45", "answer": "②", "stem": "Fe2+ 이온 매개체는?",
            "options": [{"mark": "①", "text": "Fe3+"}, {"mark": "②", "text": "Fe2+"}]}
    other = {"run_id": "261113_01", "title": "헤르페스", "items": [{**item, "number": "7", "stem": "Fe2+ 매개체는 무엇인가"}]}
    context = {"jokbo": [item], "other_jokbo": [other], "links": {"B1": [("2022", "45")]}}
    document = _document()
    data = root_mcq.batch_input(document, document["bank_snapshot"]["questions"][:1], context, {})
    q = data["questions"][0]
    assert q["linked_jokbo"][0]["number"] == "45" and q["linked_jokbo"][0]["options"] == ["① Fe3+", "② Fe2+"]
    assert q["other_jokbo"][0]["run_id"] == "261113_01" and data["jokbo"][0]["year"] == "2022"


def test_근거_asset의_족보_연결을_연도_번호로_읽는다():
    evidence = {"jokboPages": {"questions": {"H060": {"locators": {"physical PDF p.5": [
        {"year": "2022", "number": "45", "page": 5}, {"year": "2022", "number": "45", "page": 6}]}}}}}
    assert root_mcq.jokbo_links(evidence) == {"H060": [("2022", "45")]}


def test_족보_쪽_글에서_머리_정답_발문_보기를_읽는다():
    text = ("감염과 면역 | 헤르페스바이러스과\n2022 | 김동현 | 45번\n참고 기출 | 원본 p.39\n정답: 원본 표기 기준 | 우선순위: 올해\n5\n정답 2\n"
            "45. 병원체에 감염된 환자의 혈액에서 Atypical lymphocyte 가 관찰되는 병원체는? \n"
            "① Cytomegalovirus \n② Epstein-Barr virus \n③ Varicella-zoster virus")
    item = jokbo_pool.page_item(text)
    assert (item["year"], item["professor"], item["number"], item["answer"]) == ("2022", "김동현", "45", "②")
    assert item["stem"].startswith("병원체에 감염된") and [o["text"] for o in item["options"]] == [
        "Cytomegalovirus", "Epstein-Barr virus", "Varicella-zoster virus"]
    assert jokbo_pool.page_item("머리 없는 쪽") is None


# ── v1(이미 올라간 asset 읽기) ────────────────────────────────────────────────

def _w1(text="", parts=(), kind="subtle"):
    return {"text": text, "parts": list(parts), "kind": kind, "basis": "b", "why_wrong": "틀림"}


def test_v1_칸은_그대로_읽힌다():
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    entry = contract.entry(doc["B1"], [_w1("Fe3+"), _w1("Cu2+", kind="block"), _w1("Zn2+")])
    asset = {"schema": contract.SCHEMA, "revision": "rev-1", "questions": {"B1": entry}, "skipped": {}}
    assert contract.attachable(asset, "rev-1", doc["B1"]) is not None
    assert contract.attachable(asset, "rev-2", doc["B1"]) is None
    assert contract.attachable(asset, "rev-1", {**doc["B1"], "question": "바뀜"}) is None
    assert contract.attachable_v2(asset, "rev-1", doc["B1"]) is None


# ── 나눠 묻는 문항(사용자 「묻는 게 여러개이면 선지를 나눠서 제시」) ──

def _bal():
    return _q("G1", "list", "일반적 기준: 10^3~10^4 CFU/mL; 서울대병원: 10^3 CFU/mL",
              ["일반적 기준: 10^3~10^4 CFU/mL", "서울대병원: 10^3 CFU/mL"],
              question="급성 세균성 폐렴의 BAL 정량 배양 판독에 제시된 일반적 농도 범위와 서울대병원의 기준은?")


def _gw(group, text, source="made"):
    return {**_w(text, source=source), "group": group}


def test_항목별_정답이면_묶음으로_나누고_빈칸_여럿도_빈칸마다_나눈다():
    assert contract.groups(_bal()) == [{"label": "일반적 기준", "correct": "10^3~10^4 CFU/mL"},
                                       {"label": "서울대병원", "correct": "10^3 CFU/mL"}]
    doc = {q["question_id"]: q for q in _document()["bank_snapshot"]["questions"]}
    assert [g["label"] for g in contract.groups(doc["C1"])] == ["빈칸 1", "빈칸 2"]
    assert contract.groups(doc["L1"]) is None and contract.groups(doc["C2"]) is None   # 같은 종류 나열·빈칸 하나는 한 묶음
    assert contract.groups(_q("X", "list", "a", ["감염: x", "감염: y"])) is None          # 항목 이름이 겹치면 나누지 않는다


def _tb():
    return _q("TB", "cloze", "", ["첫 2개월: isoniazid, rifampicin, pyrazinamide, ethambutol", "다음 4개월: isoniazid, rifampicin"],
              question="약제감수성 결핵의 기본 6개월 치료에서 각 시기의 약제를 채우시오.\n\n| 시기 | 약제 구성 |\n|---|---|\n"
                       "| 첫 2개월 | {첫 2개월: isoniazid, rifampicin, pyrazinamide, ethambutol} |\n"
                       "| 다음 4개월 | {다음 4개월: isoniazid, rifampicin} |")


def test_빈칸_정답의_항목_머리가_발문에_있으면_선지에는_값만_보인다():
    # 2026-11-16 사용자 「답인 보기에만 앞에 저게 붙어있어」 — 정답 선지에만 「첫 2개월:」이 붙어 답이 티 났다.
    q = _tb()
    assert contract.groups(q) == [{"label": "빈칸 1", "correct": "isoniazid, rifampicin, pyrazinamide, ethambutol"},
                                  {"label": "빈칸 2", "correct": "isoniazid, rifampicin"}]
    entry = contract.entry_v2(q, [_gw(0, "isoniazid, rifampicin"), _gw(0, "isoniazid, rifapentine, moxifloxacin, pyrazinamide"),
                                  _gw(1, "isoniazid, rifampicin, pyrazinamide, ethambutol"), _gw(1, "isoniazid, rifapentine, moxifloxacin")])
    picked = contract.select(q, entry, "s")
    assert not any(":" in c["text"] for c in picked["choices"])
    # 머리가 발문에 없거나·글자가 없거나(비율)·일부만 머리가 있으면 원문 그대로 둔다.
    assert contract.groups(_q("X", "cloze", "", ["가: x", "나: y"], question="{가: x} 와 {나: y}"))[0]["correct"] == "가: x"
    ratio = _q("R", "cloze", "", ["1:1", "2:1"], question="비율 1 은 {1:1}, 비율 2 는 {2:1}")
    assert [g["correct"] for g in contract.groups(ratio)] == ["1:1", "2:1"]
    half = _q("H", "cloze", "", ["첫 2개월: a", "b"], question="첫 2개월 {첫 2개월: a} 다음 {b}")
    assert [g["correct"] for g in contract.groups(half)] == ["첫 2개월: a", "b"]
    # 이름 안의 쌍점(혈청형 O157:H7)은 발문에 있는 가장 긴 머리까지 뗀다 — 「H7: …」이 남으면 그것이 또 단서다.
    sero = _q("E", "cloze", "", ["E. coli O157:H7: 혈청형", "EHEC: 병원형"],
              question="| 표기 | 축 |\n|---|---|\n| E. coli O157:H7 | {혈청형} |\n| EHEC | {병원형} |")
    assert [g["correct"] for g in contract.groups(sero)] == ["혈청형", "병원형"]


def test_묶음_문항은_오답마다_묶음이_필요하고_묶음_정답과_견준다():
    q = _bal()
    assert contract.row_errors(q, _w("10^5 CFU/mL")) == ["나눠 묻는 문항은 오답마다 묶음 번호(group) 필요"]
    assert contract.row_errors(q, _gw(1, "10^3 CFU/mL")) == ["정답과 같은 오답"]
    assert contract.row_errors(q, _gw(0, "10^3 CFU/mL")) == []   # 다른 묶음의 정답은 좋은 오답이다
    entry = contract.entry_v2(q, [_gw(0, "10^1~10^2 CFU/mL"), _gw(0, "10^5~10^6 CFU/mL"), _gw(1, "10^5 CFU/mL"), _gw(1, "10^2 CFU/mL")])
    assert contract.entry_errors_v2(q, entry) == []
    picked = contract.select(q, entry, "s")
    assert [g["label"] for g in picked["groups"]] == ["일반적 기준", "서울대병원"]
    assert [len(g["ids"]) for g in picked["groups"]] == [3, 3] and len(picked["correct_ids"]) == 2
    first = {c["id"]: c["text"] for c in picked["choices"] if c["id"] in picked["groups"][0]["ids"]}
    assert "10^3~10^4 CFU/mL" in first.values() and "10^5 CFU/mL" not in first.values()
    assert [c["id"] for c in picked["choices"]] == picked["groups"][0]["ids"] + picked["groups"][1]["ids"]


def test_생성기는_묶음을_입력에_주고_검토에는_묶음_이름을_붙인다(tmp_path):
    document = {"revision": "rev-g", "title": "폐렴", "bank_snapshot": {"questions": [_bal()]}}
    seen, reviewed = [], []

    def write(rows):
        assert rows["questions"][0]["groups"][1] == {"group": 1, "label": "서울대병원", "correct": "10^3 CFU/mL"}
        return {"proposals": [{"question_id": "G1", "skip_reason": "", "wrong": [
            _gw(0, "10^1~10^2 CFU/mL"), _gw(0, "10^5~10^6 CFU/mL"), _gw(1, "10^5 CFU/mL"), _gw(1, "10^2 CFU/mL"), _gw(1, "10^4 CFU/mL")]}]}

    def review(qs):
        reviewed.append(qs[0])
        return {"reviews": [{"question_id": "G1", "invalid": [{"text": "[서울대병원] 10^2 CFU/mL", "reason": "불확실"}]}]}

    asset = root_mcq.build(document, tmp_path, "r", call=_fake(write, review, seen))
    assert reviewed[0]["correct"] == ["[일반적 기준] 10^3~10^4 CFU/mL", "[서울대병원] 10^3 CFU/mL"]
    assert [(w["group"], w["text"]) for w in asset["questions"]["G1"]["wrong"]] == [
        (0, "10^1~10^2 CFU/mL"), (0, "10^5~10^6 CFU/mL"), (1, "10^5 CFU/mL"), (1, "10^4 CFU/mL")]
    contract.validate_v2(asset, document)


def test_한_회차에_1개만_통과하면_다음_회차에_그것을_주고_더_받아_합친다(tmp_path):
    document, seen = _document(), []

    def write(rows):
        second = len(seen) > 1
        out = []
        for q in rows["questions"]:
            wrong = _good(q["question_id"])
            if q["question_id"] == "C2":
                wrong = [_w("Cu2+")] if second else [_w("Fe3+")]
            out.append({"question_id": q["question_id"], "wrong": wrong, "skip_reason": ""})
        return {"proposals": out}

    asset = root_mcq.build(document, tmp_path, "r", call=_fake(write, seen=seen))
    assert [q["question_id"] for q in seen[1]["questions"]] == ["C2"]
    assert seen[1]["questions"][0]["previous_kept"] == ["Fe3+"]
    assert [w["text"] for w in asset["questions"]["C2"]["wrong"]] == ["Fe3+", "Cu2+"]


def test_두_회차_뒤에도_1개면_선지_없이_둔다(tmp_path):
    def write(rows):
        return {"proposals": [{"question_id": q["question_id"], "skip_reason": "",
                               "wrong": [_w("Fe3+")] if q["question_id"] == "C2" else _good(q["question_id"])} for q in rows["questions"]]}

    asset = root_mcq.build(_document(), tmp_path, "r", call=_fake(write))
    assert "C2" not in asset["questions"] and "최소 2개" in asset["skipped"]["C2"]


# ── 사진 문항·강의 맥락(2026-11-14 mcq-images-lenient) ─────────────────────────

def test_사진_문항은_그림을_작업_폴더에_쓰고_작성과_검토_호출에_첨부한다(tmp_path):
    import base64
    import hashlib
    png = b"\x89PNG\r\n\x1a\nfake-image"
    document = _document()
    document["bank_snapshot"]["questions"][0]["stimuli"] = [{"png_base64": base64.b64encode(png).decode()}]
    calls = []

    def call(prompt, schema, work, model, label, images=None):
        rows = json.loads((work / "input.json").read_text(encoding="utf-8"))
        calls.append(("review" if "reviews" in schema["properties"] else "write", rows, images))
        if "reviews" in schema["properties"]:
            return {"reviews": [{"question_id": q["question_id"], "invalid": []} for q in rows["questions"]]}, {}
        return _all_good(rows), {}

    root_mcq.build(document, tmp_path, "r", call=call, rounds=1)
    name = f"images/B1-1-{hashlib.sha256(png).hexdigest()[:12]}.png"
    for stage, rows, images in calls:
        by_id = {q["question_id"]: q for q in rows["questions"]}
        assert by_id["B1"]["images"] == [name], stage
        assert all("images" not in q for qid, q in by_id.items() if qid != "B1")   # 그림 없는 문항은 그대로
        assert [p.read_bytes() for p in images] == [png], stage
    assert [c[0] for c in calls] == ["write", "review"]


def test_그림_없는_묶음은_images_인자_없이_부르고_검토에_같은_강의_사실을_준다(tmp_path):
    seen_review = []

    def review(qs):
        seen_review.extend(qs)
        return {"reviews": [{"question_id": q["question_id"], "invalid": []} for q in qs]}

    asset = root_mcq.build(_document(), tmp_path, "r", call=_fake(_all_good, review), rounds=1)   # _fake는 images 인자를 받지 않는다
    assert asset["medicalReview"]["policy"] == "mcq-medical/3"
    b1 = next(q for q in seen_review if q["question_id"] == "B1")
    assert b1["lecture_facts"] == contract.same_lecture_pool(_document()["bank_snapshot"]["questions"], _document()["bank_snapshot"]["questions"][0])
    assert "몸니" in b1["lecture_facts"]   # 같은 강의의 다른 문항 정답


def test_깨진_그림은_그_그림만_뺀다():
    files = root_mcq.stimuli_files([_q("B1", stimuli=[{"png_base64": "@@not-base64@@"}, {"png_base64": "iVBORw=="}])])
    import hashlib
    digest = hashlib.sha256(b"\x89PNG").hexdigest()[:12]
    assert list(files) == [f"images/B1-2-{digest}.png"]


# ── 묶음 크기(docs/changes/2026-11-24-main-quiz-speed) ───────────────────────

def test_묶음은_12문항씩이고_함께_도는_수는_Codex_자리_수다(tmp_path):
    from studyez_llm import execution
    assert root_mcq.BATCH == 12 and root_mcq.WORKERS == execution.DEFAULT_SLOTS
    document = {"revision": "rev-1", "title": "리케치아", "bank_snapshot": {"questions": [
        _q(f"B{i:02d}", answer="Fe2+") for i in range(31)]}}
    seen = []

    def write(rows):
        return {"proposals": [{"question_id": q["question_id"], "wrong": _good("B1")[:3], "skip_reason": ""}
                              for q in rows["questions"]]}
    asset = root_mcq.build(document, tmp_path, "r", call=_fake(write, seen=seen), rounds=1)
    assert sorted(len(rows["questions"]) for rows in seen) == [7, 12, 12]
    assert asset["counts"]["written"] == 31 and asset["counts"]["failedBatches"] == 0
    assert sorted(p.name for p in (tmp_path / "round-1").iterdir()) == ["batch-0", "batch-1", "batch-2"]


def test_족보가_아닌_오답의_jokbo_칸은_null로_받는다(tmp_path):
    import jsonschema

    def write(rows):
        out = _all_good(rows)
        for proposal in out["proposals"]:
            for w in proposal["wrong"]:
                w.setdefault("group", -1)
                if w["source"] != "jokbo":
                    w["jokbo"] = None
        jsonschema.validate(out, root_mcq.PROPOSALS)   # 모델이 받는 출력 스키마가 null을 허용한다
        return out
    document = _document()
    asset = root_mcq.build(document, tmp_path, "r", call=_fake(write))
    assert sorted(asset["questions"]) == ["B1", "C1", "C2", "L1", "S1"] and asset["counts"]["failedBatches"] == 0
    assert asset["counts"]["sources"]["jokbo"] == 1
    jokbo = next(w for w in asset["questions"]["B1"]["wrong"] if w["source"] == "jokbo")
    assert jokbo["jokbo"]["year"] == "2022" and jokbo["jokbo"]["number"] == "45"
    assert all("jokbo" not in w for q in asset["questions"].values() for w in q["wrong"] if w["source"] != "jokbo")
    contract.validate_v2(asset, document)
    # 족보에서 온 오답은 여전히 연도·번호가 있어야 한다
    assert contract.row_errors(document["bank_snapshot"]["questions"][0], {**_w("Fe3+", source="jokbo"), "jokbo": None})
