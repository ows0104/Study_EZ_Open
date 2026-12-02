"""공개판 사본(before/)을 cover-basis/1로 다시 조립해 after/에 둔다. 운영에 쓰지 않는다(로컬 파일만).

문항 글·과제·선지·순서는 건드리지 않는다. 바뀌는 것은 등급(tier·importance)과 목표의 중요도 근거, manifest의 등급 표뿐이다.
- 먼저 공개 문서가 「저장된 문항 묶음을 앞선 규칙으로 조립한 것」과 같은지 본다. 다르면 그 편은 멈춘다
  (제자리 수정이 문항 묶음과 문서를 따로 고쳤다는 뜻이라, 다시 조립하면 그 수정이 사라진다).
- 다시 조립한 결과는 서버의 대조(`validate_result`)를 통과해야 한다.
"""
import collections
import copy
import json
import shutil
import sys
from pathlib import Path

from studyez_contracts.roots import generation_v6 as v6
from studyez_contracts.roots.validate import validate_document

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-02-v6-cover-regrade')
ORDER = ['Essential', 'Core', 'Important', 'Optional']


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def assemble(meta, document, m, with_cover):
    stimuli = {q['question_id']: q['stimuli'] for q in document['bank_snapshot']['questions'] if q.get('stimuli')}
    extra = {'cover': m.get('cover') or {}, 'marks': m.get('writerMarks') or []} if with_cover else {}
    return v6.assemble(subject=meta['subject'], run_id=meta['runId'], title=document['title'], revision=document['revision'],
                       sources=[{k: s[k] for k in ('source_id', 'label', 'sha256', 'kind', 'page_count')} for s in document['review']['sources']],
                       scope=document['review']['scope']['included'][0], questions=m['questions'], items=m['examItems'], stimuli=stimuli,
                       marked=m.get('marked'), exam_date=document.get('exam_date'), **extra)


def derived_only(document, again):
    """공개 문서와 다시 조립한 문서가 문항에서 끌어온 칸에서만 다르면 그 개념 번호들, 그 밖에서 다르면 None.

    12-02 용어 병기 제자리 수정이 발문은 고치고 개념 제목(발문 앞 80자)은 몇 곳에서 옛 글·자르지 않은 글로 남겼다
    (멘델성 유전질환 4, 노인의 건강관리 1). 다시 조립하면 그 제목이 지금 발문의 앞 80자가 된다. 발문·답·과제는 같다."""
    if document == again:
        return []
    a, b = copy.deepcopy(document), copy.deepcopy(again)
    drift = []
    for x, y in ((a, b),):
        for key, name in (('bank_snapshot', 'title'), ('review', 'label')):
            for i, (c, d) in enumerate(zip(x[key]['concepts'], y[key]['concepts'])):
                if c[name] != d[name]:
                    drift.append(c['concept_id'])
                    c[name] = d[name]
        x['review']['bank_sha256'] = y['review']['bank_sha256']
        for c, d in zip(x['review']['mappings'], y['review']['mappings']):
            c['question_sha256'] = d['question_sha256']
    return sorted(set(drift)) if a == b else None


def apply(rid):
    before, after = WORK / rid / 'before', WORK / rid / 'after'
    meta, document, result = load(before / 'meta.json'), load(before / 'document.json'), load(before / 'generation-result.json')
    assert result['document'] == document, (rid, '생성 기록의 문서가 공개판과 다르다')
    m = result['manifest']['v6']
    assert not m.get('coverBasis'), (rid, '이미 cover-basis로 조립된 판이다')
    again = assemble(meta, document, m, False)['document']
    drift = derived_only(document, again)
    assert drift is not None, (rid, '공개 문서가 저장된 문항 묶음의 조립과 다르다 — 다시 조립하면 제자리 수정이 사라진다')
    built = assemble(meta, document, m, True)
    new = built['document']
    validate_document(new)
    table = built['table']['questions']
    out = copy.deepcopy(result)
    out['document'] = new
    out['manifest']['v6']['coverBasis'] = v6.COVER_BASIS
    out['manifest']['questionImportance'] = {k: {'tier': r['tier'], 'score': r['score'], 'rule': r['rule'], 'basis': r['basis']} for k, r in table.items()}
    out['manifest']['tiers'] = dict(collections.Counter(r['tier'] for r in table.values()))
    out['validation'] = {**out['validation'], 'errors': v6.bank_errors(new)}
    packet = {'revision': document['revision'], 'subject': meta['subject'], 'runId': meta['runId'],
              'sources': [{'id': s['source_id'], 'sha256': s['sha256']} for s in document['review']['sources']]}
    assert v6.validate_result(out, packet) == new
    # 글·과제가 그대로인지: 문항에서 달라진 칸은 tier·importance뿐이어야 한다
    old_q = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    new_q = {q['question_id']: q for q in new['bank_snapshot']['questions']}
    assert list(old_q) == list(new_q) and document['tasks'] == new['tasks'], (rid, '문항·과제 목록이 달라졌다')
    changed_keys = collections.Counter(k for i in old_q for k in old_q[i] if old_q[i][k] != new_q[i].get(k))
    assert set(changed_keys) <= {'tier', 'importance'}, (rid, changed_keys)
    titles = [c['concept_id'] for c, d in zip(document['bank_snapshot']['concepts'], new['bank_snapshot']['concepts']) if c['title'] != d['title']]
    assert titles == drift, (rid, '개념 제목이 예상 밖으로 달라졌다', titles, drift)
    assert document.get('prerequisites') == new.get('prerequisites') and document.get('equivalences') == new.get('equivalences')
    top = {k for k in document if document[k] != new[k]}
    moves = collections.Counter((old_q[i]['tier'], new_q[i]['tier']) for i in old_q if old_q[i]['tier'] != new_q[i]['tier'])
    after.mkdir(parents=True, exist_ok=True)
    (after / 'document.json').write_text(json.dumps(new, ensure_ascii=False), encoding='utf-8')
    (after / 'generation-result.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    for kind in ('root_mcq', 'root_order', 'root_evidence'):
        if (before / f'{kind}.json').exists():
            shutil.copyfile(before / f'{kind}.json', after / f'{kind}.json')
    count = lambda qs: ' '.join(f"{t[:3]} {sum(q['tier'] == t for q in qs.values()):3d}" for t in ORDER)   # noqa: E731
    report = {'runId': rid, 'title': document['title'], 'questions': len(old_q), 'before': count(old_q), 'after': count(new_q),
              'up': sum(ORDER.index(b) < ORDER.index(a) for (a, b), n in moves.items() for _ in range(n)),
              'down': sum(ORDER.index(b) > ORDER.index(a) for (a, b), n in moves.items() for _ in range(n)),
              'changedDocumentKeys': sorted(top), 'conceptTitlesRealigned': drift, 'moves': {f'{a}→{b}': n for (a, b), n in sorted(moves.items())}}
    (after / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    return report


if __name__ == '__main__':
    for rid in sys.argv[1:]:
        try:
            print(json.dumps(apply(rid), ensure_ascii=False), flush=True)
        except AssertionError as error:
            print(json.dumps({'runId': rid, 'stopped': str(error)[:300]}, ensure_ascii=False), flush=True)
