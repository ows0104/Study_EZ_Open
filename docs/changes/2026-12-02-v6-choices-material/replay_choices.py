"""v6 선지 단계만 다시 돌려 건너뜀을 센다. 공개판·원본 실행 폴더는 읽기만 한다."""
import json
import sys
from collections import Counter
from pathlib import Path

from runner import root_v6
from runner.root_front import read

src, out = Path(sys.argv[1]), Path(sys.argv[2])
packet = read(out / 'packet.json')
r = root_v6.Run(packet, out)
r.prepare()
base = r.author()
r.cover = {}
new = r.fill(base) or []
qs = r.check(base + new)
block = root_v6.Run(packet, src).block_pool()          # 재료는 실제 runs에서
r.block_pool = lambda: block
print('block lectures', len(block['lectures']), 'facts', sum(len(x['facts']) for x in block['lectures']), flush=True)
chosen = r.choices(qs)
st = r.stages['choices']
by = {q['id']: q for q in qs}
src_count = Counter(w['from'] for c in chosen.values() for w in c['wrong'].values())
summary = {'targets': st['targets'], 'attached': st['attached'], 'skipped': len(st['skipped']), 'dropped': len(st['dropped']),
           'wrongPerQuestion': dict(Counter(len(c['wrong']) for c in chosen.values())), 'from': dict(src_count),
           'duration_ms': st.get('duration_ms'), 'attempt': st.get('attempt')}
print(json.dumps(summary, ensure_ascii=False), flush=True)
(out / 'replay-summary.json').write_text(json.dumps({'summary': summary, 'skipped': st['skipped'], 'dropped': st['dropped'], 'chosen': chosen}, ensure_ascii=False, indent=1), encoding='utf-8')
