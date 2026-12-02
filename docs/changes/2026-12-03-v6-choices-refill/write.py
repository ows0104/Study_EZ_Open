"""운영 쓰기(사용자 2026-12-03 「네, 다시 붙이기」): refill.py build가 만든 after/root_mcq.json을 공개판의 선지 파일로 넣는다.

    python write.py 261201_03 [...]

용어 병기 제자리 수정(docs/changes/2026-12-02-v6-term-inplace)과 같은 방법이다: 새 R2 키(`….refill-20261203.json`)에 올리고
asset 행의 키·크기만 바꾼다. 옛 R2 파일은 지우지 않는다(되돌릴 때 키·크기만 되돌린다 — receipt.jsonl의 from).
러너 API(uploads/complete)는 쓰지 않는다 — 키가 바뀐 편에서는 같은 이름의 asset 행을 하나 더 만들려다 500으로 끝난다.
쓰기 직전에 공개판·문서·asset이 before/meta.json과 같은지 확인하고, 다르면 그 편은 멈춘다. 편마다 한 트랜잭션.
문서·판·등급·학습 기록은 읽기만 한다. 배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
import hashlib
import io
import json
import os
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
DEV = RUNS / '_development' / os.environ.get('REFILL_NAME', '2026-12-03-v6-choices-refill')
SUFFIX = '.refill-groups-20261203.json' if DEV.name.endswith('-groups') else '.refill-20261203.json'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def one(rid: str, store) -> dict:
    meta = load(DEV / rid / 'before' / 'meta.json')
    subject, revision, was = meta['subject'], meta['revision'], meta['asset']
    body = (DEV / rid / 'after' / 'root_mcq.json').read_bytes()
    document, merged, live = load(DEV / rid / 'before' / 'document.json'), json.loads(body), load(DEV / rid / 'before' / 'root_mcq.json')
    mcq.validate_v2(merged, document)
    assert all(merged['questions'][k] == v for k, v in live['questions'].items() if mcq.attachable_v2(live, revision, _q(document, k)) is not None), '있던 선지가 바뀌었다'
    new_key = f'lectures/{subject}/{rid}/root_mcq/{revision}{SUFFIX}'
    with SessionLocal() as db:
        assert db.get(RootControl, (subject, rid)).revision == revision, '공개판이 바뀌었다'
        assert db.get(RootContent, (subject, rid, revision)).digest == meta['digest'], '공개 문서가 바뀌었다'
        asset = db.get(Asset, was['id'])
        if asset.object_key == new_key:
            return {'runId': rid, 'status': 'already'}
        assert asset.object_key == was['object_key'] and asset.size_bytes == was['size_bytes'], '선지 asset이 그사이 바뀌었다'
        assert store.get_bytes(asset.object_key) == (DEV / rid / 'before' / 'root_mcq.json').read_bytes(), '선지 파일이 그사이 바뀌었다'
        store.upload_fileobj(io.BytesIO(body), new_key, content_type=asset.content_type or 'application/json')
        assert store.get_bytes(new_key) == body, '올린 파일 확인 실패'
        asset.object_key, asset.size_bytes = new_key, len(body)
        db.commit()
    # 로컬 실행 폴더의 선지 파일도 운영 값으로 맞춘다(옛 파일은 옆에 둔다)
    folder = RUNS / '_root-generation' / revision.removeprefix('auto-') / 'mcq'
    named, keep = folder / f'{revision}.json', folder / f'before-{SUFFIX[1:-5]}-{revision}.json'
    if named.exists() and not keep.exists():
        shutil.copyfile(named, keep)
    named.write_bytes(body)
    (folder / 'uploaded.json').write_text(json.dumps({'revision': revision, 'schema': merged.get('schema'), 'uploadedAt': datetime.now(UTC).isoformat()}), encoding='utf-8')
    return {'runId': rid, 'status': 'written', 'assetId': was['id'], 'from': {'object_key': was['object_key'], 'size_bytes': was['size_bytes']},
            'to': {'object_key': new_key, 'size_bytes': len(body)}, 'sha256': hashlib.sha256(body).hexdigest(), 'at': datetime.now(UTC).isoformat()}


def _q(document, qid):
    return next(q for q in document['bank_snapshot']['questions'] if q['question_id'] == qid)


if __name__ == '__main__':
    storage = ObjectStorage()
    for run_id in sys.argv[1:]:
        try:
            line = one(run_id, storage)
        except Exception as error:  # noqa: BLE001 — 한 편의 실패가 다른 편을 멈추지 않는다
            line = {'runId': run_id, 'status': 'failed', 'error': repr(error)[:400]}
        with (Path(__file__).parent / 'receipt.jsonl').open('a', encoding='utf-8') as out:
            out.write(json.dumps(line, ensure_ascii=False) + '\n')
        print(json.dumps({k: line[k] for k in ('runId', 'status', 'error') if k in line}, ensure_ascii=False), flush=True)
