"""운영 쓰기(사용자 2026-12-03 「네, 진행해」): apply.py가 만든 source/<편>/after/를 공개판에 그대로 넣는다.

    python write.py 261202_03 [...]

단계마다 한 트랜잭션(pooler가 여러 MB 묶음 쓰기를 끊는다). 다시 돌리면 끝난 단계는 건너뛴다.
1. asset(root_mcq, 고친 편은 root_order도): 새 R2 키(`….redo-20261203.json`)에 올리고 asset 행의 키·크기만 바꾼다.
   옛 R2 파일은 지우지 않는다(되돌릴 때 키·크기만 되돌린다 — receipt.jsonl의 from).
2. 정답 글을 고친 편만 — root_content: document·digest·light. 판·과제·문항 ID는 그대로라 기록은 task_id로 이어진다.
3. 정답 글을 고친 편만 — root_generation: result와 result_digest(보강·교체 검사가 공개판과 견준다).
쓰기 직전에 공개판·문서·asset·파일이 before/와 같은지 확인하고, 다르면 그 편은 멈춘다.
끝나면 이 PC의 실행 폴더(`runs/_root-generation/<gid>`)의 선지 파일·result.json도 운영 값으로 맞춘다(옛 파일은 옆에 둔다).
배포본 worktree의 server/에서 `PYTHONPATH=".;.."`와 메인 server/.venv로 돈다."""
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
from app.models.root_generation import RootGeneration  # noqa: E402
from app.models.root_learning import RootContent, RootControl  # noqa: E402
from app.root_learning.light import stored  # noqa: E402
from app.storage import ObjectStorage  # noqa: E402
from studyez_contracts.roots import document_hash, mcq  # noqa: E402

RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
SOURCE = RUNS / '_development' / '2026-12-03-v6-choices-redo' / 'source'
TAG = os.environ.get('REDO_TAG', 'redo-20261203')
BEFORE, AFTER = os.environ.get('REDO_BEFORE', 'before'), os.environ.get('REDO_AFTER', 'after')     # 둘째 회차: before2 · after2 · redo2-20261203


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else None


def one(rid: str, store) -> dict:
    before, after = SOURCE / rid / BEFORE, SOURCE / rid / AFTER
    meta = load(before / 'meta.json')
    subject, revision = meta['subject'], meta['revision']
    doc, result = load(after / 'document.json'), load(after / 'generation-result.json')
    assert (doc is None) == (result is None)
    final = doc or load(before / 'document.json')
    mcq.validate_v2(load(after / 'root_mcq.json'), final)
    log = {'runId': rid, 'revision': revision, 'status': 'written', 'assets': {}, 'at': datetime.now(UTC).isoformat()}

    for kind in ('root_mcq', 'root_order'):
        path = after / f'{kind}.json'
        if not path.exists():
            continue
        was, body = meta['assets'][kind], path.read_bytes()
        new_key = f'lectures/{subject}/{rid}/{kind}/{revision}.{TAG}.json'
        with SessionLocal() as db:
            assert db.get(RootControl, (subject, rid)).revision == revision, '공개판이 바뀌었다'
            asset = db.get(Asset, was['id'])
            if asset.object_key == new_key:
                log['assets'][kind] = 'already'
                continue
            assert db.get(RootContent, (subject, rid, revision)).digest == meta['digest'], '공개 문서가 바뀌었다'
            assert asset.object_key == was['object_key'] and asset.size_bytes == was['size_bytes'], f'{kind} asset이 그사이 바뀌었다'
            assert store.get_bytes(asset.object_key) == (before / f'{kind}.json').read_bytes(), f'{kind} 파일이 그사이 바뀌었다'
            store.upload_fileobj(io.BytesIO(body), new_key, content_type=asset.content_type or 'application/json')
            assert store.get_bytes(new_key) == body, '올린 파일 확인 실패'
            asset.object_key, asset.size_bytes = new_key, len(body)
            db.commit()
        log['assets'][kind] = {'assetId': was['id'], 'from': {'object_key': was['object_key'], 'size_bytes': was['size_bytes']},
                               'to': {'object_key': new_key, 'size_bytes': len(body)}, 'sha256': hashlib.sha256(body).hexdigest()}

    if doc is not None:
        new_digest, new_result_digest = document_hash(doc), document_hash(result)
        with SessionLocal() as db:
            assert db.get(RootControl, (subject, rid)).revision == revision, '공개판이 바뀌었다'
            row = db.get(RootContent, (subject, rid, revision))
            if row.digest == new_digest:
                log['content'] = 'already'
            else:
                assert row.digest == meta['digest'], '공개 문서가 바뀌었다'
                row.document, row.digest, row.light = doc, new_digest, stored(doc)
                db.commit()
                log['content'] = {'digestBefore': meta['digest'], 'digestAfter': new_digest}
        with SessionLocal() as db:
            gen = db.get(RootGeneration, meta['generationId'])
            if gen.result_digest == new_result_digest:
                log['generation'] = 'already'
            else:
                assert gen.result_digest == meta['resultDigest'], '생성 기록이 바뀌었다'
                gen.result, gen.result_digest = result, new_result_digest
                db.commit()
                log['generation'] = {'digestBefore': meta['resultDigest'], 'digestAfter': new_result_digest}

    log['local'] = sync_local(rid, meta)
    return log


def sync_local(rid: str, meta: dict) -> dict:
    """이 PC의 실행 폴더를 운영 값으로. 쓰기 전 운영 값과 다른 로컬 파일은 손대지 않고 그렇게 적는다."""
    before, after = SOURCE / rid / BEFORE, SOURCE / rid / AFTER
    folder, revision, out = RUNS / '_root-generation' / meta['generationId'], meta['revision'], {}
    pairs = [(folder / 'mcq' / f'{revision}.json', 'root_mcq.json'), (folder / 'order' / f'{revision}.json', 'root_order.json'),
             (folder / 'v6' / 'result.json', 'generation-result.json')]
    for local, name in pairs:
        if not (after / name).exists():
            continue
        same = (lambda a, b: json.loads(a) == json.loads(b)) if name == 'generation-result.json' else (lambda a, b: a == b)
        want = (after / name).read_bytes()
        if not local.exists():
            out[name] = 'no local file'
        elif same(local.read_bytes(), want):
            out[name] = 'already'
        elif not same(local.read_bytes(), (before / name).read_bytes()):
            out[name] = 'local differs from production before — left alone'
        else:
            # 옆에 두는 옛 파일의 이름은 앞선 작업들과 같은 꼴: mcq/before-<표>-<판>.json, v6/result.before-<표>.json
            keep = local.with_name(f'result.before-{TAG}.json' if name == 'generation-result.json' else f'before-{TAG}-{local.name}')
            if not keep.exists():
                shutil.copyfile(local, keep)
            local.write_bytes(want)
            out[name] = 'synced'
            if name == 'root_mcq.json':
                (local.parent / 'uploaded.json').write_text(json.dumps({'revision': revision, 'schema': json.loads(want).get('schema'),
                                                                         'uploadedAt': datetime.now(UTC).isoformat()}), encoding='utf-8')
    return out


if __name__ == '__main__':
    storage = ObjectStorage()
    for run_id in sys.argv[1:]:
        try:
            line = one(run_id, storage)
        except Exception as error:  # noqa: BLE001 — 한 편의 실패가 다른 편을 멈추지 않는다
            line = {'runId': run_id, 'status': 'failed', 'error': repr(error)[:400], 'at': datetime.now(UTC).isoformat()}
        with (Path(__file__).parent / 'receipt.jsonl').open('a', encoding='utf-8') as out:
            out.write(json.dumps(line, ensure_ascii=False) + '\n')
        print(json.dumps({k: line[k] for k in ('runId', 'status', 'error', 'local') if k in line}, ensure_ascii=False), flush=True)
