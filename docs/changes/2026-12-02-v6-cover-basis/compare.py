"""공개된 v6 실행 폴더의 등급을 cover-basis/1 앞뒤로 센다(읽기 전용). 쓰는 것은 없다.

    PYTHONPATH=. python docs/changes/2026-12-02-v6-cover-basis/compare.py <runs/_root-generation 폴더>

`--stamp`: 글자가 「족보」인 도장을 1점으로 셌을 때(아직 넣지 않은 안)도 같이 보인다.
"""
import collections
import copy
import glob
import json
import sys

from studyez_contracts.roots import generation_v6 as v6

ORDER = ['Essential', 'Core', 'Important', 'Optional']


def load(d):
    read = lambda p: json.load(open(p, encoding='utf-8'))   # noqa: E731
    result = read(d + '/v6/result.json')
    m = result['manifest']['v6']
    return result['document']['title'], m['questions'], m['examItems'], m.get('marked'), m.get('cover') or {}, m.get('writerMarks') or []


def exam_stamp(questions, cover, marks):
    """「족보」 도장이 붙은 내용을 묻는 문항에 0.5점을 더 준다(writer_remark는 v6 문항이 쓰지 않는 0.5점 종류)."""
    pages = {m['id']: m['page'] for m in marks if '족보' in (m.get('label') or '')}
    qs = copy.deepcopy(questions)
    by = {q['id']: q for q in qs}
    for mark in cover.get('marks') or []:
        if mark.get('id') in pages and str(mark.get('what') or '').strip():
            for i in mark.get('asked_by') or []:
                if i in by and not any(e['kind'] == 'writer_remark' for e in by[i]['emphasis']):
                    by[i]['emphasis'].append({'kind': 'writer_remark', 'page': pages[mark['id']]})
    return qs


def main(root, stamp):
    total = collections.defaultdict(collections.Counter)
    for d in sorted(glob.glob(root + '/*/')):
        try:
            title, qs, items, marked, cover, marks = load(d.replace('\\', '/').rstrip('/'))
        except (OSError, KeyError, ValueError):
            continue
        runs = {'앞': v6.tiers(qs, items, marked), '뒤': v6.tiers(qs, items, marked, cover=cover, marks=marks)}
        if stamp:
            runs['뒤+족보 도장 1점'] = v6.tiers(exam_stamp(qs, cover, marks), items, marked, cover=cover, marks=marks)
        print(f"\n## {title} ({len(qs)}문항{', 족집게형' if marked else ''})")
        for name, rows in runs.items():
            count = collections.Counter(r['tier'] for r in rows.values())
            total[name] += count
            up = [i for i in rows if ORDER.index(rows[i]['tier']) < ORDER.index(runs['앞'][i]['tier'])]
            print(f"  {name:<12}", ' '.join(f'{t[:3]} {count[t]:3d}' for t in ORDER), f' 오른 문항 {len(up)}')
        kinds = collections.Counter(b['kind'] for i, r in runs['뒤'].items() for b in r['basis'][len(runs['앞'][i]['basis']):])
        print('  더한 근거', dict(kinds))
    print('\n## 합계')
    for name, count in total.items():
        print(f"  {name:<12}", ' '.join(f'{t[:3]} {count[t]:3d}' for t in ORDER))


if __name__ == '__main__':
    main(sys.argv[1], '--stamp' in sys.argv)
