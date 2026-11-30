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
