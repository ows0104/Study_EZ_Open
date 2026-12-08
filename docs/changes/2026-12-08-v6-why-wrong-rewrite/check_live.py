"""운영 쓰기 뒤 확인(읽기만): 공개판의 선지 asset이 after/와 같고, 서버 코드로 모든 칸이 붙으며, 답면 이유가 새 글인지.

    python check_live.py 261207_06

배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv

load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from app.database import SessionLocal  # noqa: E402
from app.models.lectures import Asset  # noqa: E402
from app.models.root_learning import RootContent, RootControl  # noqa: E402
from app.root_learning import mcq as served  # noqa: E402
from app.storage import ObjectStorage  # noqa: E402

SOURCE = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-08-v6-why-wrong-rewrite\source')


def check(rid, store):
    meta = json.loads((SOURCE / rid / 'before' / 'meta.json').read_text(encoding='utf-8'))
    want = (SOURCE / rid / 'after' / 'root_mcq.json').read_bytes()
    subject, rev = meta['subject'], meta['revision']
    with SessionLocal() as db:
        db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
        assert db.get(RootControl, (subject, rid)).revision == rev, '공개판'
        asset = db.get(Asset, meta['assets']['root_mcq']['id'])
        assert store.get_bytes(asset.object_key) == want and asset.size_bytes == len(want), 'asset'
        row = db.get(RootContent, (subject, rid, rev))
        doc = SimpleNamespace(subject=subject, run_id=rid, revision=rev, document=row.document)
        new = json.loads(want)
        attached = notes = ordered = 0
        for q in row.document['bank_snapshot']['questions']:
            if (served.entry(db, doc, q) or [None])[0] == 'order':    # 순서형 나열은 순서 칸이 선지 자리다
                ordered += q['question_id'] in new['questions']
                continue
            answer = served.attach_answer(db, doc, q, {})
            if 'mcqWrongNotes' in answer:
                attached += 1
                mine = {w['id']: w['why_wrong'] for w in new['questions'][q['question_id']]['wrong']}
                assert {k: v['why'] for k, v in answer['mcqWrongNotes'].items()} == mine, q['question_id']
                notes += len(mine)
        key = asset.object_key.rsplit('/', 1)[-1]
        db.rollback()
    assert attached + ordered == len(new['questions']), '붙지 않는 칸이 있다'
    return {'runId': rid, 'key': key, 'attached': attached, 'orderedInstead': ordered, 'notes': notes}


if __name__ == '__main__':
    storage = ObjectStorage()
    for run_id in sys.argv[1:]:
        print(json.dumps(check(run_id, storage), ensure_ascii=False), flush=True)
