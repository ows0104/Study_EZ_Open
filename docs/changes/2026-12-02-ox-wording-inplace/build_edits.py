"""고칠 OX 명제 10개를 운영 사본의 지금 문장과 짝지어 edits.json을 만든다(운영 쓰기 없음).

AFTER는 사람이 강의 근거 쪽과 대조해 쓴 문장이다. 답(O/X)·해설·묻는 판단은 그대로다.
"""
import json
from pathlib import Path

WORK = Path(r'C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_development\2026-12-02-ox-wording-inplace')
AFTER = {
    '261130_05': {
        'Q092': '성숙 태아의 산전 meconium 배출 원인에는 정상 장연동운동이 포함된다.',
    },
    '261130_06': {
        'Q024': '생후 첫 2년 동안 키 백분위수가 내려가는 것은 병적 소견이다.',
        'Q067': '생치 시기에 침을 많이 흘리고 젖을 몹시 빨거나 씹으려는 것은 정상 소견이다.',
        'Q068': '유치 맹출 시기는 소아의 신체성숙도를 판단하는 지표로 쓰인다.',
        'Q087': '정상 영아의 일부에서 비장이 만져진다.',
        'Q100': '일반형(General type) 성장곡선의 급성장기는 영아기와 사춘기 두 번이다.',
    },
    '261130_08': {
        'Q056': '유전학에서 우성 표현형은 열성 표현형보다 더 흔한 표현형을 뜻한다.',
    },
    '261201_03': {
        'Q012': '노쇠가 임상적으로 문제가 되는 것은 minor illness에 대한 취약성 때문이다.',
        'Q021': '노쇠한 노인은 장기요양시설에서 완화치료를 받아야 한다.',
        'Q050': '다중이환(multimorbidity)의 치료 선택에는 환자의 선호도가 반영된다.',
    },
}

out = {}
for rid, rows in AFTER.items():
    doc = json.loads((WORK / rid / 'before/document.json').read_text(encoding='utf-8'))
    questions = {q['question_id']: q for q in doc['bank_snapshot']['questions']}
    tasks = json.dumps(doc['tasks'], ensure_ascii=False)
    out[rid] = []
    for qid, text in rows.items():
        q = questions[qid]
        assert q['format'] == 'ox', (rid, qid, q['format'])
        out[rid].append({'qid': qid, 'answer': q['answer'], 'before': q['question'], 'after': text})
        print(rid, qid, q['answer'], q['tier'], 'inTasks' if f'"{qid}"' in tasks else 'notInTasks')
        print('   -', q['question'])
        print('   +', text)
        print('   해설:', q['explanation'])
(WORK / 'edits.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
(Path(__file__).parent / 'edits.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
