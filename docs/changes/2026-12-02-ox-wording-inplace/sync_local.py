"""운영 쓰기 뒤: 로컬 runs/_root-generation/<gid>/v6/result.json을 운영 값(after/)으로 맞춘다. 옛 파일은 남긴다.

제자리 수정은 운영만 고치므로, 안 맞추면 그 강의의 다음 보강·채우기에서 승계 검사가 어긋난다.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
WORK = ROOT / '_development' / '2026-12-02-ox-wording-inplace'

for rid in sys.argv[1:]:
    meta = json.loads((WORK / rid / 'before/meta.json').read_text(encoding='utf-8'))
    local = ROOT / '_root-generation' / meta['generationId'] / 'v6' / 'result.json'
    before = json.loads((WORK / rid / 'before/generation-result.json').read_text(encoding='utf-8'))
    after_path = WORK / rid / 'after/generation-result.json'
    now = json.loads(local.read_text(encoding='utf-8'))
    if now == json.loads(after_path.read_text(encoding='utf-8')):
        print(rid, 'already')
        continue
    assert now == before, (rid, '로컬 result.json이 쓰기 전 운영 값과 다르다 — 손대지 않는다')
    shutil.copyfile(local, local.with_name('result.before-ox-20261202.json'))
    shutil.copyfile(after_path, local)
    print(rid, 'synced', local)
