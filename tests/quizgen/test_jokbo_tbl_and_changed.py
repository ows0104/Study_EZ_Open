"""TBL 단원 머리와 「교수 교체」 판정 (생식·성장·발달 1 2026판, 2026-11-30).

- 본문 50쪽 `TBL` / `가계도 분석과 위험도` / `계산` / `2025` 를 머리로 못 읽어 TBL 문항이 앞 강의
  `죽음이란` 조각에 섞였고, 정답도 TBL 쪽 것을 받았다. 2020판은 `TBL 가계도 분석과 위험도 계산`
  한 줄이고 그 문항은 `집단유전학` 에 섞였다.
- 감염과 면역 2026판은 `★` / `CBL 4. 인수공통감염…` / `2025` 라서 그 줄은 머리가 아니어야 한다.
- 「교체」는 25열 ≠ 26열이 아니라 **올해 교수가 낸 해가 조각에 없는 것**이다. 소아 신경 발달은
  2025 김우중 · 2026 임병찬이라 「교체 · low」였는데, 2019~2023이 임병찬의 문항이었다.
"""
import fitz

from quizgen import jokbo as J

HEADER = "생식 성장 발달 1 2025 족보"


def book(tmp_path, pages):
    doc = fitz.open()
    for lines in pages:
        page = doc.new_page()
        for i, text in enumerate(lines):
            page.insert_text((40, 40 + i * 18), text, fontsize=10, fontname="korea")
    path = tmp_path / "jokbo.pdf"
    doc.save(path)
    return fitz.open(path)


PAGE = [
    HEADER,
    "18 죽음이란", "2020",
    "48. 죽음학자인 쿼블러 로스가 제시한 죽음에 대한 태도 5 단계의 순서에 맞는 것은?",
    "① 부정-분노-타협-수용-우울",
    "⑤ 분노-수용-부정-우울-타협",
    "TBL", "가계도 분석과 위험도", "계산", "2025",
    "2021",
    "51. 다음은 드문 상염색체 열성 유전질환을 보유한 가족의 가계도이다.",
    "① 1/12 ② 1/24 ③ 1/36 ④ 1/48 ⑤ 3/64",
]


def test_TBL_머리가_섹션을_연다(tmp_path):
    doc = book(tmp_path, [PAGE])
    assert J.headers_as_toc(doc, [0]) == [("18", "죽음이란"), ("TBL", "가계도 분석과 위험도 계산")]
    lectures = J.headers_as_toc(doc, [0])
    secs = {s.lecture_key: s for s in J.parse_question_region(doc, [0], J.title_aliases(lectures))}
    assert [q.no for q in secs["18"].questions] == ["48"]
    assert [q.no for q in secs["TBL"].questions] == ["51"]
    # 머리 줄이 앞 문항의 마지막 보기에 붙지 않는다.
    assert secs["18"].questions[0].options[-1] == "⑤ 분노-수용-부정-우울-타협"


def test_한_줄_TBL_머리(tmp_path):
    doc = book(tmp_path, [[HEADER, "15 집단유전학", "2019", "36. 하디-바인베르크 평형에 대한 설명으로 옳은 것은?",
                           "TBL 가계도 분석과 위험도 계산", "2019",
                           "37. 다음 가계도에서 계보발단자(III-10)는 신경섬유종증 1형으로 진단되었다."]])
    assert J.headers_as_toc(doc, [0]) == [("15", "집단유전학"), ("TBL", "가계도 분석과 위험도 계산")]


def test_번호가_붙은_CBL_줄은_별_머리의_제목이다(tmp_path):
    doc = book(tmp_path, [["감염과 면역 족보", "★", "CBL 4. 인수공통감염/ 침습성진균감염", "2025",
                           "8. 다음 중 인수공통감염에 대한 설명으로 옳은 것은?",
                           "★", "TBL1 IRAT/GRAT", "2023",
                           "1. 다음 중 요로감염의 원인균으로 가장 흔한 것은?"]])
    assert J.headers_as_toc(doc, [0]) == [("★", "CBL 4. 인수공통감염/ 침습성진균감염"),
                                         ("★2", "TBL1 IRAT/GRAT")]


def _sec(*years):
    sec = J.Section(lecture_key="7", title="소아의 신경 발달")
    sec.questions = [J.Question(year=y, no=str(i + 1)) for i, y in enumerate(years)]
    return sec


def test_올해_교수가_앞선_해를_냈으면_교체가_아니다():
    cells = {"26": ["임병찬"], "25": ["김우중"], "23": ["임병찬"], "22": ["임병찬"]}
    stats = J.repeat_stats(_sec("2025", "2023", "2022"), {"7": cells})
    assert stats["professor_changed_2026"] is False


def test_올해_교수가_낸_해가_없으면_교체다():
    cells = {"26": ["이윤정"], "25": ["이영아"], "23": ["이상윤"]}
    stats = J.repeat_stats(_sec("2025", "2023"), {"7": cells})
    assert stats["professor_changed_2026"] is True and stats["jokbo_weight_hint"] == "low"


def test_옛_판_문항은_그_판의_칸으로_본다():
    sec = _sec("2019")
    sec.questions[0].by = ["임병찬"]
    assert J.repeat_stats(sec, {"7": {"26": ["임병찬"], "25": ["김우중"]}})["professor_changed_2026"] is False


def test_출제자를_아는_문항이_없으면_25열과_26열을_견준다():
    """빈 조각이나 해를 모르는 문항뿐인 조각(기초신경과학 2026판)은 예전 판정 그대로다."""
    same = {"26": ["장성호"], "25": ["장성호"]}
    other = {"26": ["이윤정"], "25": ["이영아"]}
    assert J.repeat_stats(_sec(), {"7": same})["professor_changed_2026"] is False
    assert J.repeat_stats(_sec("unknown"), {"7": same})["professor_changed_2026"] is False
    assert J.repeat_stats(_sec("unknown"), {"7": other})["professor_changed_2026"] is True


# ── TBL 묶음: 번호만 있는 문항 · 괄호 번호 공용 보기 · 머리글이 발문 · 번호 되풀이 ──

TBL_PAGE = [
    HEADER,
    "TBL", "가계도 분석과 위험도", "계산", "2023",
    "[1-2] 아래 가계도에 가장 부합하는 유전방식은 무엇인가?",
    "1) Autosomal dominant", "2) Autosomal recessive", "3) X-linked dominant",
    "1.", "2.",
    "[1-2] 아래 가계도에서 보이는 질병의 유전방식을 해석하시오.",
    "1.", "2.",
    "1. 다음은 상염색체 열성 유전질환의 가계도이다. VI-1 이 이환될 확률은?",
    "1) 1/12", "2) 1/18",
    "[1-2] 다음은 상염색체 열성 유전질환의 가족력을 가진 가계의 가계도이다.",
    "1. 태아 (V-1)가 환자일 확률은?",
    "2. 태아(V-1)가 보인자일 확률은?",
]
TBL_ANSWERS = [
    HEADER,
    "TBL", "가계도 분석과 위험도", "계산", "2023", "가계도",
    "1. 1", "2. 3",
    "1. reduced penetrance 보이는 AD", "2. gonadal mosaicism",
    "위험도", "1. ②",
    "1. 1/24", "2. 3/8",
    "2020 - IRAT/GRAT",
    "1. 4    2. 5",
]


def _tbl(tmp_path):
    doc = book(tmp_path, [TBL_PAGE, TBL_ANSWERS])
    lectures = [("TBL", "가계도 분석과 위험도 계산")]
    index = J.title_aliases(lectures)
    sec = J.parse_question_region(doc, [0], index)[0]
    answers = J.parse_answer_region(doc, [1], index)
    for q in sec.questions:
        rec = J.join_answer(answers, q, sec.lecture_key)
        if rec:
            q.answer = rec["answer"]
    J.join_repeated(sec, answers)
    return sec, answers


def test_번호만_있는_묶음_문항이_선다(tmp_path):
    sec, _ = _tbl(tmp_path)
    q1 = sec.questions[0]
    assert q1.no == "1" and q1.grouped
    assert q1.stem == "아래 가계도에 가장 부합하는 유전방식은 무엇인가?"
    assert q1.options == ["1) Autosomal dominant", "2) Autosomal recessive", "3) X-linked dominant"]


def test_공용_보기가_없는_묶음의_물음은_답가지가_아니라_문항이다(tmp_path):
    sec, _ = _tbl(tmp_path)
    stems = [q.stem for q in sec.questions]
    assert "다음은 상염색체 열성 유전질환의 가족력을 가진 가계의 가계도이다. 태아 (V-1)가 환자일 확률은?" in stems
    assert len(sec.questions) == 7


def test_되풀이되는_번호는_정답표_순서로_짝짓고_다시_매긴다(tmp_path):
    sec, _ = _tbl(tmp_path)
    got = [(q.no, q.answer) for q in sec.questions]
    assert got == [("1", "1"), ("2", "3"),
                   ("R2-1", "reduced penetrance 보이는 AD"), ("R2-2", "gonadal mosaicism"),
                   ("R3-1", "2"),
                   ("R4-1", "1/24"), ("R3-2", "3/8")]   # 그해 세 번째로 나온 `2번`


def test_정답표의_동그라미와_이름_붙은_연도(tmp_path):
    _, answers = _tbl(tmp_path)
    assert answers.seq[("TBL", "2020")] == [("1", "4"), ("2", "5")]
    assert ("2", "2") in answers.seq[("TBL", "2023")] or ("1", "2") in answers.seq[("TBL", "2023")]


def test_되풀이가_묶음과_무관하면_번호를_안_바꾼다():
    """검사 수치 줄을 문항으로 읽은 겹침(`1 g/dL …`)은 이 규칙이 풀 일이 아니다."""
    sec = J.Section(lecture_key="5", title="x")
    sec.questions = [J.Question(year="2021", no="13", stem="a"), J.Question(year="2021", no="13", stem="b")]
    assert J.join_repeated(sec, J.AnswerTable()) == 0
    assert [q.no for q in sec.questions] == ["13", "13"]


def test_소아의_신체_발달_2026_교수는_확정_시간표로_고친다():
    from quizgen.professor_history import history
    cells, records = history("소아의 신체 발달", {"26": ["이영아"], "25": ["이영아"]}, ["2025"])
    assert cells["26"] == ["이윤정"] and records[0]["table_professors"] == ["이영아"]
    sec = _sec("2025")
    sec.title = "소아의 신체 발달"
    stats = J.repeat_stats(sec, {"7": {"26": ["이영아"], "25": ["이영아"]}})
    assert stats["professor_changed_2026"] is True
