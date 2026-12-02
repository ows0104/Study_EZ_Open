"""공개판 사본(before/)에 표시→문항 이음(links/links.json)을 넣어 다시 조립해 after/에 둔다. 운영에 쓰지 않는다(로컬 파일만).

문항 글·과제·선지·순서는 건드리지 않는다. 바뀌는 것은 등급(tier·importance)과 목표의 중요도 근거, manifest의 등급 표·cover.lines·writerLines뿐이다.
- 먼저 공개 문서가 「저장된 문항 묶음을 지금 규칙으로(이음 없이) 조립한 것」과 같은지 본다. 다르면 그 편은 멈춘다.
- 다시 조립한 결과는 서버의 대조(`validate_result`)를 통과해야 한다.
- 밑줄·형광펜은 근거를 더하기만 한다: 등급이 내려가는 문항이 있으면 멈춘다.
"""
import collections
import copy
import json
import shutil
import sys
from pathlib import Path

from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots.validate import validate_document

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-03-v6-writer-lines-regrade')
ORDER = ['Essential', 'Core', 'Important', 'Optional']


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def assemble(meta, document, m, cover, lines):
    stimuli = {q['question_id']: q['stimuli'] for q in document['bank_snapshot']['questions'] if q.get('stimuli')}
    extra = {'cover': cover, 'marks': m.get('writerMarks') or [], 'lines': lines} if m.get('coverBasis') else {}
    return v6.assemble(subject=meta['subject'], run_id=meta['runId'], title=document['title'], revision=document['revision'],
                       sources=[{k: s[k] for k in ('source_id', 'label', 'sha256', 'kind', 'page_count')} for s in document['review']['sources']],
                       scope=document['review']['scope']['included'][0], questions=m['questions'], items=m['examItems'], stimuli=stimuli,
                       marked=m.get('marked'), exam_date=document.get('exam_date'), **extra)


def apply(rid):
    before, after = WORK / rid / 'before', WORK / rid / 'after'
    meta, document, result = load(before / 'meta.json'), load(before / 'document.json'), load(before / 'generation-result.json')
    assert result['document'] == document, (rid, '생성 기록의 문서가 공개판과 다르다')
    m = result['manifest']['v6']
    assert m.get('coverBasis') == v6.COVER_BASIS, (rid, 'cover-basis/1로 조립된 판이 아니다')
    assert not m.get('writerLines') and not (m.get('cover') or {}).get('lines'), (rid, '이미 표시 이음이 있는 판이다')
    again = assemble(meta, document, m, m.get('cover') or {}, [])['document']
    assert again == document, (rid, '공개 문서가 저장된 문항 묶음의 조립과 다르다 — 다시 조립하면 제자리 수정이 사라진다')
    lines, links = load(WORK / rid / 'links/lines.json'), load(WORK / rid / 'links/links.json')['lines']
    cover = {**(m.get('cover') or {}), 'lines': links}
    built = assemble(meta, document, m, cover, lines)
    new = built['document']
    validate_document(new)
    table = built['table']['questions']
    out = copy.deepcopy(result)
    out['document'] = new
    out['manifest']['v6']['cover'] = cover
    out['manifest']['v6']['writerLines'] = lines
    out['manifest']['questionImportance'] = {k: {'tier': r['tier'], 'score': r['score'], 'rule': r['rule'], 'basis': r['basis']} for k, r in table.items()}
    out['manifest']['tiers'] = dict(collections.Counter(r['tier'] for r in table.values()))
    out['validation'] = {**out['validation'], 'errors': v6.bank_errors(new)}
    packet = {'revision': document['revision'], 'subject': meta['subject'], 'runId': meta['runId'],
              'sources': [{'id': s['source_id'], 'sha256': s['sha256']} for s in document['review']['sources']]}
    assert v6.validate_result(out, packet) == new
    old_q = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    new_q = {q['question_id']: q for q in new['bank_snapshot']['questions']}
    assert list(old_q) == list(new_q) and document['tasks'] == new['tasks'], (rid, '문항·과제 목록이 달라졌다')
    changed_keys = collections.Counter(k for i in old_q for k in old_q[i] if old_q[i][k] != new_q[i].get(k))
    assert set(changed_keys) <= {'tier', 'importance'}, (rid, changed_keys)
    assert [c['title'] for c in document['bank_snapshot']['concepts']] == [c['title'] for c in new['bank_snapshot']['concepts']]
    assert document.get('prerequisites') == new.get('prerequisites') and document.get('equivalences') == new.get('equivalences')
    moved = [(i, old_q[i]['tier'], new_q[i]['tier']) for i in old_q if old_q[i]['tier'] != new_q[i]['tier']]
    assert all(ORDER.index(b) < ORDER.index(a) for _, a, b in moved), (rid, '내려가는 문항이 있다', moved[:5])
    by = {q['id']: q for q in m['questions']}
    after.mkdir(parents=True, exist_ok=True)
    (after / 'document.json').write_text(json.dumps(new, ensure_ascii=False), encoding='utf-8')
    (after / 'generation-result.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    for kind in ('root_mcq', 'root_order', 'root_evidence'):
        if (before / f'{kind}.json').exists():
            shutil.copyfile(before / f'{kind}.json', after / f'{kind}.json')
    count = lambda qs: [sum(q['tier'] == t for q in qs.values()) for t in ORDER]   # noqa: E731
    report = {'runId': rid, 'title': document['title'], 'questions': len(old_q), 'before': count(old_q), 'after': count(new_q),
              'pages': len(lines), 'linkedQuestions': len({v6._full_id(i) for r in links for i in r['asked_by']}),
              'marked': bool(m.get('marked')), 'changedDocumentKeys': sorted(k for k in document if document[k] != new[k]),
              'moved': [{'id': i, 'page': by[i]['learning_page'], 'from': a, 'to': b, 'rule': table[i]['rule'],
                         'question': by[i]['question'][:90], 'answers': by[i]['answers']} for i, a, b in moved]}
    (after / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    return report


if __name__ == '__main__':
    for rid in sys.argv[1:]:
        try:
            r = apply(rid)
            print(json.dumps({k: v for k, v in r.items() if k != 'moved'} | {'up': len(r['moved'])}, ensure_ascii=False), flush=True)
        except AssertionError as error:
            print(json.dumps({'runId': rid, 'stopped': str(error)[:300]}, ensure_ascii=False), flush=True)
