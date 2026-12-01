"""Frozen input download, authoring subprocess and idempotent publication."""
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from http.client import IncompleteRead
from urllib.error import HTTPError
from uuid import uuid4
import urllib.parse
import urllib.request
from studyez_contracts.roots.automation import packet_hash, validate_result
from .subprocesses import run_forwarded
from studyez_contracts.roots import document_hash
from studyez_contracts.roots.parallel import is_v2_source


def frozen_source(path, url, source):
    """Reuse only an exact immutable copy; transient fetch failures precede models."""
    if path.exists():
        body=path.read_bytes()
    else:
        for attempt in range(3):
            try:
                # Never forward the API's runner token to signed object storage.
                with urllib.request.urlopen(urllib.request.Request(url),timeout=120) as response:
                    body=response.read(source['sizeBytes']+1)
                break
            except (OSError,IncompleteRead) as error:
                if isinstance(error,HTTPError) and error.code!=429 and not 500<=error.code<600:raise
                if attempt==2:raise
                time.sleep(0.25*(2**attempt))
    if len(body)!=source['sizeBytes'] or hashlib.sha256(body).hexdigest()!=source['sha256']:
        raise ValueError('자동출제 원본 사본 지문 불일치 — 보관본을 덮어쓰지 않고 보류합니다.')
    if not path.exists():
        temporary=path.with_name(path.name+'.'+uuid4().hex+'.download')
        temporary.write_bytes(body)
        if path.exists() and path.read_bytes()!=body:raise ValueError('동시에 저장된 원본 사본이 다릅니다.')
        temporary.replace(path)
    return path

def completed_result(out,packet):
    """Reuse a completed revision after a code upgrade without resetting any calls."""
    payload=json.loads((out/'result.json').read_text(encoding='utf-8'))
    validate_result(payload,packet)
    ledger=json.loads((out/'ledger.json').read_text(encoding='utf-8'));meta=payload['manifest']
    budget='addRounds'if meta.get('pipelineVersion')in('root-generation/3','root-generation/4','root-generation/5')else'repairRounds'  # /3, /4 and /5 record add rounds (/5: always 0), not repair rounds
    if ledger.get('identity')!=meta['runtimeHash']or ledger.get(budget)!=meta[budget]:
        raise ValueError('완료 결과의 원래 실행 지문/상한이 다릅니다.')
    if meta.get('normalizationRecoveries',[])!=ledger.get('normalizationRecoveries',[]):raise ValueError('초기 지도 재검증 이력이 다릅니다.')
    if ledger.get('normalizationRecoveries'):
        if json.loads((out/'normalize.recovery.json').read_text(encoding='utf-8'))!=ledger['normalizationRecoveries'][0]:raise ValueError('초기 지도 재검증 증거가 다릅니다.')
    for stage in meta['stages']:
        name=stage['name'];entry=ledger.get('stages',{}).get(name)
        if entry!={k:v for k,v in stage.items()if k!='name'}:raise ValueError('완료 결과의 원래 단계 이력이 다릅니다.')
        if entry['status']=='blocked':
            if json.loads((out/(name+'.blocked.json')).read_text(encoding='utf-8'))!=entry['blockedReport']:raise ValueError('검수 보류 기록 불일치')
            continue
        value=json.loads((out/(name+'.json')).read_text(encoding='utf-8'))
        if document_hash(value)!=entry['outputHash']:raise ValueError('완료 단계 사본이 다릅니다.')
        usage=json.loads((out/(name+'.usage.json')).read_text(encoding='utf-8'))
        if 'usageHash'in entry and document_hash(usage)!=entry['usageHash']:raise ValueError('사용량 증거가 다릅니다.')
        if 'rawOutputHash'in entry:
            raw=json.loads((out/(name+'.raw.json')).read_text(encoding='utf-8'))
            if document_hash(raw)!=entry['rawOutputHash']:raise ValueError('원본 단계 응답이 다릅니다.')
    validate_continuations(out,payload)
    return payload

def set_aside_stale_result(out,gen_packet,packet,resume):
    """root-generation/3, an operator resume over a stored result the current checks refuse: keep that result
    under .rejected-result-<k>/ with the reason and the error, and let the generator run again (its ledger reuses
    every completed stage whose input is unchanged). Without this the runner re-validated the stored result and
    stopped before the generator could apply the fix (261102_02, 2026-11-10: the result the server had refused
    with 0 tasks). A result that still passes is reused as before."""
    try:
        validate_result(completed_result(out,gen_packet),packet)
        return False
    except (ValueError,KeyError,TypeError,OSError) as error:
        k=len(list(out.glob('.rejected-result-*')))
        archive=out/f'.rejected-result-{k}';archive.mkdir()
        (out/'result.json').replace(archive/'result.json')
        (archive/'reason.json').write_text(json.dumps({'resume':resume,'error':str(error)},ensure_ascii=False),encoding='utf-8')
        print(f'── 저장된 결과가 현재 검사를 통과하지 않아 {archive.name}/에 보관하고 생성을 이어 갑니다: {error}',flush=True)
        return True

def validate_continuations(out,payload):
    for entry in payload['manifest']['stages']:
        if 'continuationProofHash'in entry:
            from .root_authoring_resume import validate_cached_continuation
            validate_cached_continuation(out,entry)
    from .root_native_json import validate_all
    validate_all(out,payload)


def map_tree_front(packet, out, *, model=None, resume=None, run=None):
    """map-tree/1: run the front stages (runner.root_front) and return the derived generation packet.

    The derived packet is re-derived here from the request and the front evidence, exactly as the server
    will, before any generation call uses it."""
    from studyez_contracts.roots import map_tree
    front, derived_path = out / 'front', out / 'front' / 'derived-packet.json'
    if not derived_path.exists():
        args = [sys.executable, '-m', 'runner.root_front', '--packet', str((out / 'packet.json').resolve()), '--out', str(front.resolve()),
                '--generation', str((out / 'generation').resolve())]
        if model: args += ['--model', model]
        if resume: args += ['--resume', resume]
        result = (run or run_forwarded)(args, cwd=Path(__file__).resolve().parents[1])
        if result.returncode: return None
    derived = json.loads(derived_path.read_text(encoding='utf-8'))
    again = map_tree.derive_packet(packet, derived['conceptMap'], derived['points'], derived['frontStages'], derived.get('intakeBank'))
    if map_tree.public(again) != map_tree.public(derived): raise ValueError('앞 단계 결과로 만든 생성 입력이 요청과 맞지 않습니다.')
    gen = out / 'generation'; gen.mkdir(exist_ok=True)
    path = gen / 'packet.json'
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8')) != again: raise ValueError('기존 생성 입력이 다릅니다. 이력을 보존합니다.')
    else:
        path.write_text(json.dumps(again, ensure_ascii=False, indent=2), encoding='utf-8')
    return again


def duplicates_front(packet, out):
    """duplicates-only/1 (docs/changes/2026-11-12-dedupe-published): the published run this request replaces is
    taken as it is. Its derived generation packet is re-derived from this request (the front stages do not run
    again) and left where map_tree_front reads it; returns that run's generation folder."""
    from studyez_contracts.roots import map_tree
    previous = out.parent / packet['restartOf']
    posted = json.loads((previous / 'published.json').read_text(encoding='utf-8'))
    old = json.loads((previous / 'generation' / 'result.json').read_text(encoding='utf-8'))
    if posted.get('status') != 'ready' or posted.get('revision') != old['document']['revision']:
        raise ValueError('중복 재판정: 교체할 실행이 이 PC에서 게시된 결과가 아닙니다.')
    derived = json.loads((previous / 'front' / 'derived-packet.json').read_text(encoding='utf-8'))
    again = map_tree.derive_packet(packet, derived['conceptMap'], derived['points'], derived['frontStages'], derived.get('intakeBank'))
    path = out / 'front' / 'derived-packet.json'
    if path.exists():
        if map_tree.public(json.loads(path.read_text(encoding='utf-8'))) != map_tree.public(again):
            raise ValueError('중복 재판정: 기존 생성 입력이 다릅니다. 이력을 보존합니다.')
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(again, ensure_ascii=False, indent=2), encoding='utf-8')
    return previous / 'generation'


def reuse_evidence(client, subject, run_id, previous, out, payload):
    """duplicates-only/1: the questions and sources are the previous revision's, so is its evidence; it is uploaded
    again under the new revision. Without a stored one the evidence is built as after any publication."""
    from .root_evidence import upload
    try:
        stored = json.loads((previous / 'evidence' / 'evidence.json').read_text(encoding='utf-8'))
        old = json.loads((previous / 'result.json').read_text(encoding='utf-8'))['document']['revision']
        if stored.get('revision') != old: raise ValueError('이전 근거가 이전 판의 것이 아닙니다.')
    except (OSError, ValueError) as error:
        print(f'Quiz Bank {run_id}: 이전 근거를 쓰지 못함({error}) — 새로 만든다', flush=True)
        return False
    revision = payload['document']['revision']
    path = out / 'evidence' / f'{revision}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**stored, 'revision': revision}, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        upload(client, subject, run_id, path)
    except Exception as error:  # noqa: BLE001 — 게시를 되돌리지 않는다
        print(f'Quiz Bank {run_id}: 근거 보강 실패 — {error}', flush=True)
        return True
    print(f'Quiz Bank {run_id}: 이전 판 근거를 새 판으로 업로드 ({path.name})', flush=True)
    return True


def run_generation(client, subject, run_id, runs_dir, generation_id, *, model=None, resume=None):
    """resume: the administrator's reason to continue a failed/held request (stage-resume/1, root_front --resume)."""
    if not re.fullmatch(r'[a-f0-9]{32}', generation_id): raise ValueError('잘못된 생성 작업 ID')
    base = '/api/admin/root-generation/' + generation_id
    got = client.call('GET', base + '/input')
    if got.get('published'):
        print(f'Quiz Bank {run_id}: 뿌리 학습 게시 완료 (기존 결과)', flush=True)
        return 0
    packet = got['packet']
    if (packet['subject'], packet['runId'], packet['generationId']) != (subject, run_id, generation_id):
        raise ValueError('다른 강의의 자동출제 입력입니다.')
    if packet_hash(packet) != packet['inputHash']: raise ValueError('자동출제 입력 지문 불일치')
    if packet.get('authoring')=='web' and document_hash(packet.get('webResponse'))!=packet.get('webResponseHash'):
        raise ValueError('수신된 웹 원문 지문 불일치')
    out = Path(runs_dir) / '_root-generation' / generation_id
    out.mkdir(parents=True, exist_ok=True)
    for i, source in enumerate(packet['sources']):
        url = urllib.parse.urljoin(client.base + '/', source['downloadUrl'])
        if urllib.parse.urlparse(url).scheme not in ('http', 'https'): raise ValueError('잘못된 원본 주소')
        suffix = Path(source['filename']).suffix.lower()
        path = out / f'source-{i}{suffix}'
        frozen_source(path,url,source)
        del source['downloadUrl']
        source['localPath'] = str(path.resolve())
    # Pages the administrator withheld from this lecture's model input (docs/changes/2026-11-18-root-exclude-pages):
    # frozen once beside the downloaded copies; the front, the generator and the evidence read those pages blank.
    from . import page_exclusions
    withheld = page_exclusions.freeze(out, packet, runs_dir)
    packet_path = out / 'packet.json'
    packet_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding='utf-8')
    if packet.get('parallelAuthoring'):
        from .parallel_status import register
        project=Path(runs_dir).resolve().parent
        # The reader binds this exact -m token AND the observed child PID.
        register(project,out,project/'runner.root_native_json',out/'runner.log')
    # The administrator's latest resume reason not yet used here (server packet operatorResumes).
    reasons = [r['reason'] for r in packet.get('operatorResumes', [])]
    used_path = out / 'operator-resumes.json'
    used = json.loads(used_path.read_text(encoding='utf-8'))['used'] if used_path.exists() else 0
    if resume is None and len(reasons) > used: resume = reasons[-1]
    try:
        return _generate(client, subject, run_id, base, packet, packet_path, out, model=model, resume=resume, withheld=withheld)
    finally:
        if len(reasons) > used: used_path.write_text(json.dumps({'used': len(reasons)}), encoding='utf-8')


def _generate_v6(client, subject, run_id, base, packet, packet_path, out, *, model=None, withheld=None):
    """map-tree/6 (Main-Quiz v6, docs/changes/2026-12-01-main-quiz-v6-runner): 지도·포인트 단계 없이 `runner.root_v6`가 끝까지 돈다.

    결과 검사는 서버와 같은 것(받은 문항으로 문서를 다시 조립해 대조)이다. 선지·순서 자산은 그 실행이 이미 만들어 둔 것을
    올리기만 한다 — 게시 뒤에 모델을 다시 부르지 않는다. 자산 올리기가 실패해도 게시 결과는 그대로다."""
    result_path = out / 'v6' / 'result.json'
    if not result_path.exists():
        args = [sys.executable, '-m', 'runner.root_v6', '--packet', str(packet_path.resolve()), '--out', str(out.resolve())]
        if model: args += ['--model', model]
        result = run_forwarded(args, cwd=Path(__file__).resolve().parents[1])
        if result.returncode: return result.returncode
    payload = json.loads(result_path.read_text(encoding='utf-8'))
    validate_result(payload, packet)
    if withheld:
        from .page_exclusions import cited
        hits = cited(payload.get('document'), withheld)
        (out / 'withheld-citations.json').write_text(json.dumps(hits, ensure_ascii=False, indent=2), encoding='utf-8')
        if hits: print(f'Quiz Bank {run_id}: 경고 — 제외 쪽을 가리키는 인용 {len(hits)}곳 (withheld-citations.json)', flush=True)
    posted = client.call('PUT', base + '/result', payload)
    if posted.get('status') != 'ready': raise ValueError('게시 완료 응답을 받지 못했습니다.')
    (out / 'published.json').write_text(json.dumps(posted, ensure_ascii=False), encoding='utf-8')
    print(f'Quiz Bank {run_id}: v6 문항 → 뿌리 학습 게시 완료', flush=True)
    revision = payload['document']['revision']
    from . import root_mcq, root_order
    for module, name, label in ((root_mcq, 'mcq.json', '선지'), (root_order, 'order.json', '순서 맞추기')):
        try:
            folder = out / module.FOLDER
            folder.mkdir(exist_ok=True)
            path = folder / f'{revision}.json'
            path.write_bytes((out / 'v6' / name).read_bytes())
            module.upload(client, subject, run_id, path)
            module._mark(path, revision)
            print(f'Quiz Bank {run_id}: {label} 업로드 완료 ({path.name})', flush=True)
        except Exception as error:  # noqa: BLE001 — 게시를 되돌리지 않는다
            print(f'Quiz Bank {run_id}: {label} 업로드 실패 — {error}', flush=True)
    return 0


def _generate(client, subject, run_id, base, packet, packet_path, out, *, model=None, resume=None, withheld=None):
    if packet.get('pipeline') == 'map-tree/6':
        return _generate_v6(client, subject, run_id, base, packet, packet_path, out, model=model, withheld=withheld)
    # map-tree/1 runs the front stages first; the generator then works in <run>/generation on the derived packet.
    gen_out, gen_packet, gen_packet_path = out, packet, packet_path
    # duplicates-only/1, unplaced-only/1 (docs/changes/2026-11-15-unplaced-replace) and presuppose-only/1
    # (docs/changes/2026-11-15-tree-edge-goals) start from the published run.
    flag = '--presuppose-of' if packet.get('presupposeOnly') else '--unplaced-of' if packet.get('unplacedOnly') else '--duplicates-of'
    previous = duplicates_front(packet, out) if packet.get('duplicatesOnly') or packet.get('unplacedOnly') or packet.get('presupposeOnly') else None
    if packet.get('pipeline') is not None:
        gen_packet = map_tree_front(packet, out, model=model, resume=resume)
        if gen_packet is None: return 1
        gen_out = out / 'generation'; gen_packet_path = gen_out / 'packet.json'
    module='runner.root_native_json'if is_v2_source(gen_packet)else'quizbank.connection_generate'
    args = [sys.executable, '-m', module, '--packet', str(gen_packet_path.resolve()), '--out', str(gen_out.resolve())]
    if model: args += ['--model', model]
    if resume and module == 'runner.root_native_json' and (gen_out / 'ledger.json').exists(): args += ['--resume', resume]
    if previous is not None:
        # A map-tree packet is a source-assessment/2 packet: the native transport runs it (runner.root_native_json).
        if module != 'runner.root_native_json': raise ValueError('중복 재판정·못 붙은 문항 재배치는 map-tree 생성 packet만 받습니다.')
        args += [flag, str(previous.resolve())]
        if packet.get('presupposeOnly'):
            # Fill mode (docs/changes/2026-11-17-fill-recovery): the operator's record for this lecture, if any, is
            # frozen in the run folder the first time and passed to the generator. A malformed file holds the job.
            from . import fill_goals
            record = fill_goals.frozen(out, subject, run_id)
            if record is not None: args += ['--fill', str(record.resolve())]
    if previous is None and (gen_out/'result.json').exists() and resume and gen_packet.get('generationPolicy')in('root-generation/3','root-generation/4','root-generation/5'):
        set_aside_stale_result(gen_out,gen_packet,packet,resume)
    if (gen_out/'result.json').exists():payload=completed_result(gen_out,gen_packet)
    else:
        result = run_forwarded(args, cwd=Path(__file__).resolve().parents[1])
        if result.returncode: return result.returncode
        payload = completed_result(gen_out,gen_packet)if is_v2_source(gen_packet)else json.loads((gen_out / 'result.json').read_text(encoding='utf-8'))
    validate_result(payload, packet)  # map-tree/1: re-derives gen_packet from the request, as the server does
    validate_continuations(gen_out,payload)
    if withheld:
        # No model saw those pages; a reference to one is reported, not blocked (the page shows only the notice).
        from .page_exclusions import cited
        hits = cited(payload.get('document'), withheld)
        (out / 'withheld-citations.json').write_text(json.dumps(hits, ensure_ascii=False, indent=2), encoding='utf-8')
        if hits: print(f'Quiz Bank {run_id}: 경고 — 제외 쪽을 가리키는 인용 {len(hits)}곳 (withheld-citations.json)', flush=True)
    posted = client.call('PUT', base + '/result', payload)
    if posted.get('status') != 'ready': raise ValueError('게시 완료 응답을 받지 못했습니다.')
    (out / 'published.json').write_text(json.dumps(posted, ensure_ascii=False), encoding='utf-8')
    if packet.get('parallelAuthoring'):
        from .parallel_status import refresh
        refresh(out,'published')
    print(f'Quiz Bank {run_id}: Concept map·포인트 → 뿌리 학습 게시 완료', flush=True)
    # Quiz Bank와 같은 핵심 근거·족보 지면(2026-11-08). 실패해도 게시 결과는 그대로다.
    # presuppose-only/1 adds questions: their evidence is built as after any publication.
    if previous is None or packet.get('presupposeOnly') or not reuse_evidence(client, subject, run_id, previous, gen_out, payload):
        from .root_evidence import publish as publish_evidence
        publish_evidence(client, subject, run_id, gen_out, gen_packet, payload, model=model, run=run_forwarded)
    # 선지도 게시 직후 기본으로 붙인다(2026-11-14 사용자 「기본으로 설정해줘」, docs/changes/2026-11-14-choices-by-default).
    # 같은 날 주관식 「선지 보기」와 객관식 모드의 선지를 하나로 합쳐(docs/changes/2026-11-14-choices-merge)
    # root_choices 대신 root_mcq(`root-mcq/2`)를 부른다. 실패해도 게시 결과는 그대로다.
    # 순서 맞추기 판정(2026-11-18, docs/changes/2026-11-18-ordering-screen). 실패해도 게시 결과·선지는 그대로다.
    # 둘은 게시된 판만 읽고 서로의 결과를 쓰지 않는다: 나란히 돌려 판정이 선지를 기다리지 않게 한다
    # (docs/changes/2026-11-24-main-quiz-speed). 둘 다 실패를 예외로 올리지 않는다.
    from concurrent.futures import ThreadPoolExecutor
    from .root_mcq import publish as publish_choices
    from .root_order import publish as publish_order
    with ThreadPoolExecutor(max_workers=2) as pool:
        after = [pool.submit(step, client, subject, run_id, out, payload, model=model, run=run_forwarded)
                 for step in (publish_choices, publish_order)]
        for step in after:
            step.result()
    return 0
