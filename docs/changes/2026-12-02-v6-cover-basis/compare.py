"""공개된 v6 실행 폴더의 등급을 cover-basis/1 앞뒤로 센다(읽기 전용). 쓰는 것은 없다.

    PYTHONPATH=. python docs/changes/2026-12-02-v6-cover-basis/compare.py <runs/_root-generation 폴더>

`--parts`: 정답 이음을 뺐을 때, 「족보」 도장을 다른 도장처럼 0.5점으로 셌을 때도 같이 보인다.
`--pages 14`: 그 쪽을 배운 쪽으로 적은 문항의 앞뒤 등급을 편마다 보인다.
"""
import collections
import copy
import glob
import json
import sys

from studyez_contracts.roots import generation_v6 as v6

ORDER = ['Essential', 'Core', 'Important', 'Optional']


def load(d):
    with open(d + '/v6/result.json', encoding='utf-8') as f:
        result = json.load(f)
    m = result['manifest']['v6']
    return result['document']['title'], m['questions'], m['examItems'], m.get('marked'), m.get('cover') or {}, m.get('writerMarks') or []


def without_answers(cover):
    """정답이 말한 연결의 이음(exam·others의 asked_by)을 뺀 cover."""
    c = copy.deepcopy(cover)
    for key in ('exam', 'others'):
        for row in c.get(key) or []:
            if isinstance(row, dict):
                row['asked_by'] = []
    return c


def main(root, parts, page):
    total = collections.defaultdict(collections.Counter)
    for d in sorted(glob.glob(root + '/*/')):
        try:
            title, qs, items, marked, cover, marks = load(d.replace('\\', '/').rstrip('/'))
        except (OSError, KeyError, ValueError):
            continue
        runs = {'앞': v6.tiers(qs, items, marked), '뒤': v6.tiers(qs, items, marked, cover=cover, marks=marks)}
        if parts:
            runs['뒤(정답 이음 빼고)'] = v6.tiers(qs, items, marked, cover=without_answers(cover), marks=marks)
            runs['뒤(족보 도장 0.5점)'] = v6.tiers(qs, items, marked, cover=cover, marks=[{**m, 'label': ''} for m in marks])
        print(f"\n## {title} ({len(qs)}문항{', 족집게형' if marked else ''})")
        for name, rows in runs.items():
            count = collections.Counter(r['tier'] for r in rows.values())
            total[name] += count
            up = [i for i in rows if ORDER.index(rows[i]['tier']) < ORDER.index(runs['앞'][i]['tier'])]
            print(f"  {name:<14}", ' '.join(f'{t[:3]} {count[t]:3d}' for t in ORDER), f' 오른 문항 {len(up)}')
        kinds = collections.Counter(b['kind'] for i, r in runs['뒤'].items() for b in r['basis'][len(runs['앞'][i]['basis']):])
        print('  더한 근거', dict(kinds))
        if page:
            for q in qs:
                if q['learning_page'] == page:
                    print(f"    {q['id']} {runs['앞'][q['id']]['tier']} → {runs['뒤'][q['id']]['tier']}  {q['question'][:50]}")
    print('\n## 합계')
    for name, count in total.items():
        print(f"  {name:<14}", ' '.join(f'{t[:3]} {count[t]:3d}' for t in ORDER))


if __name__ == '__main__':
    args = sys.argv[1:]
    main(args[0], '--parts' in args, int(args[args.index('--pages') + 1]) if '--pages' in args else None)
