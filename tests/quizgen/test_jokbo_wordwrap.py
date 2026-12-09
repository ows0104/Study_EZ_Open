"""절단기 줄 잇기 (2026-12-09-jokbo-cut-wordwrap).

- 원본 줄 끝에 공백이 없이 한글이 끊기면 낱말 가운데서 넘긴 것이다 — 띄우지 않고 붙인다(「고르시 오.」).
- 논문 초록의 문단 제목(`Background:` …)이 둘 이상이면 그 앞에서 줄을 바꾼다.
- 「(adjusted OR:」 / 「0.69 [CI: …」처럼 소수에서 넘긴 줄을 0번 문항으로 자르지 않는다.
"""
from quizgen import jokbo as J


def q_of(*items, options=()):
    """items: (원본 줄) — 앞 줄의 끝 공백으로 glue를 정한다."""
    q = J.Question(year="2023", no="4")
    prev = None
    for i, raw in enumerate(items):
        t = raw.strip()
        q.body.append({"kind": "stem" if i == 0 else "cont", "text": t,
                       "glue": i > 0 and J.glues(prev, t)})
        prev = raw
    q.body += [{"kind": "option", "text": o} for o in options]
    q.finalize()
    return q


def test_줄_끝_공백이_없는_한글은_붙인다():
    q = q_of("다음 논문의 초록을 읽고 가장 적절한 연구설계를 고르시", "오. ")
    assert q.stem == "다음 논문의 초록을 읽고 가장 적절한 연구설계를 고르시오."


def test_줄_끝_공백이_있으면_띄운다():
    q = q_of("다음 중 기생충에 대한 설명으로 옳은 ", "것은?")
    assert q.stem == "다음 중 기생충에 대한 설명으로 옳은 것은?"


def test_영문과_하이픈은_전처럼():
    q = q_of("Self-", "reported exposure ", "was analyzed")
    assert q.stem == "Self- reported exposure was analyzed"


def test_붙여도_보기_줄은_줄을_바꾼다():
    q = q_of("틀린 것만 모아진 것을 고르시오. ", "가. 미국 연방정부 산하 공중보건국", "이 시행하였다. ",
             "나. 40년 동안 ")
    assert q.stem == "틀린 것만 모아진 것을 고르시오.\n가. 미국 연방정부 산하 공중보건국이 시행하였다.\n나. 40년 동안"


def test_끊긴_말끝_다_다():
    q = q_of("틀린 것은? ", "가. 시행하였다. ", "나. 623명을 대상으로 한 관찰연구이",
             "다. 다. 대상자들 대부분이 노동자였다. ")
    assert q.stem == "틀린 것은?\n가. 시행하였다.\n나. 623명을 대상으로 한 관찰연구이다.\n다. 대상자들 대부분이 노동자였다."


def test_보기_글의_이어진_줄도_붙인다():
    q = J.Question(year="2025", no="1")
    q.body = [{"kind": "stem", "text": "옳은 것은?"},
              {"kind": "option", "text": "① 숙주의 방어기전을 회피하는"},
              {"kind": "cont", "text": "방법이다", "glue": False},
              {"kind": "option", "text": "② 모세포를 터트리고 나오"},
              {"kind": "cont", "text": "는 방법", "glue": True}]
    q.finalize()
    assert q.options == ["① 숙주의 방어기전을 회피하는 방법이다", "② 모세포를 터트리고 나오는 방법"]


ABSTRACT = ["다음 논문의 초록을 읽고 가장 적절한 연구설계를 고르시", "오. ",
            "Background: Few risk factors for the development ", "of intracranial aneurysms (IAs) are known. ",
            "Methods: A total of 5335 patients with unruptured ", "IA were matched. ",
            "Results: Tobacco smoking was associated ", "with an elevated risk. ",
            "Conclusions: Hypothyroidism is associated with an ", "increased risk. "]


def test_초록_문단_제목_앞에서_줄을_바꾼다():
    q = q_of(*ABSTRACT)
    assert q.stem == ("다음 논문의 초록을 읽고 가장 적절한 연구설계를 고르시오.\n"
                      "Background: Few risk factors for the development of intracranial aneurysms (IAs) are known.\n"
                      "Methods: A total of 5335 patients with unruptured IA were matched.\n"
                      "Results: Tobacco smoking was associated with an elevated risk.\n"
                      "Conclusions: Hypothyroidism is associated with an increased risk.")


def test_제목만_있는_줄은_본문을_다음_줄에():
    q = q_of("다음 논문의 초록을 읽고 고르시오. ", "Background ", "The relationship has been assessed. ",
             "Methods ", "Data were analyzed. ")
    assert q.stem == ("다음 논문의 초록을 읽고 고르시오.\nBackground\nThe relationship has been assessed.\n"
                      "Methods\nData were analyzed.")


def test_제목이_하나면_줄을_바꾸지_않는다():
    q = q_of("다음 연구에서 옳은 것은? ", "Results: 위험이 높았다. ")
    assert q.stem == "다음 연구에서 옳은 것은? Results: 위험이 높았다."


def test_소수에서_넘긴_줄은_새_문항이_아니다(monkeypatch):
    lines = ["2023", "4. 다음 논문의 초록을 읽고 고르시", "오. ",
             "with a reduced risk (adjusted OR: ", "0.69 [CI: 0.48-0.99]). ",
             "① 사례군 연구 ", "② 환자-대조군 연구 ", "5. 다음 중 옳은 것은? ", "① 가 ", "② 나 "]

    class Page:
        class rect:
            height = 800
            width = 600

    monkeypatch.setattr(J, "page_lines", lambda page: [
        {"col": 0, "y0": 10 + i * 10, "y1": 18 + i * 10, "text": t} for i, t in enumerate(lines)])
    monkeypatch.setattr(J, "page_images", lambda page: [])
    monkeypatch.setattr(J, "running_header", lambda doc, pages: "")
    secs = J.parse_question_region([Page()], [0], {J.norm("L3 단면연구"): ("3", "단면연구")},
                                   lines_of=lambda p: [{"col": 0, "y0": 0, "y1": 8, "text": "L3 단면연구"}]
                                   + J.page_lines(None))
    qs = {q.no: q for s in secs for q in s.questions}
    assert sorted(qs) == ["4", "5"]
    assert qs["4"].stem == "다음 논문의 초록을 읽고 고르시오. with a reduced risk (adjusted OR: 0.69 [CI: 0.48-0.99])."
    assert qs["4"].options == ["① 사례군 연구", "② 환자-대조군 연구"]
