"""v6 최초 출제 결과를 센다. 모델 호출 없음.

    python measure.py <v6 out 폴더> [<v5 bank.json>]
"""
import json, re, sys
from collections import Counter
from pathlib import Path

out = Path(sys.argv[1])
qs = json.loads((out / 'questions.json').read_bytes().decode('utf-8-sig'))['questions']
index = json.loads((out / 'exam-items.json').read_text(encoding='utf-8'))
items = [i for s in index['sources'] for i in s['items']]
own = [i['item_id'] for i in items if i['own']]
pages = next(s for s in json.loads((out / 'input.json').read_text(encoding='utf-8'))['sources'] if s['source_id'] == 'S1')['page_count']


def units(q):
    if q['format'] == 'cloze': return len(re.findall(r'\{[^{}]+\}', q['question']))
    return len(q['answers'])


def dist(values):
    c = Counter(values)
    return ' '.join(f'{k}:{c[k]}' for k in sorted(c))


print('문항', len(qs), '| 형식', dist(q['format'] for q in qs))
print('답 단위 수 분포', dist(units(q) for q in qs))
long = [q for q in qs if units(q) >= 6]
print('답 단위 6개 이상', len(long), [q['id'] for q in long])
basic = sorted(len(q['answers'][0]) for q in qs if q['format'] == 'basic' and q['answers'])
if basic: print('basic 답 글자 수: 중앙', basic[len(basic) // 2], '최대', basic[-1], '| 40자 넘는 것', sum(1 for n in basic if n > 40))
ids = [q['id'] for q in qs]
pos = {i: n for n, i in enumerate(ids)}
with_pre = [q for q in qs if q['prerequisites']]
bad = [(q['id'], p) for q in qs for p in q['prerequisites'] if p not in pos]
late = [(q['id'], p) for q in qs for p in q['prerequisites'] if p in pos and pos[p] > pos[q['id']]]
print('prerequisites 적은 문항', len(with_pre), '| 없는 id', bad, '| 뒤에 있는 선행', late)
cited = Counter(e for q in qs for e in q['exam'])
unknown = sorted(e for e in cited if e not in {i['item_id'] for i in items})
missing = [i for i in own if i not in cited]
print(f'올해 교수 족보 {len(own)}문항 중 근거로 든 것 {len(own) - len(missing)} | 안 든 것', missing, '| 색인에 없는 id', unknown)
print('exam 근거를 단 문항', sum(1 for q in qs if q['exam']), '| forecast', sum(1 for q in qs if q['forecast']), '| image', sum(1 for q in qs if q['image']))
used = Counter(q['learning_page'] for q in qs)
print('쪽 없음(null)', used.get(None, 0), '| 문항 0개인 S1 쪽', [p for p in range(1, pages + 1) if p not in used])
order = [q['learning_page'] for q in qs if q['learning_page']]
print('쪽 순서를 거스른 자리', sum(1 for a, b in zip(order, order[1:]) if b < a))
both = sum(1 for q in qs if re.search(r'[가-힣]', q['question'] + ' '.join(q['answers'])) and re.search(r'[A-Za-z]{3}', q['question'] + ' '.join(q['answers'])))
print('한글·영어가 함께 있는 문항', both)
if len(sys.argv) > 2:
    v5 = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))['bank']['questions']
    print('--- v5 같은 강의: 문항', len(v5), '| 형식', dist(q['format'] for q in v5), '| 답 단위', dist(len(q['answer_units']) for q in v5),
          '| prerequisites 적은 문항', sum(1 for q in v5 if q['prerequisites']))
