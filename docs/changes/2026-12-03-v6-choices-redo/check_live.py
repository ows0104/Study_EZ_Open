"""운영 쓰기 뒤 확인(읽기만): DB·R2가 source/<편>/after/와 같고, 서버 코드로 선지가 붙으며, 고친 편의 기록이 그대로 계산되는지.

    python check_live.py [편 ...]

배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from sqlalchemy import distinct, select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.lectures import Asset  # noqa: E402
from app.models.root_generation import RootGeneration  # noqa: E402
from app.models.root_learning import RootContent, RootControl, RootEvent  # noqa: E402
from app.root_learning import policy as policy_module  # noqa: E402
from app.root_learning.content import events_for  # noqa: E402
from app.root_learning.light import stored  # noqa: E402
from app.root_learning.state import personal_tiers, replay_tasks  # noqa: E402
from app.storage import ObjectStorage  # noqa: E402
from studyez_contracts.roots import document_hash, mcq  # noqa: E402

SOURCE = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-03-v6-choices-redo\source')
BEFORE, AFTER = os.environ.get('REDO_BEFORE', 'before'), os.environ.get('REDO_AFTER', 'after')


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else None


def check(rid: str, store) -> dict:
    before, after = SOURCE / rid / BEFORE, SOURCE / rid / AFTER
    meta, old = load(before / 'meta.json'), load(before / 'document.json')
    want = load(after / 'document.json') or old
    subject, rev = meta['subject'], meta['revision']
    out = {'runId': rid, 'documentEdited': want is not old}
    with SessionLocal() as db:
        db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
        assert db.get(RootControl, (subject, rid)).revision == rev, '공개판'
        row = db.get(RootContent, (subject, rid, rev))
        assert row.document == want and row.digest == document_hash(want), 'root_content'
        assert row.light == stored(want), 'light'
        gen = db.get(RootGeneration, meta['generationId'])
        assert gen.result == (load(after / 'generation-result.json') or load(before / 'generation-result.json')), 'root_generation'
        assert gen.result['document'] == want and gen.result_digest == document_hash(gen.result), 'root_generation digest'
        for kind, m in meta['assets'].items():
            if m is None:
                continue
            asset = db.get(Asset, m['id'])
            body = ((after / f'{kind}.json') if (after / f'{kind}.json').exists() else (before / f'{kind}.json')).read_bytes()
            assert store.get_bytes(asset.object_key) == body and asset.size_bytes == len(body), (kind, asset.object_key)
            out[kind] = asset.object_key.rsplit('.', 2)[-2][-22:]
        live = json.loads(store.get_bytes(db.get(Asset, meta['assets']['root_mcq']['id']).object_key))
        questions = row.document['bank_snapshot']['questions']
        out['attached'] = sum(mcq.attachable_v2(live, rev, q) is not None for q in questions)
        assert out['attached'] == len(live['questions']), '붙지 않는 칸이 있다'
        out['twoOptions'] = sum(1 for q in questions if (r := mcq.attachable_v2(live, rev, q)) is not None and len(r['wrong']) == 1)
        if want is not old:
            now, pol = datetime.now(UTC), policy_module.configured_policy()
            users = db.scalars(select(distinct(RootEvent.user_id)).where(RootEvent.subject == subject, RootEvent.run_id == rid)).all()
            n = 0
            for user in users:
                events = events_for(db, subject, rid, user)
                n += len(events)
                assert replay_tasks(old, events, now, pol) == replay_tasks(row.document, events, now, pol), '기록'
                assert personal_tiers(old, events, now) == personal_tiers(row.document, events, now), '내 중요도'
            out['events'] = n
        db.rollback()
    return out


if __name__ == '__main__':
    storage = ObjectStorage()
    for run_id in sys.argv[1:] or sorted(p.name for p in SOURCE.iterdir() if (p / AFTER / 'root_mcq.json').is_file()):
        print(json.dumps(check(run_id, storage), ensure_ascii=False), flush=True)
