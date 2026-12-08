"""운영 쓰기: rewrite.py apply가 만든 source/<편>/after/root_mcq.json을 공개판의 선지 asset으로 넣는다.

    python write.py 261207_06

2026-12-03-v6-choices-redo/write.py의 asset 단계만. 문서·생성 기록은 건드리지 않는다.
새 R2 키(`….why-20261208.json`)에 올리고 asset 행의 키·크기만 바꾼다. 옛 R2 파일은 지우지 않는다
(되돌릴 때 키·크기만 되돌린다 — receipt.jsonl의 from). 쓰기 직전에 공개판·asset·파일이 before/와 같은지 본다.
끝나면 이 PC의 실행 폴더 선지 파일도 운영 값으로 맞춘다(옛 파일은 옆에 둔다).
배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import hashlib
import io
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\server\.env')
from app.database import SessionLocal  # noqa: E402
from app.models.lectures import Asset  # noqa: E402
from app.models.root_learning import RootContent, RootControl  # noqa: E402
from app.storage import ObjectStorage  # noqa: E402
from studyez_contracts.roots import mcq  # noqa: E402

RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
SOURCE = RUNS / '_development' / '2026-12-08-v6-why-wrong-rewrite' / 'source'
TAG = 'why-20261208'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def one(rid: str, store) -> dict:
    before, after = SOURCE / rid / 'before', SOURCE / rid / 'after'
    meta = load(before / 'meta.json')
    subject, revision, was = meta['subject'], meta['revision'], meta['assets']['root_mcq']
    body = (after / 'root_mcq.json').read_bytes()
    mcq.validate_v2(json.loads(body), load(before / 'document.json'))
    new_key = f'lectures/{subject}/{rid}/root_mcq/{revision}.{TAG}.json'
    log = {'runId': rid, 'revision': revision, 'status': 'written', 'at': datetime.now(UTC).isoformat()}
    with SessionLocal() as db:
        assert db.get(RootControl, (subject, rid)).revision == revision, '공개판이 바뀌었다'
        assert db.get(RootContent, (subject, rid, revision)).digest == meta['digest'], '공개 문서가 바뀌었다'
        asset = db.get(Asset, was['id'])
        if asset.object_key == new_key:
            log['status'] = 'already'
        else:
            assert asset.object_key == was['object_key'] and asset.size_bytes == was['size_bytes'], 'asset이 그사이 바뀌었다'
            assert store.get_bytes(asset.object_key) == (before / 'root_mcq.json').read_bytes(), '파일이 그사이 바뀌었다'
            store.upload_fileobj(io.BytesIO(body), new_key, content_type=asset.content_type or 'application/json')
            assert store.get_bytes(new_key) == body, '올린 파일 확인 실패'
            asset.object_key, asset.size_bytes = new_key, len(body)
            db.commit()
            log['asset'] = {'assetId': was['id'], 'from': {'object_key': was['object_key'], 'size_bytes': was['size_bytes']},
                            'to': {'object_key': new_key, 'size_bytes': len(body)}, 'sha256': hashlib.sha256(body).hexdigest()}
    local = RUNS / '_root-generation' / meta['generationId'] / 'mcq' / f'{revision}.json'
    if not local.exists():
        log['local'] = 'no local file'
    elif local.read_bytes() == body:
        log['local'] = 'already'
    elif local.read_bytes() != (before / 'root_mcq.json').read_bytes():
        log['local'] = 'local differs from production before — left alone'
    else:
        keep = local.with_name(f'before-{TAG}-{local.name}')
        if not keep.exists():
            shutil.copyfile(local, keep)
        local.write_bytes(body)
        log['local'] = 'synced'
    return log


if __name__ == '__main__':
    storage = ObjectStorage()
    for run_id in sys.argv[1:]:
        try:
            line = one(run_id, storage)
        except Exception as error:  # noqa: BLE001
            line = {'runId': run_id, 'status': 'failed', 'error': repr(error)[:400], 'at': datetime.now(UTC).isoformat()}
        with (Path(__file__).parent / 'receipt.jsonl').open('a', encoding='utf-8') as out:
            out.write(json.dumps(line, ensure_ascii=False) + '\n')
        print(json.dumps(line, ensure_ascii=False), flush=True)
