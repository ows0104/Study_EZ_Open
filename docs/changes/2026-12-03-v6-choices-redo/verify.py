"""운영 쓰기 전 확인(읽기만): 문서를 고치는 편에서, 고친 사본으로 바꿔도 학습 기록이 똑같이 계산되는지.

    python verify.py [편 ...]          # 기본: after/document.json이 있는 편

각 사용자의 실제 이벤트로 replay_tasks·내 중요도를 옛 문서와 새 문서에서 계산해 같아야 한다.
고친 문항에 걸린 이벤트 수와 개인 수정이 있는지도 센다. 배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from sqlalchemy import distinct, select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.root_learning import RootEvent  # noqa: E402
from app.root_learning import policy as policy_module  # noqa: E402
from app.root_learning.content import events_for  # noqa: E402
from app.root_learning.state import personal_tiers, replay_tasks  # noqa: E402

SOURCE = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-03-v6-choices-redo\source')
BEFORE, AFTER = os.environ.get('REDO_BEFORE', 'before'), os.environ.get('REDO_AFTER', 'after')


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def check(rid: str) -> dict:
    meta, summary = load(SOURCE / rid / BEFORE / 'meta.json'), load(SOURCE / rid / AFTER / 'summary.json')
    old, new = load(SOURCE / rid / BEFORE / 'document.json'), load(SOURCE / rid / AFTER / 'document.json')
    edited = set(summary['documentEdits'])
    tasks = {t['task_id'] for t in new['tasks'] if t['question_id'] in edited}
    now, pol = datetime.now(UTC), policy_module.configured_policy()
    with SessionLocal() as db:
        db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
        users = db.scalars(select(distinct(RootEvent.user_id)).where(RootEvent.subject == meta['subject'], RootEvent.run_id == rid)).all()
        events_checked = touching = 0
        for user in users:
            events = events_for(db, meta['subject'], rid, user)
            events_checked += len(events)
            touching += sum(1 for e in events if (edited | tasks) & set(json.dumps(e['payload'], ensure_ascii=False).replace('"', ' ').split()))
            assert replay_tasks(old, events, now, pol) == replay_tasks(new, events, now, pol), (rid, '기록 계산이 달라짐')
            assert personal_tiers(old, events, now) == personal_tiers(new, events, now), (rid, '내 중요도가 달라짐')
        db.rollback()
    return {'runId': rid, 'edited': sorted(edited), 'users': len(users), 'events': events_checked, 'eventsOnEdited': touching, 'recordsSame': True}


if __name__ == '__main__':
    runs = sys.argv[1:] or sorted(p.name for p in SOURCE.iterdir() if (p / AFTER / 'document.json').is_file())
    for run_id in runs:
        print(json.dumps(check(run_id), ensure_ascii=False), flush=True)
