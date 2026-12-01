"""v6 족집게형 교수: 관리자가 「짚은 쪽에서만 낸다」고 적은 강의에만 코드가 문단을 덧붙인다(사용자 2026-12-01).

기록은 v5와 같은 것(runs/marked-pages.json → 앞 단계가 input.json의 marked_pages로 굳힌 것)을 읽는다.
문단(marked-prompt.md)은 철학 칸 끝에 붙는다. 채우기는 최초 출제가 문단을 받았을 때만 같은 문단을 받는다.
등급: 짚은 쪽 문항은 Core 이상(사용자 「Core 이상으로 하자」). 다른 교수 족보는 참고로만 센다(올해 것으로 올리지 않는다).
"""
import json
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
SIGN = '짚은 쪽에서만 시험을 낸다'
# 그림에서도 내는 교수인가(기록의 figures). 사용자 2026-12-01: 「빠짐없이」만 쓰면 이지연 교수 강의록에서 그림의 작은 글씨를 냈다.
# 최정연 교수는 그림에서도 내야 한다. 교수마다 다르므로 관리자 기록이 정한다. 없으면 글만이다.
COVERAGE = {False: '그 쪽의 글이 가르치는 연결은 정말 빠짐없이 묻는다. 그림에만 작게 적힌 이름은 묻지 않는다.',
            True: '그 쪽의 글과 그림이 가르치는 연결은 정말 빠짐없이 묻는다. 이 교수는 그림에서도 낸다.'}


def of(folder):
    """그 실행 폴더 강의의 짚은 쪽 기록. 「그 쪽에서만」(exclusive)이 아니면 None."""
    info = json.loads((Path(folder) / 'input.json').read_bytes().decode('utf-8-sig'))
    record = info.get('marked_pages')
    return record if record and record.get('exclusive') else None


def pages(record):
    return sorted({p for row in (record or {}).get('pages', []) if row['source_id'] == 'S1' for p in row['pages']})


def paragraph(record):
    if not record: return ''
    return Template((HERE / 'marked-prompt.md').read_text(encoding='utf-8')).substitute(
        coverage=COVERAGE[bool(record.get('figures'))], pages=', '.join(map(str, pages(record))), marker=record.get('marker') or '교수가 짚은 쪽', quote=' '.join(record['instruction']['quote'].split())).rstrip()


def into(task, text):
    """과제문의 철학 칸 끝(형식 칸 바로 앞)에 문단을 넣는다."""
    if not text: return task
    head = '# 3. 형식'
    assert task.count(head) == 1, '과제문에 형식 칸이 하나여야 한다'
    return task.replace(head, text + '\n\n' + head)
