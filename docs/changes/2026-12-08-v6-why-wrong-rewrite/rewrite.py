"""공개된 v6 판의 오답 이유(why_wrong)만 오답마다 다시 쓴다. 운영에는 아무것도 쓰지 않는다.

    python rewrite.py build 261207_06        # 33문항씩 나눠 Codex 일꾼에게(REWRITE_BATCH)
    python rewrite.py apply 261207_06        # before/root_mcq.json에 이유만 덮어 after/root_mcq.json

읽는 것: fetch.py가 받은 source/<편>/before/(공개판 문서·선지), 이 PC의 실행 폴더(runs/_root-generation/<gid>, 강의자료).
쓰는 것: runs/_development/2026-12-08-v6-why-wrong-rewrite/built/<편>/, source/<편>/after/.
선지 글·ID·출처·묶음·순서는 그대로다(선지 ID는 글로 만든 해시라 기록이 이어진다). 바뀌는 것은 why_wrong뿐이다.
worktree 루트를 PYTHONPATH에 두고 anaconda python으로 돈다."""
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from string import Template

from runner import root_v6
from runner.root_front import read, write
from studyez_contracts.roots import mcq

HERE = Path(__file__).parent
DEV = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-08-v6-why-wrong-rewrite')
SOURCE, BUILT = DEV / 'source', DEV / 'built'
RUNS = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs')
BATCH = 33
POINTING = ('각각', '위의', '나머지', '①', '②', '③', '④', '⑤')


def load(rid):
    before = SOURCE / rid / 'before'
    meta, document, asset = read(before / 'meta.json'), read(before / 'document.json'), read(before / 'root_mcq.json')
    mcq.validate_v2(asset, document)
    out = RUNS / '_root-generation' / meta['revision'].removeprefix('auto-')
    packet = read(out / 'packet.json')
    assert packet['runId'] == rid and packet['revision'] == meta['revision'], '실행 폴더가 공개판과 다르다'
    return meta, document, asset, out, packet


def rows(document, asset):
    """일꾼에게 줄 문항: 발문·정답·해설과 오답(선지 ID·글·묶음·지금 이유)."""
    by = {q['question_id']: q for q in document['bank_snapshot']['questions']}
    result = []
    for qid, entry in asset['questions'].items():
        q = by[qid]
        row = {'id': qid, 'format': q['format'], 'question': q['question'], 'answer': q.get('answer', ''),
               'explanation': q.get('explanation', ''),
               'wrong': [{'choice': w['id'], 'text': w['text'], **({'group': w['group']} if 'group' in w else {}), 'old_why': w['why_wrong']}
                         for w in entry['wrong']]}
        if entry.get('groups') or mcq.groups(q):
            row['groups'] = [{'group': n, 'label': g['label'], 'correct': g['correct']} for n, g in enumerate(entry.get('groups') or mcq.groups(q))]
        result.append(row)
    return result


def checker(part):
    want = {r['id']: {w['choice'] for w in r['wrong']} for r in part}

    def check(value):
        if not (isinstance(value, dict) and isinstance(value.get('notes'), list)):
            raise root_v6.StageError('notes가 없다')
        got = {}
        for r in value['notes']:
            whys = {w.get('choice'): str(w.get('why_wrong') or '').strip() for w in r.get('wrong') or [] if isinstance(w, dict)}
            got[r.get('id')] = whys
        problems = []
        for qid, choices in want.items():
            whys = got.get(qid, {})
            if set(whys) != choices:
                problems.append(f'{qid}: 오답 칸이 다르다')
            elif not all(whys.values()):
                problems.append(f'{qid}: 빈 이유')
            elif len(set(whys.values())) != len(whys):
                problems.append(f'{qid}: 같은 문장을 두 번 썼다')
            elif any(p in t for t in whys.values() for p in POINTING):
                problems.append(f'{qid}: 다른 선지를 가리킨다')
        if problems:
            raise root_v6.StageError('; '.join(problems[:12]))
    return check


def build(rid):
    meta, document, asset, out, packet = load(rid)
    items = rows(document, asset)
    parts = [items[i:i + BATCH] for i in range(0, len(items), BATCH)]
    task = Template((HERE / 'task.md').read_text(encoding='utf-8')).substitute(title=document.get('title', ''), filename='why.json')
    runs = []
    for n, _ in enumerate(parts):
        run = root_v6.Run(packet, out)
        run.prepare()
        run.work = BUILT / rid / 'work' / f'b{n + 1:02d}'
        run.work.mkdir(parents=True, exist_ok=True)
        runs.append(run)

    def one(pair):
        run, part = pair
        value = run.call('why', task, 'why.json', {**run.common, 'questions.json': {'questions': part}}, checker(part))
        return value, dict(run.stages['why'])

    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(one, zip(runs, parts, strict=True)))
    notes = {r['id']: {w['choice']: w['why_wrong'].strip() for w in r['wrong']} for value, _ in done for r in value['notes']}
    write(BUILT / rid / 'notes.json', notes)
    summary = {'runId': rid, 'questions': len(items), 'wrong': sum(len(r['wrong']) for r in items), 'calls': len(parts),
               'attempts': [s.get('attempt') for _, s in done], 'failures': [s.get('failures') for _, s in done],
               'seconds': [round(s.get('duration_ms', 0) / 1000) for _, s in done], 'usage': [s.get('usage', {}) for _, s in done]}
    write(BUILT / rid / 'summary.json', summary)
    print(json.dumps({k: summary[k] for k in ('runId', 'questions', 'wrong', 'attempts', 'seconds')}, ensure_ascii=False), flush=True)


def apply(rid):
    meta, document, asset, out, packet = load(rid)
    notes = read(BUILT / rid / 'notes.json')
    new = json.loads(json.dumps(asset))
    changed = 0
    for qid, entry in new['questions'].items():
        for w in entry['wrong']:
            text = notes[qid][w['id']]
            changed += text != w['why_wrong']
            w['why_wrong'] = text
    # 이유 말고는 한 글자도 다르지 않다
    strip = lambda a: {**a, 'questions': {k: {**e, 'wrong': [{**w, 'why_wrong': ''} for w in e['wrong']]} for k, e in a['questions'].items()}}  # noqa: E731
    assert strip(new) == strip(asset), '이유 밖의 칸이 바뀌었다'
    mcq.validate_v2(new, document)
    after = SOURCE / rid / 'after'
    after.mkdir(parents=True, exist_ok=True)
    body = json.dumps(new, ensure_ascii=False).encode('utf-8')
    (after / 'root_mcq.json').write_bytes(body)
    dup = sum(1 for e in new['questions'].values() if len({w['why_wrong'] for w in e['wrong']}) < len(e['wrong']))
    print(json.dumps({'runId': rid, 'changed': changed, 'questionsWithRepeatedWhy': dup, 'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body)},
                     ensure_ascii=False), flush=True)


if __name__ == '__main__':
    step, rids = sys.argv[1], sys.argv[2:]
    for rid in rids:
        {'build': build, 'apply': apply}[step](rid)
