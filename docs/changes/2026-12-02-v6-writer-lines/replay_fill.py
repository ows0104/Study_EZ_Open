"""05 사본에서 채우기 단계만 새 코드로 다시 돌리고(모델 1회), 등급을 앞뒤로 센다. 운영·원본 실행 폴더는 건드리지 않는다."""
import collections
import json
import sys
from pathlib import Path

from runner import root_v6
from studyez_contracts.roots import generation_v6 as v6

out = Path(sys.argv[1])
packet = json.loads((out / 'packet.json').read_text(encoding='utf-8'))
job = root_v6.Run(packet, out)
job.work.mkdir(parents=True, exist_ok=True)
job.prepare()
print('lines', len(job.lines), sum(len(x['texts']) for x in job.lines), flush=True)
base = job.author()
print('author', len(base), flush=True)
job.cover = {}
new = job.fill(base)
questions = job.check(base + new)
T = ['Essential', 'Core', 'Important', 'Optional']
with_lines = v6.tiers(questions, job.items, job.marked, cover=job.cover, marks=job.marks, lines=job.lines)
without = v6.tiers(questions, job.items, job.marked, cover=job.cover, marks=job.marks)
count = lambda rows: [collections.Counter(r['tier'] for r in rows.values())[t] for t in T]   # noqa: E731
report = {'questions': len(questions), 'filled': len(new), 'stage': job.stages.get('fill'),
          'without_lines': count(without), 'with_lines': count(with_lines),
          'moved': [{'id': q['id'], 'page': q['learning_page'], 'from': without[q['id']]['tier'], 'to': with_lines[q['id']]['tier'],
                     'question': q['question'][:80], 'answers': q['answers']} for q in questions if without[q['id']]['tier'] != with_lines[q['id']]['tier']],
          'cover_lines': job.cover.get('lines')}
(out / 'replay-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({k: report[k] for k in ('questions', 'filled', 'without_lines', 'with_lines')}, ensure_ascii=False), flush=True)
print('ALL-DONE', flush=True)
