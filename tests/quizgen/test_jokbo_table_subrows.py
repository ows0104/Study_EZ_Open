"""교수표의 번호 없는 하위 행 · 연도 열 둘뿐인 옛 판 표 · 대소문자가 다른 제목(의학연구 1, 2026-12-08)."""
import fitz

from quizgen import jokbo as J


def _doc(rows, years, *, tail=()):
    doc = fitz.open()
    page = doc.new_page(width=700, height=700)

    def put(x, y, text):
        page.insert_text((x, y), text, fontname='korea', fontsize=9)
    put(50, 35, '교수님 목록')
    put(65, 60, '수업제목')
    cols = [300 + 50 * i for i in range(len(years))]
    for x, yr in zip(cols, years):
        put(x, 60, yr)
    for y, key, title, names in rows:
        if key:
            put(40, y, key)
        put(70, y, title)
        for x, name in zip(cols, names):
            if name:
                put(x, y, name)
    for y, x, text in tail:
        put(x, y, text)
    return doc


ROWS = [
    (90, '8', '연구계획서 작성법', ['손호준'] * 4),
    (120, '9', '연구윤리', ['박영수', '박영수', '박영수', '김옥주']),
    (150, 'A', 'Critical appraisal', ['', '', '민경복', '민경복']),
    (180, 'B', '통계학', []),
]
SUB = [
    (210, '', 'T 검정과 분산분석', ['민경복'] * 4),
    (240, '', '카이제곱 및 피셔정확성검정', ['손호준'] * 4),
    (270, '', '상관분석 및 선형회귀분석', ['한서경'] * 4),
]


def test_group_header_row_takes_professors_of_unnumbered_subrows():
    lectures, profs, warn = J.parse_toc(_doc(ROWS + SUB, ['26', '25', '23', '22']))
    assert warn is None
    assert [k for k, _ in lectures] == ['8', '9', 'A', 'B']
    assert dict(lectures)['B'] == '통계학'          # 하위 행 제목은 붙지 않는다
    assert profs['B'] == {y: ['민경복', '손호준', '한서경'] for y in ['26', '25', '23', '22']}
    assert profs['A'] == {'23': ['민경복'], '22': ['민경복']}


def test_ordinary_last_row_does_not_swallow_lines_below():
    rows = ROWS[:3] + [(180, 'B', '통계학', ['민경복'] * 4)]
    tail = [(230, 70, '안내'), (230, 300, '교실공'), (230, 350, '교실공'), (245, 300, '개')]
    _, profs, _ = J.parse_toc(_doc(rows + [(210, '', '가계도 분석', ['고정민'] * 4)], ['26', '25', '23', '22'], tail=tail))
    assert profs['B'] == {y: ['민경복'] for y in ['26', '25', '23', '22']}


def test_older_edition_table_with_two_year_columns_is_read():
    rows = [(90, '2', '사례군 연구', ['강대희', '강대희']), (120, '3', '환자대조군 연구', ['강대희', '강대희']),
            (150, 'B', '연구윤리', ['김옥주', '김옥주']), (180, 'C', 'Critical appraisal', ['민경복', '민경복'])]
    lectures, profs, warn = J.parse_toc(_doc(rows, ['20', '19']))
    assert warn is None
    assert [k for k, _ in lectures] == ['2', '3', 'B', 'C']
    assert profs['C'] == {'20': ['민경복'], '19': ['민경복']}


def test_title_index_ignores_case():
    index = J.title_aliases([('B', '연구윤리'), ('C', 'Critical appraisal')])
    assert index[J.norm('CCritical Appraisal')] == ('C', 'Critical appraisal')
    assert J.norm('Critical Appraisal') in index
