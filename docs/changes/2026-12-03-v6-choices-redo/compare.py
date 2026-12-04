"""앞(운영에 있는 선지)과 뒤(다시 쓴 선지)를 문항마다 나란히 적는다. 읽기만 한다.

    python compare.py 261202_03 whole [batch24 ...]   →  runs/_development/2026-12-03-v6-choices-redo/<편>-compare.md"""
import json
import sys
from collections import Counter
from pathlib import Path

from studyez_contracts.roots import mcq

RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs') / '_development'
import manual  # noqa: E402

SOURCE, STAGE = manual.SOURCE, manual.STAGE
DEV = RUNS / '2026-12-03-v6-choices-redo'
read = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))   # noqa: E731


def tells(q: dict, entry: dict | None) -> int:
    """정답과 견주어 티가 나는 오답 수(한영·병기·길이·단정 표현)."""
    if not entry:
        return 0
    found = mcq.groups(q)
    return sum(bool(mcq.cue_errors([found[w['group']]['correct']] if found else mcq.correct_texts(q), w['text'])) for w in entry['wrong'])


def line(entry: dict | None) -> str:
    if not entry:
        return '(선지 없음)'
    return ' · '.join(f"{w['text']} [{w['source']}]" + (f" ‹묶음 {w['group'] + 1}›" if 'group' in w else '') for w in entry['wrong'])


def main(rid: str, names: list[str]):
    document, old = manual.edited(rid, read(SOURCE / rid / STAGE / 'document.json')), read(SOURCE / rid / STAGE / 'root_mcq.json')
    new = {n: read(DEV / n / rid / 'after' / 'root_mcq.json') for n in names}
    out = [f"# {document.get('title', rid)} — 선지 앞뒤", '']
    head = ['', '선지 있는 문항', '오답 수', '출처', '오답 2개뿐', '티 나는 오답']
    out += ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    questions = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    for name, asset in [('앞', old), *new.items()]:
        rows = asset['questions']
        src = Counter(w['source'] for e in rows.values() for w in e['wrong'])
        out.append(f"| {name} | {len(rows)} | {sum(len(e['wrong']) for e in rows.values())} | "
                   + ' '.join(f'{k} {v}' for k, v in src.most_common()) + f" | {sum(len(e['wrong']) == 2 for e in rows.values())} | "
                   + f"{sum(tells(questions[i], e) for i, e in rows.items())} |")
    out.append('')
    for qid, q in questions.items():
        if not mcq.eligible(q):
            continue
        out += [f"**{qid}** ({q['format']}, {q['tier']}) {q['question']}", f"- 정답: {q['answer']}", f"- 앞: {line(old['questions'].get(qid))}"]
        out += [f"- {n}: {line(a['questions'].get(qid))}" for n, a in new.items()]
        out.append('')
    path = DEV / f'{rid}-compare.md'
    path.write_text('\n'.join(out), encoding='utf-8')
    print(path)
    print('\n'.join(out[:8]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
