"""운영에서 읽기만: 공개판 문서·선지 asset을 runs/_development/2026-12-08-v6-why-wrong-rewrite/source/<편>/<이름>/에 둔다.

    python fetch.py before [편 ...]     # 작업 원본(있으면 덮어쓰지 않는다)
    python fetch.py live [편 ...]       # 쓴 뒤 확인용

2026-12-03-v6-choices-redo/fetch.py와 같은 꼴. 과목은 편마다 공개판 제어 행에서 찾는다.
배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.lectures import Asset  # noqa: E402
from app.models.root_generation import RootGeneration  # noqa: E402
from app.models.root_learning import RootContent, RootControl  # noqa: E402
from app.storage import ObjectStorage  # noqa: E402

OUT = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-08-v6-why-wrong-rewrite\source')
RUNS = ['261207_06', '261130_05', '261203_06']


def main(name, runs):
    store = ObjectStorage()
    for rid in runs:
        with SessionLocal() as db:
            db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
            controls = db.scalars(select(RootControl).where(RootControl.run_id == rid)).all()
            assert len(controls) == 1, f'{rid}: 공개판 제어 행 {len(controls)}개'
            subject, revision = controls[0].subject, controls[0].revision
            row = db.get(RootContent, (subject, rid, revision))
            gen = db.get(RootGeneration, revision.removeprefix('auto-'))
            folder = OUT / rid / name
            assert not name.startswith('before') or not (folder / 'meta.json').exists(), f'{folder}: 작업 원본이 이미 있다'
            folder.mkdir(parents=True, exist_ok=True)
            meta = {'subject': subject, 'runId': rid, 'revision': revision, 'digest': row.digest, 'generationId': gen.id if gen else None, 'assets': {}}
            (folder / 'document.json').write_text(json.dumps(row.document, ensure_ascii=False), encoding='utf-8')
            asset = db.scalar(select(Asset).where(Asset.subject == subject, Asset.run_id == rid, Asset.kind == 'root_mcq',
                                                  Asset.filename == f'{revision}.json'))
            if asset is not None:
                body = store.get_bytes(asset.object_key)
                (folder / 'root_mcq.json').write_bytes(body)
                meta['assets']['root_mcq'] = {'id': asset.id, 'object_key': asset.object_key, 'size_bytes': asset.size_bytes,
                                              'uploaded_at': str(asset.uploaded_at), 'content_type': asset.content_type, 'bytes': len(body)}
            (folder / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
            print(rid, subject, revision[-12:], meta['assets'].get('root_mcq', {}).get('object_key', 'NO root_mcq'), flush=True)
            db.rollback()


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:] or RUNS)
