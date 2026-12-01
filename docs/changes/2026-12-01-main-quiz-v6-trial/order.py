"""v6 학습 순서: 슬라이드 쪽 순서에, 선행 문항이 먼저 오도록만 조정한다. 모델 호출 없음.

돌고 도는 선행은 오류로 멈추지 않는다(사용자 2026-12-01 「슬라이드 번호가 가장 낮은 것에서 시작」).
쪽이 낮은 문항부터 놓으면서 선행을 먼저 놓는데, 놓는 중인 문항을 다시 선행으로 만나면 그 선행 한 줄만 건너뛰고 적어 둔다.
"""


def order(questions):
    """(순서대로의 문항 id, 건너뛴 선행 [(문항, 선행)])."""
    by = {q['id']: q for q in questions}
    number = {q['id']: n for n, q in enumerate(questions)}
    key = lambda i: (by[i]['learning_page'] if by[i]['learning_page'] is not None else 10 ** 9, number[i])   # noqa: E731
    placed, open_, out, skipped = set(), set(), [], []

    def place(i):
        if i in placed: return
        open_.add(i)
        for p in sorted((p for p in by[i]['prerequisites'] if p in by), key=key):
            if p in open_: skipped.append((i, p))
            else: place(p)
        open_.discard(i); placed.add(i); out.append(i)

    for i in sorted(by, key=key): place(i)
    return out, skipped


if __name__ == '__main__':
    import json, sys
    from pathlib import Path
    qs = json.loads((Path(sys.argv[1]) / 'questions.json').read_bytes().decode('utf-8-sig'))['questions']
    out, skipped = order(qs)
    pages = [next(q['learning_page'] for q in qs if q['id'] == i) for i in out]
    print('문항', len(out), '| 건너뛴 선행', skipped, '| 쪽 순서를 거스른 자리', sum(1 for a, b in zip(pages, pages[1:]) if a and b and b < a))
