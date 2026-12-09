"""정답표의 서술형 답을 주관식 문항에 붙인다 (의학연구 1 2026판, 2026-12-09).

정답표가 `29. 1.3 (소수 첫째자리까지)` · `26. 환자-교차 연구 설계`처럼 글로 답을 적은 문항이
「정답 미상(원본 정답표에 없음)」이 됐다. 숫자 답만 문항에 붙이고 글 답은 TBL 순서 짝짓기에만
썼기 때문이다. `12. 32.8`은 한 줄에 여럿으로 잘못 읽혀 12→3 · 2→8이 되기도 했다.
"""
import fitz

from quizgen import jokbo as J

HEADER = "의학연구 1 2026 족보"


def book(tmp_path, pages):
    doc = fitz.open()
    for lines in pages:
        page = doc.new_page()
        for i, text in enumerate(lines):
            page.insert_text((40, 40 + i * 18), text, fontsize=10, fontname="korea")
    path = tmp_path / "jokbo.pdf"
    doc.save(path)
    return fitz.open(path)


ANSWERS = [
    HEADER,
    "4", "환자대조군 연구",
    "2022",
    "10.4",
    "12. 32.8",
    "2020",
    "10. 3",
    "29. 1.3 (소수 첫째자리까지)",
    "5", "코호트 연구",
    "2025",
    "9. 4",
    "B", "통계학",
    "2025",
    "7.",
    "1) 귀무가설 (H0): 관련성이 없다.",
    "2) 유의수준은",
    "0.683 > 0.05 로 귀무가설을 기각 할 수 없음.",
    "11.",
    "1) 회귀계수 0.33 은 BMI 가 0.33 증가한다는 것",
    "2) 29",
    "2023",
    "34.TFTFF",
    "36.1.3, 양의 상관관계",
    "2021",
    "1. 4    2. 5",
]
TITLES = J.title_aliases([("4", "환자대조군 연구"), ("5", "코호트 연구"), ("B", "통계학")])


def _answers(tmp_path):
    doc = book(tmp_path, [ANSWERS])
    return J.parse_answer_region(doc, [0], TITLES)


def test_서술형_답을_전문으로_읽는다(tmp_path):
    a = _answers(tmp_path)
    assert a.texts[("2020", "29")] == "1.3 (소수 첫째자리까지)"
    assert a.texts[("2023", "34")] == "TFTFF"
    assert a.texts[("2023", "36")] == "1.3, 양의 상관관계"


def test_소수가_든_답은_한_줄에_여럿이_아니다(tmp_path):
    a = _answers(tmp_path)
    assert a.texts[("2022", "12")] == "32.8"
    assert ("2", "8") not in a.seq.get(("4", "2022"), [])
    assert ("2022", "2") not in a


def test_한_줄에_여럿은_전처럼_숫자_답이다(tmp_path):
    a = _answers(tmp_path)
    assert ("1", "4") in a.seq[("B", "2021")] and ("2", "5") in a.seq[("B", "2021")]
    assert J.answer_many("1. 4    2. 5") == [("1", "4"), ("2", "5")]
    assert J.answer_many("30. 10   3.3   0.4   0.1") is None


def test_번호_다음_줄부터_이어지는_답을_모은다(tmp_path):
    a = _answers(tmp_path)
    assert a.texts[("2025", "7")] == ("1) 귀무가설 (H0): 관련성이 없다.\n"
                                      "2) 유의수준은 0.683 > 0.05 로 귀무가설을 기각 할 수 없음.")
    assert a.texts[("2025", "11")] == "1) 회귀계수 0.33 은 BMI 가 0.33 증가한다는 것\n2) 29"
    assert ("2025", "0") not in a.texts          # 줄을 넘긴 소수는 새 번호가 아니다


def test_다음_섹션_제목은_답에_붙지_않는다(tmp_path):
    a = _answers(tmp_path)
    assert a.texts[("2020", "29")] == "1.3 (소수 첫째자리까지)"      # 뒤의 `5` / `코호트 연구`가 없다
    assert HEADER not in " ".join(a.texts.values())


def test_선지_없는_문항에만_붙는다(tmp_path):
    a = _answers(tmp_path)
    essay = J.Question(year="2020", no="29")
    mcq = J.Question(year="2020", no="29", options=["① 1.3", "② 1.5"])
    assert J.join_text_answer(a, essay, "4") == "1.3 (소수 첫째자리까지)"
    # 붙이는 쪽(parse_edition)은 `not q.options`일 때만 부른다 — 객관식은 숫자 답 결합 그대로다.
    assert J.join_answer(a, mcq, "4") is None
    assert J.join_answer(a, J.Question(year="2020", no="10"), "4")["answer"] == "3"


def test_물음표만_있는_답은_답이_아니다(tmp_path):
    doc = book(tmp_path, [[HEADER, "4", "환자대조군 연구", "2016", "24. ?", "25. 1 (+2?)"]])
    a = J.parse_answer_region(doc, [0], TITLES)
    assert J.join_text_answer(a, J.Question(year="2016", no="24"), "4") is None
    assert J.join_text_answer(a, J.Question(year="2016", no="25"), "4") == "1 (+2?)"
