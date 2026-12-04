"""Separate desktop views and additive history copies. Original records stay put."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

from .status import Snapshot

GROUPS = ('done', 'active', 'pending', 'attention', 'other')


def split(snapshot: Snapshot) -> tuple[Snapshot, dict]:
    source = snapshot.queue or {}
    keys = {(r['subject'], r['runId']) for r in source.get('tasks', [])}
    ids = {rid for _, rid in keys}

    def current(row, subject=''):
        rid = row.get('runId', '')
        subject = row.get('subject') or subject
        return (subject, rid) in keys if subject else rid in ids

    visible = dict(source)
    visible['scopeFiltered'] = True
    older = dict(server=[], batches=[], jobs=[], events=[], scope=source.get('scopeInfo', {}))
    for name in ('jobs', 'running', 'waiting', 'held'):
        visible[name] = [r for r in source.get(name, []) if current(r)]
    older['server'] = [r for r in source.get('jobs', []) if not current(r)]
    visible_batches = []
    for board in snapshot.batches:
        now, past = dict(board), dict(board)
        for name in GROUPS:
            now[name] = [r for r in board.get(name, []) if current(r, board.get('subject', ''))]
            past[name] = [r for r in board.get(name, []) if not current(r, board.get('subject', ''))]
        if any(now[name] for name in GROUPS):
            visible_batches.append(now)
        if any(past[name] for name in GROUPS):
            older['batches'].append(past)
    jobs = []
    for job in snapshot.jobs:
        rid = job.run_id.rsplit('/', 1)[-1]
        if ((job.subject, rid) in keys if job.subject else rid in ids):
            jobs.append(job)
        else:
            older['jobs'].append(asdict(job))
    events = tuple(line for line in snapshot.events if any(rid in line for rid in ids))
    older['events'] = [line for line in snapshot.events if line not in events]
    return replace(snapshot, queue=visible, batches=tuple(visible_batches), jobs=tuple(jobs), events=events), older


def document(snapshot: Snapshot, server: dict, runs: Path) -> dict:
    if 'scopeKeys' in server:
        snapshot = replace(snapshot, queue={**(snapshot.queue or {}), 'tasks': server['scopeKeys']})
    _, older = split(snapshot)
    older['server'] = server.get('records', [])
    older['scope'] = server.get('scopeInfo', older['scope'])
    older['originals'] = dict(agentLog=str((runs / 'agent.log').resolve()),
                              localRegistry=str((runs / 'status-jobs').resolve()),
                              server='PrequizJob · Lecture (원본 DB 유지)')
    older['version'] = 1
    return older


def save(runs: Path, data: dict) -> Path:
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    fingerprint = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
    folder = runs / '_history' / 'runner'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'history-{fingerprint[:24]}.json'
    if path.is_file():
        stored = json.loads(path.read_text(encoding='utf-8')).get('data')
        if json.dumps(stored, ensure_ascii=False, sort_keys=True, separators=(',', ':')) != canonical:
            raise ValueError('기존 보관 기록을 확인해야 합니다.')
        return path
    temporary = folder / f'.{uuid.uuid4().hex}.tmp'
    try:
        temporary.write_text(json.dumps(dict(savedAt=datetime.now(UTC).isoformat(), sha256=fingerprint, data=data),
                                        ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def day(row: dict) -> str:
    if row.get('date'):
        return row['date']
    rid = row.get('runId', '').rsplit('/', 1)[-1]
    try:
        return datetime.strptime(rid[:6], '%y%m%d').date().isoformat()
    except ValueError:
        return ''


def grouped(data: dict) -> list[dict]:
    """지난 기록을 과목마다 한 묶음으로. 묶음 안은 강의·구분마다 한 줄 — 마지막 결과와 시도 횟수.

    서버 일감 한 줄이 시도 한 번이라, 줄을 그대로 늘어놓으면 같은 강의가 시도한 만큼 되풀이된다."""
    subjects: dict[str, dict] = {}
    for row in data.get('server', []):
        items = subjects.setdefault(row.get('subject', ''), {})
        key = (row.get('runId', ''), row.get('kind', ''))
        item = items.setdefault(key, dict(runId=key[0], kind=key[1], title=row.get('title') or key[0],
                                          date=day(row), tries=[]))
        item['tries'].append(row)
    result = []
    for subject, items in subjects.items():
        lectures = []
        for item in items.values():
            tries = sorted(item.pop('tries'), key=lambda r: r.get('id', 0), reverse=True)
            last = tries[0]
            lectures.append(dict(item, state=last.get('state', ''), count=len(tries),
                                 note=last.get('message') or last.get('stage', ''),
                                 lastAt=(last.get('finishedAt') or last.get('startedAt')
                                         or last.get('updatedAt') or last.get('createdAt', '')),
                                 firstAt=tries[-1].get('createdAt', '')))
        lectures.sort(key=lambda r: (r['date'], r['runId'], r['kind']), reverse=True)
        days = sorted(r['date'] for r in lectures if r['date'])
        counts: dict[str, int] = {}
        for lecture in lectures:
            counts[lecture['state']] = counts.get(lecture['state'], 0) + 1
        result.append(dict(subject=subject, since=days[0] if days else '', until=days[-1] if days else '',
                           counts=counts, lectures=lectures))
    result.sort(key=lambda group: group['until'], reverse=True)
    for board in data.get('batches', []):
        lectures = [dict(runId=row.get('runId', ''), kind='batch', title=row.get('title') or row.get('runId', ''),
                         date=day(row), state=group, count=1, lastAt='', firstAt='',
                         note=row.get('stage', '') + (' · ' + row['error'] if row.get('error') else ''))
                    for group in GROUPS for row in board.get(group, [])]
        if lectures:
            counts = {}
            for lecture in lectures:
                counts[lecture['state']] = counts.get(lecture['state'], 0) + 1
            result.append(dict(subject='다른 세션 일괄 작업 · ' + str(board.get('label', '')), since='', until='',
                               counts=counts, lectures=lectures, batch=True))
    return result


def rows(data: dict) -> list[tuple]:
    states = {'done': '완료', 'failed': '실패', 'canceled': '취소', 'held': '보류', 'queued': '대기',
              'running': '실행 중', 'active': '실행 중', 'attention': '확인 필요', 'pending': '대기'}
    kinds = {'pre': '예습', 'bank': '복습', 'main': '이전 복습', 'points': '포인트'}
    result = []
    for row in data.get('server', []):
        result.append((day(row), row.get('subject', ''), row.get('title') or row['runId'],
                       kinds.get(row.get('kind'), row.get('kind', '')), states.get(row.get('state'), row.get('state', '')),
                       row.get('stage') or row.get('message', ''), f"서버 작업 {row['id']}"))
    for board in data.get('batches', []):
        for group in GROUPS:
            for row in board.get(group, []):
                result.append((day(row), row.get('subject') or board.get('subject') or board.get('label', ''),
                               row.get('title') or row.get('runId', ''), '일괄 작업', states.get(group, group),
                               row.get('stage', '') + (' · ' + row['error'] if row.get('error') else ''), row.get('runId', '')))
    batch_ids = {r.get('runId') for board in data.get('batches', []) for group in GROUPS for r in board.get(group, [])}
    for job in data.get('jobs', []):
        if job['run_id'].rsplit('/', 1)[-1] not in batch_ids:
            result.append(('', job.get('owner', ''), job['title'], job['kind'], '실행 중',
                           job['stages'][-1] if job.get('stages') else '', job['run_id']))
    return result
