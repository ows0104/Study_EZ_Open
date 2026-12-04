"""운영에서 읽기만: 공개판 문서·생성 기록·선지/순서/근거 asset을 runs/_development/2026-12-03-v6-choices-redo/source/<편>/<이름>/에 둔다.

    python fetch.py list               # 이 과목의 공개판 목록(어느 길로 만든 판인지)
    python fetch.py before [편 ...]     # 작업 원본(있으면 덮어쓰지 않는다)
    python fetch.py live [편 ...]       # 쓴 뒤 확인용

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

SUBJECT = '생식성장발달 1'
OUT = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-03-v6-choices-redo\source')
RUNS = ['261130_01', '261130_02', '261130_03', '261130_05', '261130_06', '261130_07', '261130_08', '261201_01', '261201_02', '261201_03',
        '261202_02', '261202_03', '261202_05', '261202_06', '261202_07']


def listing():
    with SessionLocal() as db:
        db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
        for control in db.scalars(select(RootControl).where(RootControl.subject == SUBJECT).order_by(RootControl.run_id)):
            gen = db.get(RootGeneration, (control.revision or '').removeprefix('auto-'))
            policy = ((gen.result or {}).get('manifest') or {}).get('policy') if gen else None
            v6 = bool(gen and ((gen.result or {}).get('manifest') or {}).get('v6'))
            print(control.run_id, control.revision, 'v6' if v6 else '-', policy, 'listed' if control.run_id in RUNS else 'NOT IN RUNS', flush=True)
        db.rollback()


def main(name, runs):
    store = ObjectStorage()
    for rid in runs:                       # 편마다 새 연결: 큰 행을 여럿 읽다 보면 pooler가 끊는다
        with SessionLocal() as db:
            db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
            control = db.scalar(select(RootControl).where(RootControl.run_id == rid, RootControl.subject == SUBJECT))
            subject, revision = control.subject, control.revision
            row = db.get(RootContent, (subject, rid, revision))
            gen = db.get(RootGeneration, revision.removeprefix('auto-'))
            folder = OUT / rid / name
            assert not name.startswith('before') or not (folder / 'meta.json').exists(), f'{folder}: 작업 원본이 이미 있다 — 덮어쓰지 않는다'
            folder.mkdir(parents=True, exist_ok=True)
            meta = {'subject': subject, 'runId': rid, 'revision': revision, 'digest': row.digest, 'generationId': gen.id if gen else None,
                    'resultDigest': gen.result_digest if gen else None,
                    'resultDocumentIsPublished': bool(gen and gen.result and gen.result.get('document') == row.document), 'assets': {}}
            (folder / 'document.json').write_text(json.dumps(row.document, ensure_ascii=False), encoding='utf-8')
            if gen and gen.result is not None:
                (folder / 'generation-result.json').write_text(json.dumps(gen.result, ensure_ascii=False), encoding='utf-8')
            for kind in ('root_mcq', 'root_order', 'root_evidence'):
                asset = db.scalar(select(Asset).where(Asset.subject == subject, Asset.run_id == rid, Asset.kind == kind, Asset.filename == f'{revision}.json'))
                if asset is None:
                    meta['assets'][kind] = None
                    continue
                body = store.get_bytes(asset.object_key)
                (folder / f'{kind}.json').write_bytes(body)
                meta['assets'][kind] = {'id': asset.id, 'object_key': asset.object_key, 'size_bytes': asset.size_bytes,
                                        'uploaded_at': str(asset.uploaded_at), 'content_type': asset.content_type, 'bytes': len(body)}
            (folder / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
            print(rid, revision[-8:], 'resultIsPublished', meta['resultDocumentIsPublished'],
                  {k: (v and v['object_key'].rsplit('.', 2)[-2][-24:]) for k, v in meta['assets'].items()}, flush=True)
            db.rollback()


if __name__ == '__main__':
    if sys.argv[1] == 'list':
        listing()
    else:
        main(sys.argv[1], sys.argv[2:] or RUNS)
