"""공개판 사본에 그림 문항을 더한다(운영 쓰기 없음). 결과는 <runId>/after/.

v6 공개 문서는 문항 묶음으로 코드가 조립한다(generation_v6.assemble). 받은 문항에 새 문항을 붙여 같은 함수로 다시 조립한다.
있던 문항·과제는 글자 하나 바뀌지 않아야 한다. 선지·순서 asset은 그대로다(새 문항은 주관식 나열).
"""
import base64, copy, hashlib, json, sys
from pathlib import Path
import pymupdf
from studyez_contracts.roots import document_hash, validate_document
from studyez_contracts.roots import generation_v6 as v6
sys.path.insert(0, r'C:\sez\figq')
import specs, questions as Q

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-02-v6-figure-questions')
PNG = Path('C:/sez/figq/plain')
MAX_BYTES = 1_000_000


def load(p): return json.loads(p.read_text(encoding='utf-8'))


def assemble(meta, doc, manifest, questions, stimuli):
    x = manifest['v6']
    return v6.assemble(subject=meta['subject'], run_id=meta['runId'], title=doc['title'], revision=doc['revision'],
                       sources=[{k: s[k] for k in ('source_id', 'label', 'sha256', 'kind', 'page_count')} for s in doc['review']['sources']],
                       scope=doc['review']['scope']['included'][0], questions=questions, items=x['examItems'], stimuli=stimuli,
                       marked=x.get('marked'), exam_date=doc.get('exam_date'))


def picture(name, source_sha):
    f = specs.FIGS[name]
    cut = pymupdf.Pixmap(str(PNG / f'{name}.png'))
    body = cut.tobytes('png')
    while len(body) > MAX_BYTES:
        cut = pymupdf.Pixmap(cut, int(cut.width * 0.85), int(cut.height * 0.85))
        body = cut.tobytes('png')
    return {'source_id': 'S1', 'source_sha256': source_sha, 'page': f['page'], 'crop': [round(v, 4) for v in f['crop']],
            'sha256': hashlib.sha256(body).hexdigest(), 'width': cut.width, 'height': cut.height, 'png_base64': base64.b64encode(body).decode(),
            'masks': specs.relative(name)}


def apply(rid):
    before, after = WORK / rid / 'before', WORK / rid / 'after'
    meta, doc, result = load(before / 'meta.json'), load(before / 'document.json'), load(before / 'generation-result.json')
    assert result['document'] == doc
    manifest = copy.deepcopy(result['manifest'])
    old_q = manifest['v6']['questions']
    old_stim = {q['question_id']: q['stimuli'] for q in doc['bank_snapshot']['questions'] if q.get('stimuli')}
    again = assemble(meta, doc, manifest, old_q, old_stim)
    # 12-02 아침 발문 병기(제자리 수정)가 개념 제목·목표 제목에 발문 전체를 적었다. 조립은 80자·정한 길이에서 자른다.
    # 문항·과제가 같으면 그 차이(제목 길이와 거기서 나온 지문)만 있는 것이다. 다시 조립하면 제목은 조립 규칙대로 돌아간다.
    same = again['document'] == doc
    assert again['document']['tasks'] == doc['tasks'] and again['document']['bank_snapshot']['questions'] == doc['bank_snapshot']['questions'], (rid, '운영 문서가 지금 코드의 조립과 다르다')
    titles = sum(x['title'] != y['title'] for x, y in zip(doc['bank_snapshot']['concepts'], again['document']['bank_snapshot']['concepts']))
    sha = {s['source_id']: s['sha256'] for s in doc['review']['sources']}['S1']
    marked = set(v6.marked_pages(manifest['v6']['marked']))
    n = max(int(q['id'][1:]) for q in old_q)
    added, stimuli = [], dict(old_stim)
    for row in Q.NEW[rid]:
        n += 1
        f = specs.FIGS[row['fig']]
        assert f['page'] in marked, (row['fig'], '짚은 쪽이 아니다')
        pic = picture(row['fig'], sha)
        q = {'id': f'Q{n:03d}', 'format': 'list', 'question': row['question'], 'answers': row['answers'], 'options': [],
             'explanation': row['explanation'], 'learning_page': f['page'], 'prerequisites': [], 'exam': [], 'forecast': '', 'emphasis': [],
             'image': {'source_id': 'S1', 'page': f['page'], 'crop': pic['crop']}, 'case': False}
        added.append(q); stimuli[q['id']] = [pic]
    questions = old_q + added
    built = assemble(meta, doc, manifest, questions, stimuli)
    new = built['document']
    validate_document(new)
    assert not v6.bank_errors(new)
    ob = {q['question_id']: q for q in doc['bank_snapshot']['questions']}
    nb = {q['question_id']: q for q in new['bank_snapshot']['questions']}
    assert all(nb[k] == ob[k] for k in ob), '있던 문항이 바뀌었다'
    ot = {t['task_id']: t for t in doc['tasks']}; nt = {t['task_id']: t for t in new['tasks']}
    assert all(nt.get(k) == ot[k] for k in ot) and len(nt) == len(ot) + len(added), '있던 과제가 바뀌었다'
    assert new['revision'] == doc['revision']
    rows = v6.tiers(questions, manifest['v6']['examItems'], manifest['v6'].get('marked'))
    ids = {q['id'] for q in added}
    manifest['v6']['questions'] = questions
    report = {'runId': rid, 'title': doc['title'], 'questionsBefore': len(old_q), 'added': [], 'manifestKeysTouched': []}
    for key, value in list(manifest.items()):
        if key == 'questionImportance':
            assert all(value[k]['tier'] == rows[k]['tier'] for k in value)
            for i in ids: value[i] = rows[i]
            report['manifestKeysTouched'].append(key)
        if key == 'tiers':
            count = {}
            for r in rows.values(): count[r['tier']] = count.get(r['tier'], 0) + 1
            manifest[key] = count; report['manifestKeysTouched'].append(key)
    if 'order' in manifest['v6']:
        manifest['v6']['order'] = built['order']; report['manifestKeysTouched'].append('v6.order')
    manifest['v6']['figureQuestions'] = {'at': '2026-12-02', 'by': 'operator', 'ids': sorted(ids)}
    if manifest.get('bankHash') == document_hash(doc['bank_snapshot']):
        manifest['bankHash'] = document_hash(new['bank_snapshot'])
    out = {**result, 'document': new, 'manifest': manifest}
    v6.validate_result(out, {'subject': meta['subject'], 'runId': rid, 'revision': doc['revision'], 'sources': []})
    after.mkdir(parents=True, exist_ok=True)
    (after / 'document.json').write_text(json.dumps(new, ensure_ascii=False), encoding='utf-8')
    (after / 'generation-result.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    for name in ('root_mcq', 'root_order'):
        (after / f'{name}.json').write_bytes((before / f'{name}.json').read_bytes())
    for q in added:
        place = [t['question_id'] for t in new['tasks']].index(q['id'])
        report['added'].append({'id': q['id'], 'page': q['learning_page'], 'tier': rows[q['id']]['tier'], 'rule': rows[q['id']]['rule'],
                                'taskPosition': f"{place + 1}/{len(new['tasks'])}", 'pngKB': len(base64.b64decode(stimuli[q['id']][0]['png_base64'])) // 1024,
                                'size': [stimuli[q['id']][0]['width'], stimuli[q['id']][0]['height']]})
    report.update(digestBefore=document_hash(doc), digestAfter=document_hash(new), docMB=round(len(json.dumps(new)) / 1e6, 2),
                  briefSame=out['brief'] == result['brief'], oldDocumentWasExactAssembly=same, conceptTitlesBackToAssembled=titles)
    (after / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    for rid in sys.argv[1:] or list(Q.NEW):
        print(json.dumps(apply(rid), ensure_ascii=False), flush=True)
