"""새 문항 그림을 root_image에 넣고(없는 것만, 한 줄씩) 라이브 값을 확인한다."""
import json, sys
from pathlib import Path
from dotenv import load_dotenv
load_dotenv('C:/Users/ows01/Documents/Python Scripts/Study_EZ_Open/server/.env')
from sqlalchemy import select
from app.database import SessionLocal
from app.models.root_learning import RootContent, RootControl, RootImage
from app.root_learning.light import images_of, save_images, hydrate, lighten
from studyez_contracts.roots import document_hash
from studyez_contracts.roots.media import public_images

WORK = Path('C:/Users/ows01/Documents/Python Scripts/Study_EZ_Open/runs/_development/2026-12-02-v6-figure-questions')
for rid in sys.argv[1:]:
    meta = json.loads((WORK / rid / 'before/meta.json').read_text(encoding='utf-8'))
    after = json.loads((WORK / rid / 'after/document.json').read_text(encoding='utf-8'))
    before = json.loads((WORK / rid / 'before/document.json').read_text(encoding='utf-8'))
    old = {q['question_id'] for q in before['bank_snapshot']['questions']}
    with SessionLocal() as db:
        row = db.get(RootContent, (meta['subject'], rid, meta['revision']))
        live = row.document
        assert document_hash(live) == row.digest == document_hash(after)
        new = [q for q in live['bank_snapshot']['questions'] if q['question_id'] not in old]
        added = save_images(db.connection(), images_of({'bank_snapshot': {'questions': new}}))
        db.commit()
        light = row.light['document']
        lq = {q['question_id']: q for q in light['bank_snapshot']['questions']}
        out = []
        for q in new:
            s = lq[q['question_id']]['stimuli'][0]
            assert 'png_base64' not in s and s['masks'] == q['stimuli'][0]['masks']
            have = db.scalar(select(RootImage.png_base64).where(RootImage.sha256 == s['sha256']))
            assert have == q['stimuli'][0]['png_base64']
            out.append(f"{q['question_id']}:{len(s['masks'])}칸")
        control = db.get(RootControl, (meta['subject'], rid))
        print(rid, 'enabled' if control.enabled else 'off', control.revision == meta['revision'],
              '문항', len(live['bank_snapshot']['questions']), '과제', len(live['tasks']), '그림 넣음', added, ' '.join(out), flush=True)
