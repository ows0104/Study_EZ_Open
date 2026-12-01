"""읽기만: v6 게시판 사본에서 「같은 판의 답·선지가 이미 병기한 용어」가 발문에 병기 없이 나온 곳을 찾는다.

병기 꼴은 그 판에서 온다. 답 단위·객관식 오답이 통째로 「한글(English)」 또는 「English(한글)」인 것만 쓴다.
결과: <WORK>/edits.json  {runId: [{qid, before, after, terms}]},  <WORK>/scan-report.json(건너뛴 곳·꼴이 둘인 용어)
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-02-v6-term-inplace')
RUNS = ['261130_01', '261130_02', '261130_03', '261130_05', '261130_06', '261130_07', '261130_08', '261201_01', '261201_02', '261201_03']
H = r'[가-힣]'
KO_EN = re.compile(r'^\s*((?:%s)[가-힣0-9 ·\-]*?)\s*\(([A-Za-z][^()가-힣]*)\)\s*$' % H)
EN_KO = re.compile(r'^\s*([A-Za-z][A-Za-z0-9 \-/\'’α-ω]*?)\s*\(([가-힣][^()A-Za-z]*)\)\s*$')
# 병기하지 않는 것: 의대생에게 흔한 말(사용자 확인 대상), 번역 짝이 아닌 것, 잘못 잡힌 짝.
EXCLUDE = {'수정', '착상', '태반', '중배엽', '외배엽', '내배엽', '신경계통', '혈관', '표피', '진피', '식도', '근육', '세포', '머리 둘레',
           '신경외배엽 세포', '부신피질호르몬'}
EXCLUDE_AT = {('261130_08', 'Q052', '이형접합체')}   # 「발현성 이형접합체」는 manifesting heterozygote라 뒤 낱말만 병기하면 틀린다
PARTICLES = ('으로부터', '로부터', '으로서', '으로써', '으로', '에서는', '에서', '에게', '에는', '에도', '까지', '부터', '보다', '처럼', '이다', '이며', '이고', '이나', '이면', '이라',
             '와의', '과의', '와는', '과는', '이란', '란', '에', '이', '가', '을', '를', '은', '는', '의', '와', '과', '로', '도', '만', '인', '들')


def pairs_of(doc, mcq):
    forms = defaultdict(Counter)   # base(앞 표기) -> Counter(전체 꼴)
    def feed(text):
        if not isinstance(text, str):
            return
        for rx in (KO_EN, EN_KO):
            m = rx.match(text)
            if m:
                forms[m.group(1).strip()][f'{m.group(1).strip()}({m.group(2).strip()})'] += 1
    for q in doc['bank_snapshot']['questions']:
        for u in q.get('answer_units') or []:
            feed(u)
        for o in q.get('options') or []:
            feed(o.get('text'))
    for row in ((mcq or {}).get('questions') or {}).values():
        for w in row.get('wrong') or []:
            feed(w.get('text'))
    return forms


def tail_ok(rest):
    """용어 바로 뒤가 낱말 끝이거나 조사인가(더 긴 낱말의 앞부분이 아닌가)."""
    word = re.match(r'[가-힣]*', rest).group(0)
    return word == '' or any(word == p or word.startswith(p) and len(word) <= len(p) + 1 for p in PARTICLES) or word in PARTICLES


def within(text, piece, latin):
    """piece가 text에 낱말로(더 긴 낱말의 일부가 아니라) 들어 있는가."""
    if latin:
        return re.search(r'(?<![A-Za-z])' + re.escape(piece) + r'(?![A-Za-z])', text, re.I) is not None
    return re.search(r'(?<![가-힣])' + re.escape(piece), text) is not None


def apply(stem, forms, answer_text, skipped, qid, rid=''):
    out, used, held = stem, [], []
    for base in sorted(forms, key=len, reverse=True):
        if base in EXCLUDE or (rid, qid, base) in EXCLUDE_AT:
            continue
        full = forms[base].most_common(1)[0][0]
        other = full[len(base) + 1:-1]
        latin = bool(re.match(r'[A-Za-z]', base))
        pos = 0
        while True:
            i = out.find(base, pos)
            if i < 0:
                break
            j = i + len(base)
            pos = j
            before, after = out[:i], out[j:]
            if after.lstrip().startswith('(') or re.search(r'\([^()]*$', before) or re.search(r'\{[^{}]*$', before):
                break                                  # 이미 병기했거나 괄호·빈칸 안
            if latin:
                if re.search(r'[A-Za-z0-9\-]$', before) or re.match(r'[A-Za-z0-9\-]', after):
                    continue
            else:
                if re.search(H + '$', before):
                    continue
                if not tail_ok(after):
                    skipped.append((qid, base, stem))
                    continue
            if within(answer_text, other, not latin) or within(answer_text, base, latin):
                skipped.append((qid, base + ' (답에 있음)', stem))
                break
            held.append(full)
            out = before + '§%d§' % (len(held) - 1) + after   # 자리표: 더 짧은 용어가 이 안을 다시 건드리지 않는다
            used.append(full)
            break                                      # 한 발문에 한 번
    for n, full in enumerate(held):
        out = out.replace('§%d§' % n, full)
    return out, used


def main():
    edits, report = {}, {}
    for rid in RUNS:
        doc = json.loads((WORK / rid / 'before/document.json').read_text(encoding='utf-8'))
        mcq_path = WORK / rid / 'before/root_mcq.json'
        mcq = json.loads(mcq_path.read_text(encoding='utf-8')) if mcq_path.exists() else None
        forms = pairs_of(doc, mcq)
        skipped, rows = [], []
        for q in doc['bank_snapshot']['questions']:
            answer_text = ' '.join([q.get('answer') or ''] + [o.get('text', '') for o in q.get('options') or []])
            new, used = apply(q['question'], forms, answer_text, skipped, q['question_id'], rid)
            if used:
                rows.append({'qid': q['question_id'], 'before': q['question'], 'after': new, 'terms': used})
        edits[rid] = rows
        report[rid] = {'title': doc['title'], 'questions': len(doc['bank_snapshot']['questions']), 'pairs': len(forms), 'edits': len(rows),
                       'ambiguous': {b: dict(c) for b, c in forms.items() if len(c) > 1},
                       'skipped': skipped}
        print(rid, doc['title'], '문항', report[rid]['questions'], '병기 꼴', len(forms), '고칠 발문', len(rows), '건너뜀', len(skipped), '꼴 둘', len(report[rid]['ambiguous']))
    (WORK / 'edits.json').write_text(json.dumps(edits, ensure_ascii=False, indent=1), encoding='utf-8')
    (WORK / 'scan-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
