"""교수표 행 번호가 본문 머리 번호와 다른 판(생식·성장·발달 1 2026판, 2026-11-29).

표는 작년 순서 번호(`8 나이에…`·`7 Biology…`)를 그대로 두고 본문은 올해 순서로
다시 매겼다. 번호로 붙이면 4번부터 교수가 한 칸씩 밀렸다.
"""
import fitz

from quizgen import jokbo as J


def test_body_lecture_takes_professors_from_the_row_with_the_same_title():
    body = [("7", "소아의 신경 발달"), ("8", "나이에 따른 생리적 변화"), ("9", "Biology of Aging"),
            ("10", "노인의 건강관리"), ("16", "유전질환의 검사법 염색체/microassay/NGS")]
    table = [("6", "소아의 신경 발달"), ("8", "나이에 따른 생리적 변화"), ("7", "Biology of Aging"),
             ("9", "노인의 건강관리"), ("13", "유전질환의 검사법 염색체/microarray/NGS")]
    assert J.table_row_for(body, table) == {"7": "6", "8": "8", "9": "7", "10": "9", "16": "13"}


def test_title_held_by_one_polluted_row_still_finds_it():
    body = [("18", "죽음이란")]
    table = [("17", "죽음이란 - 2017, 2018, 2019년 기준 두 강의는 사전에 학습한 내용")]
    assert J.table_row_for(body, table) == {"18": "17"}


def test_no_clear_title_match_keeps_the_same_number():
    body = [("3", "장내세균의 일반적 특성")]
    table = [("3", "감염 감염병의 진단"), ("4", "감염 감염병의 치료 원칙")]
    assert J.table_row_for(body, table) == {"3": "3"}


def _table_doc():
    doc = fitz.open()
    page = doc.new_page(width=700, height=560)

    def put(x, y, text):
        page.insert_text((x, y), text, fontname="korea", fontsize=9)

    put(250, 30, "교수님 목록")
    for x, text in [(100, "수업제목"), (360, "26"), (430, "25"), (500, "24")]:
        put(x, 60, text)
    rows = [
        (88, "10-", None, None),
        (100, "11", "유전질환의 유전양식", ["박찬욱", "박찬욱", "박찬욱"]),
        (180, "16", "선천기형", ["김은나", "김은나", "박성혜"]),
        (220, "17", "죽음이란", ["박혜윤", "박혜윤", "박혜윤"]),
    ]
    for y, key, title, names in rows:
        put(40, y, key)
        if title:
            put(100, y, title)
            for x, name in zip([360, 430, 500], names):
                put(x, y, name)
    # 번호 대신 TBL 이 선 행. 교수 셋이 세 줄로 접힌다.
    put(40, 140, "TBL")
    put(100, 140, "가계도 분석")
    for dy, name in [(-10, "고정민"), (0, "문장섭"), (10, "김만진")]:
        put(360, 140 + dy, name)
    # 마지막 행 아래 안내문. 연도 열 자리에 낱말이 걸친다.
    put(40, 270, "- 2017년 기준 두 강의는 사전 학습")
    put(360, 270, "해당")
    put(430, 270, "퀴즈")
    return doc


def test_tbl_row_and_trailing_note_do_not_leak_into_lecture_rows():
    lectures, profs, _ = J.parse_toc(_table_doc())
    assert ("10-11", "유전질환의 유전양식") in lectures
    assert all(not key.endswith("BL") for key, _ in lectures)
    assert profs["16"]["26"] == ["김은나"]
    assert profs["17"]["26"] == ["박혜윤"]
    assert profs["17"]["25"] == ["박혜윤"]
    assert profs["TBL"]["26"] == ["고정민", "문장섭", "김만진"]
