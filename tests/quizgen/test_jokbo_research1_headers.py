"""의학연구 1 2026판 족보의 섹션 머리 (2026-12-04).

- 보기 `④ 환자-대조군 연구` · `5) 코호트 연구` 가 정규화하면 머리 `4 환자대조군 연구` ·
  `5 코호트 연구` 와 같아져, 3번(사례군·단면) 문항 20여 개가 4·5번 조각으로 넘어갔다.
- 목차 표의 `A Critical appraisal` · `B 통계학` 행 번호를 못 읽어 두 행이 `9 연구윤리` 제목에 붙었고,
  본문 머리 `9 연구윤리` · `B 통계학` 을 못 찾아 연구윤리·통계 문항 64개가 8번 조각에 흡수됐다.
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


LECTURES = [("3", "사례군 연구, 단면연구, 생태학적 연구"), ("4", "환자대조군 연구"), ("5", "코호트 연구")]


def test_보기_줄은_섹션_머리가_아니다(tmp_path):
    doc = book(tmp_path, [[
        HEADER,
        "3", "사례군 연구, 단면연구,", "생태학적 연구", "2023",
        "4. 다음 논문의 초록을 읽고 가장 적절한 연구설계를 고르시오.",
        "① 사례군 연구", "② 단면 연구", "③ 생태학적 연구", "④ 환자-대조군 연구", "⑤ 코호트 연구",
        "2021",
        "7. 다음 글과 관련된 연구의 설계로 가장 적절한 것은?",
        "1) 사례군 연구", "4) 환자대조군 연구", "5) 코호트 연구",
        "4", "환자대조군 연구", "2025",
        "19. 환자-대조군 연구의 장단점에 대한 기술로 옳지 않은 것은?",
    ]])
    secs = {s.lecture_key: s for s in J.parse_question_region(doc, [0], J.title_aliases(LECTURES))}
    assert [(q.year, q.no) for q in secs["3"].questions] == [("2023", "4"), ("2021", "7")]
    assert [(q.year, q.no) for q in secs["4"].questions] == [("2025", "19")]
    assert "5" not in secs
    # 보기가 문항에 그대로 남는다.
    assert secs["3"].questions[0].options[-1] == "⑤ 코호트 연구"


def test_글자_머리_B가_섹션을_연다(tmp_path):
    doc = book(tmp_path, [[
        HEADER,
        "9", "연구윤리", "2025",
        "1. 터스키기 매독 연구에 대한 다음 기술 중 틀린 것을 고르시오.",
        "B", "통계학", "2025",
        "2. 다음 범주형 자료분석에 대한 설명들에 대해 옳은지 답하시오.",
    ]])
    assert J.headers_as_toc(doc, [0]) == [("9", "연구윤리"), ("B", "통계학")]
    secs = {s.lecture_key: s for s in J.parse_question_region(
        doc, [0], J.title_aliases(J.headers_as_toc(doc, [0])))}
    assert [q.no for q in secs["9"].questions] == ["1"]
    assert [q.no for q in secs["B"].questions] == ["2"]
