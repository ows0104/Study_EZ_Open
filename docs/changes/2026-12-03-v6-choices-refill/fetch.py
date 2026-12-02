"""운영에서 읽기만: 공개판 문서와 선지(root_mcq) asset을 받아 runs/_development/2026-12-03-v6-choices-refill/<편>/<이름>/에 둔다.

    python fetch.py before            # 작업 원본
    python fetch.py live 261201_03    # 올린 뒤 확인용

배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.lectures import Asset  # noqa: E402
from app.models.root_learning import RootContent, RootControl  # noqa: E402
from app.storage import ObjectStorage  # noqa: E402
from studyez_contracts.roots import mcq  # noqa: E402

OUT = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development') / os.environ.get('REFILL_NAME', '2026-12-03-v6-choices-refill')   # 둘째 회차(묶음 문항)는 REFILL_NAME=…-groups
GROUPED = OUT.name.endswith('-groups')   # 첫 회차는 나눠 묻는 문항(묶음)을 세지 않았다
RUNS = ['261130_01', '261130_02', '261130_03', '261130_05', '261130_06', '261130_07', '261130_08', '261201_01', '261201_02', '261201_03',
        '261202_02', '261202_03', '261202_05', '261202_06', '261202_07']


def main(name, runs):
    store, total = ObjectStorage(), [0, 0]
    with SessionLocal() as db:
        db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
        for rid in runs:
            control = db.scalar(select(RootControl).where(RootControl.run_id == rid))
            subject, revision = control.subject, control.revision
            row = db.get(RootContent, (subject, rid, revision))
            asset = db.scalar(select(Asset).where(Asset.subject == subject, Asset.run_id == rid, Asset.kind == 'root_mcq',
                                                  Asset.filename == f'{revision}.json'))
            folder = OUT / rid / name
            assert name != 'before' or not (folder / 'meta.json').exists(), f'{folder}: 작업 원본이 이미 있다 — 덮어쓰지 않는다'
            folder.mkdir(parents=True, exist_ok=True)
            (folder / 'document.json').write_text(json.dumps(row.document, ensure_ascii=False), encoding='utf-8')
            body = store.get_bytes(asset.object_key) if asset is not None else b''
            (folder / 'root_mcq.json').write_bytes(body)
            data = json.loads(body) if body else {'questions': {}}
            able = [q for q in row.document['bank_snapshot']['questions'] if mcq.eligible(q) and (GROUPED or not mcq.groups(q))]
            have = [q for q in able if mcq.attachable_v2(data, revision, q) is not None]
            meta = {'subject': subject, 'runId': rid, 'revision': revision, 'digest': row.digest, 'pipeline': row.document.get('generation_policy'),
                    'asset': asset and {'id': asset.id, 'object_key': asset.object_key, 'size_bytes': asset.size_bytes, 'uploaded_at': str(asset.uploaded_at)},
                    'eligible': len(able), 'attached': len(have), 'missing': [q['question_id'] for q in able if q not in have],
                    'groupedMissing': [q['question_id'] for q in able if q not in have and mcq.groups(q)]}
            (folder / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
            total[0] += len(able)
            total[1] += len(have)
            print(rid, revision[-8:], f"{len(have)}/{len(able)}", row.document.get('title', '')[:30], flush=True)
        db.rollback()
    print('합계', total, flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:] or RUNS)
