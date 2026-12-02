"""운영 쓰기 뒤 확인(읽기만): DB·R2가 after/ 사본과 같고, 운영 문서로 계산한 기록이 옛 문서와 같은지."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from sqlalchemy import distinct, select

from app.database import SessionLocal
from app.models.lectures import Asset
from app.models.root_generation import RootGeneration
from app.models.root_learning import RootContent, RootControl, RootEvent
from app.root_learning import policy as policy_module
from app.root_learning.content import events_for
from app.root_learning.light import stored
from app.root_learning.state import personal_tiers, replay_tasks
from app.storage import ObjectStorage
from studyez_contracts.roots import document_hash

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-02-v6-cover-regrade')


def load(p):
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None


def moved(old, new):
    """등급이 달라진 문항의 문항·과제·방향·목표 ID. 이들의 목표 숙련도·복습 간격·다음 복습일은 등급을 따라 달라진다(의도한 변화)."""
    was = {q['question_id']: q['tier'] for q in old['bank_snapshot']['questions']}
    ids = {q['question_id'] for q in new['bank_snapshot']['questions'] if q['tier'] != was[q['question_id']]}
    out = set(ids)
    for t in new['tasks']:
        if t['question_id'] in ids:
            out |= {t['task_id'], t['direction_id'], 'T' + t['question_id'][1:]}
    return out


def records(document, events, now, pol, skip=frozenset()):
    """기록 계산에서 일부러 바꾸는 것을 뺀 나머지와, important인 목표.

    빼는 것: 목표의 `important`(목표 중요도 근거가 있는가)와 그 합계, 그리고 등급이 달라진 문항(`skip`)의 줄.
    남는 것(등급이 그대로인 문항의 숙련도·복습일·학습 여부)은 앞뒤가 같아야 한다."""
    rows, *rest = replay_tasks(document, events, now, pol)
    flagged = {r['id'] for r in rows if r['important']}

    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if k not in ('important', 'importantUnseen') and k not in skip}
        if isinstance(o, (list, tuple)):
            return [strip(x) for x in o if not (isinstance(x, dict) and x.get('id') in skip)]
        return o
    return strip([rows, *rest]), flagged


def check(db, store, rid):
    meta = load(WORK / rid / 'before/meta.json')
    after, old = load(WORK / rid / 'after/document.json'), load(WORK / rid / 'before/document.json')
    subject, rev = meta['subject'], meta['revision']
    out = {'runId': rid}
    assert db.get(RootControl, (subject, rid)).revision == rev, '공개판'
    row = db.get(RootContent, (subject, rid, rev))
    assert row.document == after and row.digest == document_hash(after), 'root_content'
    assert row.light == stored(after), 'light'
    gen = db.get(RootGeneration, meta['generationId'])
    assert gen.result['document'] == after and gen.result_digest == document_hash(gen.result), 'root_generation'
    for kind, m in meta['assets'].items():
        if m is None:
            continue
        asset = db.get(Asset, m['id'])
        want = (WORK / rid / f'after/{kind}.json').read_bytes()
        got = store.get_bytes(asset.object_key)
        assert got == want and asset.size_bytes == len(want), (kind, asset.object_key)
        out[kind] = asset.object_key.rsplit('/', 1)[-1]
    now, pol = datetime.now(timezone.utc), policy_module.configured_policy()
    users = db.scalars(select(distinct(RootEvent.user_id)).where(RootEvent.subject == subject, RootEvent.run_id == rid)).all()
    n = 0
    for user in users:
        events = events_for(db, subject, rid, user)
        n += len(events)
        skip = moved(old, row.document)
        assert records(old, events, now, pol, skip)[0] == records(row.document, events, now, pol, skip)[0], '기록'
        assert personal_tiers(old, events, now) == personal_tiers(row.document, events, now), '내 중요도'
    out['events'] = n
    return out


if __name__ == '__main__':
    store = ObjectStorage()
    with SessionLocal() as db:
        db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
        for rid in sys.argv[1:]:
            print(json.dumps(check(db, store, rid), ensure_ascii=False), flush=True)
        db.rollback()
