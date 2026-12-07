"""Study EZ 러너: 러너를 켜고 끄고, 강의별 작업과 요청 현황을 한 창에서 본다.

창은 러너를 품지 않는다 — 러너는 자기 프로세스로 돌고, 이 창이 켜고 끈다.
끄기는 러너를 죽이지 않는다: `desktop-control.json`에 적으면 러너가 새 일감을 안 받고 스스로 내려간다.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from . import desktop_control as control
from . import desktop_ui as ui
from . import history
from . import profile
from . import status_phases as phases
from .background import launch
from .status import Snapshot, collect, option, process_list, tail
from .status_window import StatusWindow, clock, minutes, step_text

ROOT = Path(__file__).resolve().parents[1]
TITLE = 'Study EZ 러너'
ICON = Path(__file__).with_name('studyez.ico')  # drawn by scripts/make_runner_icon.py
# Its own taskbar identity: without it Windows files the window under pythonw and shows Python's icon.
APP_ID = 'StudyEZ.Runner'


class JobClient:
    """The window's only door to the server: a helper run in the server runtime, next to this code."""

    def __init__(self, root: Path, runs: Path | None = None):
        self.root, self.next_read = root, 0
        # 학번 프로필이 있는 runs 폴더만 따로 알린다. 없으면 도우미가 예전처럼 자기 옆의 runs를 쓴다.
        self.runs = runs if runs and (Path(runs) / profile.NAME).is_file() else None
        self.value, self.checked_at, self.error = {}, 0, ''
        # A pinned runtime links server/.venv; a plain checkout may only have the operating one.
        places = [root] + ([runs.resolve().parent] if runs else [])
        self.python = next((p / 'server/.venv/Scripts/python.exe' for p in places
                            if (p / 'server/.venv/Scripts/python.exe').is_file()),
                           root / 'server/.venv/Scripts/python.exe')

    def call(self, action, row=None):
        env = os.environ.copy()
        for key in ('PYTHONHOME', 'UV_INTERNAL__PYTHONHOME'):
            env.pop(key, None)
        result = subprocess.run(
            [str(self.python), str(self.root / 'scripts/runner_desktop_jobs.py')],
            input=json.dumps({'action': action, **({'runs': str(self.runs)} if self.runs else {}),
                              **({k: row[k] for k in ('subject', 'runId', 'kind', 'jobId', 'to')
                                  if k in row} if row else {})}),
            cwd=self.root, env=env, encoding='utf-8', errors='replace', capture_output=True, timeout=45,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=True)
        value = json.loads(result.stdout)
        if not value.get('ok'):
            raise ValueError(value.get('error') or '작업을 처리하지 못했습니다.')
        return value.get('value', {})

    def read(self):
        if time.monotonic() >= self.next_read:
            try:
                self.value, self.checked_at, self.error = self.call('read'), time.time(), ''
            except (OSError, ValueError, subprocess.SubprocessError):
                self.error = '강의 작업 조회 실패 · 이전 상태 유지 · 다시 확인합니다.'
            self.next_read = time.monotonic() + 5
        return self.value, self.checked_at, self.error


def code_root(runs: Path) -> Path:
    """Where the agent's code lives for this runs folder: its parent when that is a checkout, else this install."""
    parent = runs.resolve().parent
    return parent if (parent / 'runner').is_dir() else ROOT


def window_title(runs: Path) -> str:
    """One window per runs folder; a cohort profile adds its label so two runners can be told apart."""
    try:
        found = profile.read(runs)
    except profile.ProfileError:
        return f'{TITLE} — 프로필 오류'
    return f'{TITLE} — {found.label}' if found else TITLE


def ensure_agent(root: Path, runs: Path | None = None):
    """Serialize launches across windows; never guess that a failed query means idle."""
    runs = runs or root / 'runs'
    with control.locked(runs):
        processes = process_list()
        snapshot = collect(runs, processes=processes)
        if snapshot.agent_pid:
            return
        # Also recognize a just-launched interpreter before it writes agent.lock.
        for process in processes:
            command = process.get('CommandLine') or ''
            if re.search(r'-m\s+runner\s+agent\b', command) and option(command, '--runs'):
                if Path(option(command, '--runs')).resolve() == runs.resolve():
                    return
        lock = runs / 'agent.lock'
        if lock.exists() and time.time() - lock.stat().st_mtime < 90:
            raise ValueError('기존 러너 종료를 확인 중입니다. 잠시 뒤 켜 주세요.')
        # Match scripts/agent.ps1. A uv proxy can run here but fail when the
        # authoring worker launches the same executable to inspect a PDF.
        runtime = next((path for path in (Path.home() / 'anaconda3/python.exe',
                                         Path.home() / 'miniconda3/python.exe',
                                         root / '.venv/Scripts/python.exe') if path.is_file()),
                       root / '.venv/Scripts/python.exe')
        if not runtime.is_file():
            raise ValueError('러너 실행 환경을 찾지 못했습니다.')
        process = launch([str(runtime), '-u', '-m', 'runner', 'agent', '--runs', str(runs)],
                         cwd=root, log=runs / 'agent.log')
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if lock.exists() and time.time() - lock.stat().st_mtime < 5:
                return
            if process.poll() is not None:
                raise ValueError('러너를 켜지 못했습니다. 로그에서 시간표·자료 상태를 확인해 주세요.')
            time.sleep(0.25)
        raise ValueError('러너 시작 확인이 지연되고 있습니다. 새로고침한 뒤 확인해 주세요.')


LABELS = {'queued': '차례 대기', 'running': '실행 중', 'held': '보류', 'done': '완료',
          'failed': '실패 · 확인 필요', 'canceled': '취소', 'ready': '시작 가능', 'unavailable': '자료 대기'}
# Colour only what needs a second look; a finished or waiting row stays plain.
STATE_TAGS = {'running': 'accent', 'failed': 'red', 'held': 'amber', 'canceled': 'muted', 'unavailable': 'muted'}
SHORT = {**LABELS, 'failed': '실패'}
KINDS = {'pre': '예습', 'bank': '복습', 'points': '포인트', 'main': '이전 복습', 'batch': '일괄 작업'}
SECTIONS = ('choose', 'queue', 'running', 'finished')
FINISHED_ORDER = {'failed': 0, 'canceled': 1, 'done': 2}
LOG_LINES = 40
PAGES = [('now', '지금'), ('lectures', '이번 블럭 강의'), ('requests', '요청 현황'),
         ('history', '지난 블럭 기록'), ('log', '로그')]
LECTURE_FILTERS = [('all', '전체'), ('ready', '시작 가능'), ('open', '진행 중'), ('done', '끝남'),
                   ('attention', '확인 필요'), ('unavailable', '자료 대기')]
REQUEST_FILTERS = [('all', '전체'), ('open', '진행 중'), ('people', '사람이 요청'), ('auto', '자동')]
OWN = ('로컬 러너', '서버 러너')


# ── rows ────────────────────────────────────────────────────────────────
def state_label(row):
    label = LABELS.get(row['state'], row['state'])
    if row.get('cancelRequested'):
        return '취소 확인 중'
    if row.get('choice') and row['state'] == 'running':
        return '중지 확인 중' if row['choice'] == 'stopped' else '취소 확인 중'
    if row.get('choice') == 'stopped' and row['state'] != 'done':
        return '중지됨' if row['state'] != 'running' else label
    if row.get('choice') == 'canceled' and row['state'] != 'done':
        return '취소 확인 중' if row['state'] in ('queued', 'held') else '취소'
    return label


def section_of(row):
    state = row['state']
    if state == 'running':
        return 'running'
    if state == 'queued':
        return 'queue'
    if state in FINISHED_ORDER:
        return 'finished'
    return 'choose'


def sections(rows, waiting=()):
    """Split this block's task rows by where they are in the flow, each in display order."""
    found = {key: [] for key in SECTIONS}
    for row in rows:
        found[section_of(row)].append(row)
    order = {(w.get('runId'), w.get('kind')): i for i, w in enumerate(waiting)}
    by_run = {}
    for i, w in enumerate(waiting):
        by_run.setdefault(w.get('runId'), i)
    def place(row):
        return order.get((row['runId'], row['kind']), by_run.get(row['runId'], len(order)))
    found['queue'].sort(key=lambda r: (place(r), r.get('date', ''), r['runId']))
    found['finished'].sort(key=lambda r: r.get('date', ''), reverse=True)
    found['finished'].sort(key=lambda r: FINISHED_ORDER[r['state']])
    return found


def detail_text(row):
    return (row.get('stage') or row.get('reason') or row.get('message') or
            ('수동 시작만 가능' if row.get('manualOnly') else ''))


def plain(text) -> str:
    """A note for a one-line cell: drop the log path the runner appends, keep the sentence."""
    return re.sub(r'\s*\(로그: [^)]*\)?', '', text or '').strip()


def lecture_filter(row) -> str:
    state = row['state']
    return {'ready': 'ready', 'done': 'done', 'unavailable': 'unavailable',
            'failed': 'attention', 'canceled': 'attention'}.get(state, 'open')


# ── times ───────────────────────────────────────────────────────────────
def local(iso):
    try:
        value = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return (value.replace(tzinfo=UTC) if value.tzinfo is None else value).astimezone()


def when(iso, now: float | None = None) -> str:
    """오늘 16:32 · 어제 09:10 · 11-26 15:01. 빈 값은 빈 글자."""
    value = local(iso)
    if value is None:
        return ''
    today = datetime.fromtimestamp(now if now is not None else time.time()).date()
    days = (today - value.date()).days
    return ('오늘' if days == 0 else '어제' if days == 1 else f'{value:%m-%d}') + f' {value:%H:%M}'


def took(start, end) -> str:
    first, last = local(start), local(end)
    if first is None or last is None or last < first:
        return ''
    return minutes((last - first).total_seconds())


def who(row) -> str:
    return row.get('by') or ('자동' if row.get('origin') == 'auto' else '')


def attempt_line(attempt, now=None) -> str:
    """One try: when it was asked, when it began, how and when it ended."""
    parts = [f"{when(attempt.get('createdAt'), now)} 요청 ({who(attempt) or '요청자 기록 없음'})"]
    if attempt.get('startedAt'):
        parts.append(f"{when(attempt['startedAt'], now)} 시작")
    label = LABELS.get(attempt.get('state'), attempt.get('state', ''))
    if attempt.get('finishedAt'):
        spent = took(attempt.get('startedAt'), attempt['finishedAt'])
        parts.append(f"{when(attempt['finishedAt'], now)} {label}" + (f' · {spent} 걸림' if spent else ''))
    else:
        parts.append(label)
    return '  →  '.join(parts)


def last_try(row, now=None) -> str:
    attempts = row.get('attempts') or []
    if not attempts:
        return ''
    latest = attempts[0]
    count = row.get('attemptCount', len(attempts))
    return when(latest.get('startedAt') or latest.get('createdAt'), now) + (f' · {count}번째' if count > 1 else '')


def kind_label(row) -> str:
    return 'Main-Quiz' if row.get('rootGeneration') else KINDS.get(row.get('kind'), row.get('kind', ''))


# ── running cards ───────────────────────────────────────────────────────
def running_cards(snapshot: Snapshot, value: dict, phase_info: dict, typical: dict) -> list[dict]:
    """Everything running now, with where it is and when it should end. Pure: no widgets, no files.

    This PC's runner jobs come from its processes; a job the server calls running that has no process
    here is still shown, marked as the server's view. Other sessions' jobs keep the current-block filter."""
    now = snapshot.checked_at
    lag = max(0, int(now - snapshot.queue_checked_at)) if snapshot.queue_checked_at else 0
    rows = [r for r in (value.get('requests') or value.get('running') or []) if r.get('state') == 'running']
    tasks = value.get('tasks', [])
    names = {r['runId']: r['title'] for r in [*tasks, *value.get('requests', [])]
             if r.get('title') and r['title'] != r.get('runId')}
    scoped, _ = history.split(snapshot)
    jobs = [j for j in snapshot.jobs if j.owner == '로컬 러너'] + [j for j in scoped.jobs if j.owner != '로컬 러너']
    cards, used = [], set()
    for job in jobs:
        own = job.owner == '로컬 러너'
        wanted = 'points' if job.kind == '출제 포인트 준비' else 'bank'
        found = [r for r in rows if own and r['runId'] == job.run_id and (not job.subject or r['subject'] == job.subject)]
        row = next((r for r in found if r['kind'] == wanted), found[0] if found else None)
        if row:
            used.add(row['id'])
        title = job.title if job.title != job.run_id else names.get(job.run_id, job.title)
        if row and row.get('title') and row['title'] != row['runId']:
            title = row['title']
        elapsed = row['elapsedSeconds'] + lag if row else None
        card = dict(key=(job.run_id, job.pid), id=row['id'] if row else None, runId=job.run_id, title=title,
                    subject=(row or {}).get('subject') or job.subject, owner=job.owner,
                    kind='Main-Quiz' if job.generation or (row or {}).get('rootGeneration') else
                    (kind_label(row) if row else job.kind),
                    serverKind=(row or {}).get('kind', wanted), by=who(row) if row else '',
                    startedAt=(row or {}).get('startedAt', ''), elapsed=elapsed, remaining=None, finish=None,
                    fraction=None, late=False, phase=None, lines=job.lines, stages=job.stages,
                    stage=step_text(job.stages[-1] if job.stages else (row or {}).get('stage') or job.kind, row or {}),
                    note='')
        info = phase_info.get(job.run_id) if own else None
        if info == 'published':
            card.update(phase=len(phases.PHASES), note='게시 완료 · 근거 보강 중 (문항은 이미 올라감)')
        elif info:
            result, _ = info
            card['phase'] = result.phase
            card['names'] = getattr(result, 'names', ()) or ()
            # The step in time-sized pieces (검토·수정 one batch at a time), the same words the site shows.
            name = (f'{result.label} ({result.index}/{result.total}단계)' if result.total else
                    result.label or phases.PHASES[result.phase])
            card['step'] = name
            if result.remaining is None:
                card['note'] = f'{name} · 예상 시간은 지난 기록이 더 쌓이면 표시'
            else:
                card.update(remaining=result.remaining, late=result.overrun)
                if result.overrun:
                    card['note'] = (f'{name} · 평소보다 길어지는 중 · 이 단계 {minutes(result.in_phase)}째 '
                                    f'(평소 {minutes(result.usual)})')
        elif row and row.get('etaSeconds'):
            card['remaining'] = max(0, row['etaSeconds'] - lag)
        if card['remaining'] is not None:
            card['finish'] = now + card['remaining']
            card['fraction'] = phases.fraction(elapsed or 0, card['remaining'], card['late'])
            if not card['note']:
                card['note'] = ' · '.join(x for x in (card.get('step', ''), f"약 {minutes(card['remaining'])} 남음",
                                                      f"{clock(card['finish'], now)} 완료 예상") if x)
        cards.append(card)
    for row in rows:
        if row['id'] in used:
            continue
        remaining = max(0, row['etaSeconds'] - lag) if row.get('etaSeconds') else None
        elapsed = row.get('elapsedSeconds', 0) + lag
        cards.append(dict(key=(row['runId'], row['id']), id=row['id'], runId=row['runId'],
                          title=row.get('title') or names.get(row['runId'], row['runId']), subject=row['subject'],
                          owner='서버 러너', kind=kind_label(row), serverKind=row['kind'], by=who(row),
                          startedAt=row.get('startedAt', ''), elapsed=elapsed, remaining=remaining,
                          finish=now + remaining if remaining is not None else None,
                          fraction=phases.fraction(elapsed, remaining, False) if remaining is not None else None,
                          late=False, phase=None, lines=(), stages=(),
                          stage=step_text(row.get('stage') or '러너 작업 중', row),
                          note=f'약 {minutes(remaining)} 남음 · {clock(now + remaining, now)} 완료 예상'
                          if remaining is not None else ''))
    return cards


def card_meta(card, now=None) -> str:
    parts = [card['kind']] + ([card['subject']] if card['subject'] else [])
    if card['owner'] not in OWN:
        parts.append(card['owner'])
    if card['by']:
        parts.append(f"요청 {card['by']}")
    if card['startedAt']:
        parts.append(f"{when(card['startedAt'], now)} 시작")
    if card['elapsed'] is not None:
        parts.append(f"{minutes(card['elapsed'])} 경과")
    return '  ·  '.join(parts)


def request_rows(value: dict, cards: list[dict], now: float) -> list[dict]:
    """Every request on the board, whoever asked: when, by whom, where it is, when it ends."""
    order = {row['id']: place for place, row in enumerate(value.get('waiting', []), 1)}
    by_id = {card['id']: card for card in cards if card.get('id') is not None}
    result = []
    for row in value.get('requests', []):
        state, card = row['state'], by_id.get(row['id'])
        if state == 'running':
            end = card['note'] if card and card['remaining'] is not None else '예상 없음'
            if card and card.get('step') and card['remaining'] is None:
                end = f"{card['step']} · 예상 없음"
            elif card and not card.get('step') and card['phase'] is not None and card['phase'] < len(phases.PHASES):
                end = f"{phases.PHASES[card['phase']]} 중 · {end}"
        elif state == 'queued':
            end = f"차례 {order[row['id']]}번째" if row['id'] in order else '차례 대기'
            if row.get('resumeAt'):
                end += f" · {when(row['resumeAt'], now)} 이후"
        elif state == 'done':
            spent = took(row.get('startedAt'), row.get('finishedAt'))
            end = when(row.get('finishedAt') or row.get('updatedAt'), now) + (f' · {spent} 걸림' if spent else '')
        else:
            end = when(row.get('finishedAt') or row.get('updatedAt'), now)
        rank = (0, row.get('startedAt', '')) if state == 'running' else \
            (1, order.get(row['id'], 10 ** 6)) if state == 'queued' else (2, 0)
        result.append(dict(id=row['id'], rank=rank, created=row.get('createdAt', ''), state=state,
                           person=bool(row.get('by')) and row.get('by') != '러너', auto=row.get('origin') == 'auto',
                           values=(when(row.get('createdAt'), now), who(row) or '–', row['subject'],
                                   row.get('title') or row['runId'], kind_label(row),
                                   SHORT.get(state, state), when(row.get('startedAt'), now), end),
                           detail='\n'.join(x for x in (
                               f"{row.get('title') or row['runId']} · {row['subject']} · {kind_label(row)}",
                               attempt_line(row, now), row.get('stage', ''), row.get('message', '')) if x)))
    newest = sorted(result, key=lambda r: r['created'], reverse=True)
    return sorted(newest, key=lambda r: r['rank'])


# ── window ──────────────────────────────────────────────────────────────
def set_window_icons(root: tk.Misc, path: Path) -> list:
    """Hand Windows the .ico frames at this display's exact icon sizes (WM_SETICON big and small).

    Tk's own `iconbitmap` gives the taskbar a frame for 100% scale, which Windows then enlarges — at 200% the
    icon was visibly blurry next to other apps (2026-11-29). Returns the handles: they must live as long as the window.
    """
    if os.name != 'nt':
        return []
    import ctypes
    user = ctypes.windll.user32
    user.LoadImageW.restype = ctypes.c_void_p
    user.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    user.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    user.GetParent.restype = ctypes.c_void_p
    user.GetParent.argtypes = [ctypes.c_void_p]
    frame = user.GetParent(root.winfo_id()) or root.winfo_id()  # the wrapper window the taskbar sees
    handles = []
    for which, metric in ((1, 11), (0, 49)):  # ICON_BIG ← SM_CXICON, ICON_SMALL ← SM_CXSMICON
        size = user.GetSystemMetrics(metric)
        handle = user.LoadImageW(None, str(path), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if handle:
            user.SendMessageW(frame, 0x80, which, handle)  # WM_SETICON
            handles.append(handle)
    return handles


class DesktopWindow:
    # Same file scan as the read-only monitor; it only needs runs, typical and typical_at.
    read_phases = StatusWindow.read_phases

    def __init__(self, root, runs, interval=5, *, client=None, start_agent=None, auto_start=True, choose=None):
        self.root, self.runs, self.interval = root, runs, interval
        self.client = client or JobClient(ROOT, runs)
        self.start_agent = start_agent or (lambda: ensure_agent(code_root(runs), runs))
        self.choose = choose or self.dialog
        self.auto = control.AutoStart(time.monotonic())
        if not auto_start:
            self.auto.cancel()
        self.results: queue.Queue = queue.Queue()
        self.actions: queue.Queue = queue.Queue()
        self.fetching, self.next_check = False, 0.0
        self.busy, self.closed = False, False
        self.snapshot: Snapshot | None = None
        self.full_snapshot: Snapshot | None = None
        self.phase_info, self.typical, self.typical_at = {}, {}, 0.0
        self.value: dict = {}
        self.task_rows, self.section_rows = [], {key: [] for key in SECTIONS}
        self.cards: list[dict] = []
        self.requests: list[dict] = []
        self.status_message = ''
        self.power = 'unknown'
        self.power_wish = None
        self.page = 'now'
        self.filters = {'lectures': 'all', 'requests': 'all'}
        self.keys: dict = {}
        self.row_buttons: list = []   # (button, action, task key) for every per-row control on the first page
        self.card_buttons: list = []  # the same for running cards, plus the run id
        self.card_widgets: list = []
        self.history_state = 'empty'
        self.history_results: queue.Queue = queue.Queue()
        ui.setup(root)
        root.title(window_title(runs))
        width, height, left, top = ui.fit(root, 1180, 780)
        root.geometry(f'{width}x{height}+{left}+{top}')
        root.minsize(min(ui.px(980), width), min(ui.px(620), height))
        root.configure(bg=ui.BG)
        try:
            if ICON.is_file() and os.name == 'nt':
                root.iconbitmap(default=str(ICON))
                root.update_idletasks()
                self.icon_handles = set_window_icons(root, ICON)
            else:
                self.icon = ui.icon(root)
                root.iconphoto(True, self.icon)
        except tk.TclError:
            pass
        self.build()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind_all('<MouseWheel>', self.wheel)
        self.show('now')
        self.request()
        self.desktop_tick()

    # ── layout ──────────────────────────────────────────────────────────
    def build(self):
        px = ui.px
        rail = tk.Frame(self.root, bg=ui.RAIL, width=px(236))
        rail.pack(side='left', fill='y')
        rail.pack_propagate(False)
        tk.Frame(self.root, bg=ui.LINE, width=1).pack(side='left', fill='y')
        brand = tk.Frame(rail, bg=ui.RAIL)
        brand.pack(fill='x', padx=px(20), pady=(px(22), px(16)))
        ui.label(brand, 'Study EZ', 15, bold=True).pack(side='left')
        ui.label(brand, '러너', 10, ui.MUTED).pack(side='left', padx=(px(6), 0), pady=(px(4), 0))

        power = ui.card(rail)
        power.pack(fill='x', padx=px(14))
        inside = tk.Frame(power, bg=ui.BG)
        inside.pack(fill='x', padx=px(14), pady=px(14))
        head = tk.Frame(inside, bg=ui.BG)
        head.pack(fill='x')
        self.power_dot = tk.Canvas(head, width=px(10), height=px(10), bg=ui.BG, highlightthickness=0)
        self.power_dot.pack(side='left', padx=(0, px(8)))
        self.power_title = ui.label(head, '확인 중…', 12, bold=True)
        self.power_title.pack(side='left')
        self.power_note = ui.label(inside, '', 9, ui.SUB, wraplength=px(180))
        self.power_note.pack(fill='x', pady=(px(6), px(12)))
        self.power_button = ui.Button(inside, '러너 켜기', self.toggle_power, 'primary')
        self.power_button.pack(fill='x')
        self.power_button.able(False)

        nav = tk.Frame(rail, bg=ui.RAIL)
        nav.pack(fill='x', pady=(px(18), 0))
        self.nav = {}
        for key, caption in PAGES:
            row = tk.Frame(nav, bg=ui.RAIL, cursor='hand2')
            row.pack(fill='x', padx=px(10), pady=px(1))
            mark = tk.Frame(row, bg=ui.RAIL, width=px(3))
            mark.pack(side='left', fill='y')
            name = tk.Label(row, text=caption, bg=ui.RAIL, fg=ui.SUB, font=(ui.FONT, 10), anchor='w',
                            padx=px(10), pady=px(8))
            name.pack(side='left', fill='x', expand=True)
            count = tk.Label(row, text='', bg=ui.RAIL, fg=ui.MUTED, font=(ui.FONT, 9), padx=px(10))
            count.pack(side='right')
            for widget in (row, name, count):
                widget.bind('<Button-1>', lambda _, k=key: self.show(k))
            self.nav[key] = (row, mark, name, count)

        foot = tk.Frame(rail, bg=ui.RAIL)
        foot.pack(side='bottom', fill='x', padx=px(20), pady=px(16))
        self.scope_label = ui.label(foot, '', 9, ui.MUTED, wraplength=px(196))
        self.scope_label.pack(fill='x')
        self.clock = ui.label(foot, '', 9, ui.MUTED, wraplength=px(196))
        self.clock.pack(fill='x', pady=(px(4), px(6)))
        self.refresh = ui.Button(foot, '새로고침', self.refresh_now, 'ghost', padx=0, pady=0)
        self.refresh.pack(anchor='w')

        main = tk.Frame(self.root, bg=ui.BG)
        main.pack(side='left', fill='both', expand=True)
        notice = tk.Frame(main, bg=ui.BG)
        notice.pack(fill='x', padx=px(32), pady=(px(18), 0))
        self.notice_label = ui.label(notice, '', 10, ui.SUB)
        self.notice_label.pack(side='left', fill='x', expand=True)
        self.cancel_auto = ui.Button(notice, '자동 시작 취소', self.cancel_countdown, 'tonal')
        self.cancel_auto.pack(side='right')
        self.holder = tk.Frame(main, bg=ui.BG)
        self.holder.pack(fill='both', expand=True)
        self.pages = {'now': self.build_now(), 'lectures': self.build_lectures(), 'requests': self.build_requests(),
                      'history': self.build_history(), 'log': self.build_log()}

    def page_frame(self, title, note=''):
        px = ui.px
        frame = tk.Frame(self.holder, bg=ui.BG)
        head = tk.Frame(frame, bg=ui.BG)
        head.pack(fill='x', padx=px(32), pady=(px(14), px(12)))
        ui.label(head, title, 19, bold=True).pack(side='left')
        sub = ui.label(head, note, 10, ui.MUTED)
        sub.pack(side='left', padx=(px(12), 0), pady=(px(6), 0))
        return frame, head, sub

    def chips(self, parent, name, options):
        row = tk.Frame(parent, bg=ui.BG)
        found = {}
        for key, caption in options:
            chip = tk.Label(row, text=caption, font=(ui.FONT, 9), padx=ui.px(10), pady=ui.px(4), cursor='hand2')
            chip.pack(side='left', padx=(0, ui.px(6)))
            chip.bind('<Button-1>', lambda _, k=key: self.set_filter(name, k))
            found[key] = (chip, caption)
        return row, found

    def paint_chips(self, name, found, counts):
        for key, (chip, caption) in found.items():
            chosen = self.filters[name] == key
            chip.configure(text=f'{caption} {counts.get(key, 0)}', bg=ui.ACCENT_SOFT if chosen else ui.SOFT,
                           fg=ui.ACCENT if chosen else ui.SUB)

    def section_title(self, parent, text):
        row = tk.Frame(parent, bg=ui.BG)
        row.pack(fill='x', padx=ui.px(32), pady=(ui.px(20), ui.px(8)))
        ui.label(row, text, 11, bold=True).pack(side='left')
        count = ui.label(row, '', 10, ui.MUTED)
        count.pack(side='left', padx=(ui.px(8), 0))
        return count

    def build_now(self):
        px = ui.px
        frame, _, self.now_note = self.page_frame('지금')
        self.now_scroll = ui.Scrolled(frame)
        self.now_scroll.pack(fill='both', expand=True)
        body = self.now_scroll.body
        tiles = tk.Frame(body, bg=ui.BG)
        tiles.pack(fill='x', padx=px(32))
        self.tiles = {}
        for column, (key, caption) in enumerate([('running', '실행 중'), ('queue', '대기'), ('today', '오늘 끝남'),
                                                 ('attention', '확인 필요')]):
            tiles.grid_columnconfigure(column, weight=1, uniform='tile')
            tile = ui.card(tiles)
            tile.grid(row=0, column=column, sticky='nsew', padx=(0, px(10) if column < 3 else 0))
            number = ui.label(tile, '–', 20, bold=True)
            number.pack(anchor='w', padx=px(16), pady=(px(12), 0))
            ui.label(tile, caption, 9, ui.MUTED).pack(anchor='w', padx=px(16), pady=(0, px(12)))
            self.tiles[key] = number
        self.banner = tk.Frame(body, bg=ui.AMBER_SOFT)
        self.banner_text = tk.Label(self.banner, bg=ui.AMBER_SOFT, fg=ui.AMBER, font=(ui.FONT, 10), anchor='w',
                                    padx=px(16), pady=px(10))
        self.banner_text.pack(side='left', fill='x', expand=True)
        self.running_count = self.section_title(body, '실행 중')
        self.cards_frame = tk.Frame(body, bg=ui.BG)
        self.cards_frame.pack(fill='x', padx=px(32))
        self.queue_count = self.section_title(body, '대기')
        self.queue_frame = tk.Frame(body, bg=ui.BG)
        self.queue_frame.pack(fill='x', padx=px(32))
        self.attention_count = self.section_title(body, '확인 필요')
        self.attention_frame = tk.Frame(body, bg=ui.BG)
        self.attention_frame.pack(fill='x', padx=px(32), pady=(0, px(28)))
        return frame

    def build_lectures(self):
        px = ui.px
        frame, _, self.lectures_note = self.page_frame('이번 블럭 강의')
        row, self.lecture_chips = self.chips(frame, 'lectures', LECTURE_FILTERS)
        row.pack(fill='x', padx=px(32), pady=(0, px(8)))
        detail = ui.card(frame)
        detail.pack(side='bottom', fill='x', padx=px(32), pady=(px(10), px(22)))
        top = tk.Frame(detail, bg=ui.BG)
        top.pack(fill='x', padx=px(16), pady=(px(12), px(8)))
        self.selection_label = ui.label(top, '강의를 고르면 시도 기록과 마지막 로그가 보입니다.', 10, ui.SUB)
        self.selection_label.pack(side='left', fill='x', expand=True)
        self.lecture_buttons = {}
        for action, caption, kind in [('cancel', '취소', 'danger'), ('stop', '중지', 'tonal'), ('start', '시작 · 재개', 'primary')]:
            button = ui.Button(top, caption, lambda a=action: self.job_action(a), kind)
            button.pack(side='right', padx=(px(6), 0))
            button.able(False)
            self.lecture_buttons[action] = button
        self.result_log = ui.text_box(detail, height=9)
        self.result_log.pack(fill='x', padx=px(16), pady=(0, px(14)))
        holder, self.lecture_table = ui.table(frame, [
            ('date', '날짜', 60, False), ('title', '강의', 250, True), ('kind', '구분', 56, False),
            ('state', '상태', 112, False), ('tried', '마지막 시도', 136, False), ('detail', '메모', 200, True)], height=8)
        holder.pack(fill='both', expand=True, padx=px(24))
        self.lecture_table.bind('<<TreeviewSelect>>', lambda _: self.on_select())
        return frame

    def build_requests(self):
        px = ui.px
        frame, _, _ = self.page_frame('요청 현황', '누가 언제 요청했고, 어디까지 왔고, 언제 끝나는지')
        row, self.request_chips = self.chips(frame, 'requests', REQUEST_FILTERS)
        row.pack(fill='x', padx=px(32), pady=(0, px(8)))
        self.request_detail = ui.text_box(frame, height=5)
        self.request_detail.pack(side='bottom', fill='x', padx=px(32), pady=(px(10), px(22)))
        holder, self.request_table = ui.table(frame, [
            ('asked', '요청', 94, False), ('by', '요청자', 76, False), ('subject', '과목', 104, False),
            ('title', '강의', 170, True), ('kind', '구분', 74, False), ('state', '상태', 70, False),
            ('started', '시작', 94, False), ('end', '끝 · 예상', 176, True)], height=10)
        holder.pack(fill='both', expand=True, padx=px(24))
        self.request_table.bind('<<TreeviewSelect>>', lambda _: self.show_request())
        return frame

    def build_history(self):
        px = ui.px
        frame, head, self.history_note = self.page_frame('지난 블럭 기록', '과목마다 묶어 강의별 마지막 결과와 시도 횟수를 보여 줍니다.')
        self.history_button = ui.Button(head, '불러오기', self.load_history, 'tonal')
        self.history_button.pack(side='right')
        self.history_detail = ui.text_box(frame, height=4)
        self.history_detail.pack(side='bottom', fill='x', padx=px(32), pady=(px(10), px(22)))
        holder, self.history_table = ui.table(frame, [
            ('kind', '구분', 66, False), ('state', '마지막 결과', 96, False), ('tried', '마지막 시도', 116, False),
            ('count', '시도', 50, False), ('note', '기록', 220, True)], height=12, tree=True)
        self.history_table.heading('#0', text='과목 · 강의', anchor='w')
        self.history_table.column('#0', width=px(300), minwidth=px(120), stretch=True)
        holder.pack(fill='both', expand=True, padx=px(24))
        self.history_table.bind('<<TreeviewSelect>>', lambda _: self.show_history_row())
        self.history_notes = {}
        return frame

    def build_log(self):
        frame, _, _ = self.page_frame('로그', '러너가 남긴 마지막 줄과 실행 중인 작업의 단계')
        self.log = ui.text_box(frame, height=20)
        self.log.pack(fill='both', expand=True, padx=ui.px(32), pady=(0, ui.px(22)))
        return frame

    # ── navigation ──────────────────────────────────────────────────────
    def show(self, key):
        self.page = key
        for name, frame in self.pages.items():
            if name == key:
                frame.pack(fill='both', expand=True)
            else:
                frame.pack_forget()
        for name, (row, mark, label, count) in self.nav.items():
            chosen = name == key
            back = ui.BG if chosen else ui.RAIL
            row.configure(bg=back)
            mark.configure(bg=ui.ACCENT if chosen else ui.RAIL)
            label.configure(bg=back, fg=ui.TEXT if chosen else ui.SUB,
                            font=(ui.FONT, 10, 'bold') if chosen else (ui.FONT, 10))
            count.configure(bg=back)
        if key == 'history' and self.history_state == 'empty':
            self.load_history()

    def set_filter(self, name, key):
        self.filters[name] = key
        self.keys.pop(name, None)
        if self.snapshot:
            self.render_lectures() if name == 'lectures' else self.render_requests()

    def wheel(self, event):
        """The wheel scrolls the page; a list or log under the pointer takes it first."""
        from tkinter import ttk
        if isinstance(event.widget, (tk.Text, tk.Listbox, ttk.Treeview)) or self.page != 'now':
            return None
        self.now_scroll.wheel(event.delta)
        return 'break'

    # ── reading ─────────────────────────────────────────────────────────
    def request(self):
        if self.fetching:
            return
        self.fetching = True
        def read():
            try:
                result = collect(self.runs)
            except Exception as error:
                result = Snapshot(time.time(), None, None, (), (), f'상태 확인 오류 ({type(error).__name__})')
            value, checked, error = self.client.read()
            result = replace(result, queue=value, queue_checked_at=checked, queue_error=error)
            self.results.put((result, self.read_phases(result)))
        threading.Thread(target=read, daemon=True, name='runner-desktop-reader').start()

    def refresh_now(self):
        self.client.next_read = 0
        self.request()

    # ── selection and actions ───────────────────────────────────────────
    @staticmethod
    def row_id(row):
        return control.job_key(row['subject'], row['runId'], row['kind'])

    def task(self, key):
        return next((row for row in self.task_rows if self.row_id(row) == key), None)

    def selected(self):
        chosen = self.lecture_table.selection()
        return self.task(chosen[0]) if chosen else None

    def on_select(self):
        self.show_result_log(self.selected())
        self.update_buttons()

    def user_off(self) -> bool:
        state = control.read(self.runs)
        return bool(state.get('paused') or state.get('stopping'))

    def allowed(self, action, row, off, fresh):
        if not (row and fresh and not self.busy):
            return False
        if action == 'start':
            return (row['ready'] and not off and row['state'] not in ('running', 'queued', 'done')
                    and not row.get('cancelRequested'))
        if action == 'stop':
            return row['state'] in ('queued', 'running') and not row.get('choice') and not row.get('cancelRequested')
        return row['state'] != 'done' and row.get('choice') != 'canceled' and not row.get('cancelRequested')

    def fresh(self) -> bool:
        return bool(self.snapshot and self.snapshot.queue_checked_at and not self.snapshot.queue_error)

    def update_buttons(self):
        off, fresh = self.user_off(), self.fresh()
        row = self.selected()
        for action, button in self.lecture_buttons.items():
            button.able(self.allowed(action, row, off, fresh))
        for button, action, key in self.row_buttons:
            if action == 'move':
                # key is whether the line can go that way at all (first line has no front, last no back).
                button.able(bool(key) and fresh and not self.busy)
            else:
                button.able(self.allowed(action, self.task(key), off, fresh))

    def cancel_countdown(self):
        self.auto.cancel()
        self.status_message = '자동 시작을 취소했습니다. 「러너 켜기」나 강의의 시작을 누르면 켜집니다.'

    def job_action(self, action):
        row = self.selected()
        if row:
            self.perform(action, row)

    def move(self, job_id, to):
        """Put a waiting line first or last. The runner reads the same order the next time it asks for work."""
        self.perform('move', {'jobId': job_id, 'to': to})

    def row_action(self, action, key):
        row = self.task(key)
        if row:
            self.perform(action, row)

    def open_lecture(self, key):
        """Jump from a line on the first page to that lecture's attempts and log."""
        self.filters['lectures'] = 'all'
        self.keys.pop('lectures', None)
        self.render_lectures()
        self.show('lectures')
        if self.lecture_table.exists(key):
            self.lecture_table.selection_set(key)
            self.lecture_table.see(key)
            self.on_select()

    def working(self) -> int:
        return sum(1 for card in self.cards if card['owner'] in OWN)

    def toggle_power(self):
        self.auto.cancel()
        if self.power in ('off', 'held'):
            self.perform('on')
        elif self.power == 'stopping':
            self.perform('keep')
        elif self.power == 'on':
            count = self.working()
            if not count:
                self.perform('off')
                return
            choice = self.choose('러너 끄기', f'작업 {count}개가 돌고 있습니다. 어떻게 끌까요?', [
                ('off-finish', '끝나면 끄기', '도는 작업은 끝까지 하고, 새 일감은 받지 않습니다.', 'primary'),
                ('off-now', '지금 멈추고 끄기', '도는 작업을 멈춥니다. 만들던 자료는 남기고, 다시 켜면 그 단계부터 이어 갑니다.', 'tonal')])
            if choice:
                self.perform(choice)

    def dialog(self, title, body, options):
        """Modal choice. options = (key, caption, note, kind). Returns the chosen key, '' when dismissed."""
        px = ui.px
        top = tk.Toplevel(self.root, bg=ui.BG)
        top.title(title)
        top.transient(self.root)
        top.resizable(False, False)
        chosen = {'key': ''}
        box = tk.Frame(top, bg=ui.BG)
        box.pack(padx=px(28), pady=px(24))
        ui.label(box, title, 14, bold=True).pack(fill='x')
        ui.label(box, body, 10, ui.SUB, wraplength=px(400)).pack(fill='x', pady=(px(6), px(16)))
        def pick(key):
            chosen['key'] = key
            top.destroy()
        for key, caption, note, kind in options:
            ui.Button(box, caption, lambda k=key: pick(k), kind, pady=px(8)).pack(fill='x')
            ui.label(box, note, 9, ui.MUTED, wraplength=px(400)).pack(fill='x', pady=(px(4), px(12)))
        ui.Button(box, '취소', top.destroy, 'ghost').pack(anchor='e')
        top.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - top.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_height()) // 3
        top.geometry(f'+{max(x, 0)}+{max(y, 0)}')
        top.grab_set()
        self.root.wait_window(top)
        return chosen['key']

    def close(self):
        """Closing the window never stops the runner by itself: it asks, once, while the runner is on."""
        self.auto.cancel()
        if self.snapshot and self.snapshot.agent_pid and not control.stopping(self.runs):
            count = self.working()
            choice = self.choose('프로그램 닫기', '러너가 켜져 있습니다. 창만 닫으면 러너는 계속 돕니다.', [
                ('off', '끝나면 러너도 끄기' if count else '러너도 끄기',
                 f'도는 작업 {count}개를 마치면 러너가 꺼집니다. 새 일감은 받지 않습니다.' if count
                 else '러너를 끄고 창을 닫습니다. 다시 열어 「러너 켜기」를 눌러야 일감을 받습니다.', 'primary'),
                ('leave', '러너는 켜 두고 닫기', '창만 닫습니다. 러너는 계속 일감을 받아 처리합니다.', 'tonal')])
            if not choice:
                return
            if choice == 'off':
                try:
                    control.set_stopping(self.runs, True)
                except (OSError, ValueError, TimeoutError) as error:
                    self.status_message = f'러너를 끄지 못했습니다 · {error}'
                    return
        self.closed = True
        self.root.destroy()

    def perform(self, action, row=None):
        self.auto.cancel()
        if self.busy:
            return
        self.busy = True
        self.status_message = '요청을 처리 중입니다…'
        self.update_buttons()
        def run():
            try:
                if action == 'on':
                    if control.read(self.runs).get('paused'):
                        self.client.call('resume')
                    control.set_stopping(self.runs, False)
                    self.start_agent()
                elif action == 'keep':
                    control.set_stopping(self.runs, False)
                elif action in ('off', 'off-finish'):
                    control.set_stopping(self.runs, True)
                elif action == 'off-now':
                    self.client.call('pause')
                    control.set_stopping(self.runs, True)
                else:
                    self.client.call(action, row)
                    if action in ('start', 'auto'):
                        self.start_agent()
                messages = {'start': '선택한 작업을 시작합니다.', 'stop': '선택한 작업의 중지를 요청했습니다.',
                            'cancel': '선택한 작업을 취소했습니다.', 'auto': '준비된 신규 작업을 대기열에 올리고 러너를 켰습니다.',
                            'on': '러너를 켰습니다.', 'keep': '끄기를 취소했습니다. 러너가 계속 일감을 받습니다.',
                            'off': '러너를 끕니다.', 'off-finish': '도는 작업이 끝나면 러너가 꺼집니다.',
                            'off-now': '도는 작업을 멈추고 러너를 끕니다 · 멈추는 것을 확인 중입니다.',
                            'move': '대기 순서를 바꿨습니다.'}
                self.actions.put((messages[action], action))
            except (ValueError, TimeoutError) as error:
                self.actions.put((str(error), ''))
            except Exception:
                self.actions.put(('요청 실패 · 연결 상태를 확인한 뒤 다시 시도해 주세요.', ''))
        threading.Thread(target=run, daemon=True, name='runner-desktop-action').start()

    def show_result_log(self, row, scroll=True):
        if not row:
            self.selection_label.configure(text='강의를 고르면 시도 기록과 마지막 로그가 보입니다.')
            return
        now = self.snapshot.checked_at if self.snapshot else None
        self.selection_label.configure(text=f"{row['title']}  ·  {row['label']}  ·  {state_label(row)}")
        tries = row.get('attempts') or []
        count = row.get('attemptCount', len(tries))
        lines = [row.get('message') or row.get('reason') or '', '']
        lines.append(f'시도 기록 {count}번' + (f' (최근 {len(tries)}번)' if count > len(tries) else '') if tries
                     else '아직 시도한 적이 없습니다.')
        lines += [f'  {number}. {attempt_line(item, now)}' for number, item in enumerate(tries, 1)]
        log = tail(self.runs / f"agent.{row['runId']}.log", LOG_LINES)
        lines += ['', '마지막 로그', *log] if log else ['', '이 강의의 로컬 로그가 없습니다.']
        ui.set_text(self.result_log, '\n'.join(lines).strip('\n'))
        if scroll:
            self.result_log.yview_moveto(0)

    # ── history ─────────────────────────────────────────────────────────
    def load_history(self):
        if self.history_state == 'loading':
            return
        self.auto.cancel()  # looking up old records is a choice: nothing starts behind it
        self.history_state = 'loading'
        self.history_note.configure(text='기록을 불러오는 중입니다…')
        self.history_button.able(False)
        snapshot = self.full_snapshot
        def read():
            try:
                server = self.client.call('history')
                data = history.document(snapshot or collect(self.runs), server, self.runs)
                self.history_results.put((data, history.save(self.runs, data), ''))
            except Exception:
                self.history_results.put(({}, None, '기록을 불러오지 못했습니다. 원본 기록은 그대로입니다.'))
        threading.Thread(target=read, daemon=True, name='runner-history-reader').start()

    def render_history(self, data, path, error):
        self.history_state = 'error' if error else 'loaded'
        self.history_button.configure(text='다시 불러오기')
        self.history_button.able(True)
        if error:
            self.history_note.configure(text=error)
            return
        table = self.history_table
        table.delete(*table.get_children())
        self.history_notes = {}
        groups, total = history.grouped(data), 0
        words = [('done', '완료'), ('failed', '실패'), ('held', '보류'), ('canceled', '취소'), ('queued', '대기'),
                 ('running', '실행 중'), ('active', '실행 중'), ('pending', '대기'), ('attention', '확인 필요'), ('other', '기타')]
        block_end = (data.get('scope') or {}).get('until', '')
        for number, group in enumerate(groups):
            span = f"{group['since'][5:]} ~ {group['until'][5:]}" if group['since'] else ''
            if block_end and group['since'] > block_end:
                span += ' · 다음 블럭'
            summary = ' · '.join(f"{word} {group['counts'][key]}" for key, word in words if group['counts'].get(key))
            parent = table.insert('', 'end', iid=f'g{number}', text=f"{group['subject'] or '과목 없음'}   {span}",
                                  values=('', '', '', '', f"{len(group['lectures'])}개 · {summary}"),
                                  tags=('group',), open=False)
            self.history_notes[parent] = f"{group['subject']} · 강의·작업 {len(group['lectures'])}개 · {summary}"
            for index, row in enumerate(group['lectures']):
                total += 1
                state = dict(words).get(row['state'], row['state'])
                tag = {'failed': 'red', 'attention': 'red', 'held': 'amber', 'canceled': 'muted'}.get(row['state'], '')
                child = table.insert(parent, 'end', iid=f'g{number}r{index}',
                                     text=f"{row['date'][5:]}  {row['title']}" if row['date'] else row['title'],
                                     values=(KINDS.get(row['kind'], row['kind']), state, when(row['lastAt']),
                                             f"{row['count']}번", plain(row['note'])), tags=(tag,) if tag else ())
                self.history_notes[child] = '\n'.join(x for x in (
                    f"{row['title']} · {KINDS.get(row['kind'], row['kind'])} · {state}",
                    f"처음 요청 {when(row['firstAt'])} · 마지막 {when(row['lastAt'])} · 시도 {row['count']}번"
                    if row['lastAt'] else '', row['note']) if x)
        self.history_note.configure(text=f'과목·묶음 {len(groups)}개 · 강의·작업 {total}개. 원본 기록은 그대로 두고 조회본만 이 PC에 저장했습니다.')
        ui.set_text(self.history_detail, f'조회본 위치: {path}')

    def show_history_row(self):
        chosen = self.history_table.selection()
        if chosen:
            ui.set_text(self.history_detail, self.history_notes.get(chosen[0], ''))

    # ── render ──────────────────────────────────────────────────────────
    def fill(self, name, table, rows):
        """rows = (iid, values, tags). Rebuild only when the set of rows changes: selection survives a refresh."""
        ids = tuple(row[0] for row in rows)
        if ids != self.keys.get(name):
            selected = table.selection()
            table.delete(*table.get_children())
            for iid, values, tags in rows:
                table.insert('', 'end', iid=iid, values=values, tags=tags)
            self.keys[name] = ids
            if selected and selected[0] in ids:
                table.selection_set(selected[0])
        else:
            for iid, values, tags in rows:
                table.item(iid, values=values, tags=tags)

    def render(self, snapshot: Snapshot, phase_info: dict | None = None):
        if phase_info is not None:
            self.phase_info = phase_info
        self.full_snapshot = self.snapshot = snapshot
        self.value = value = snapshot.queue or {}
        self.task_rows = value.get('tasks', [])
        self.section_rows = sections(self.task_rows, value.get('waiting', []))
        self.cards = running_cards(snapshot, value, self.phase_info, self.typical)
        self.render_power()
        self.render_now()
        self.render_lectures()
        self.render_requests()
        lines = [snapshot.error or ('러너 켜짐' if snapshot.agent_pid else '러너 꺼짐'), *snapshot.events]
        for card in self.cards:
            lines += [f"\n[{card['title']} · {card['runId']}]", *card['stages'], *card['lines']]
        ui.set_text(self.log, '\n'.join(lines))
        scope = value.get('scopeInfo') or {}
        self.scope_label.configure(text=(f"이번 블럭 {' · '.join(scope.get('subjects', []))}\n"
                                         f"{scope.get('since', '')[5:]} ~ {scope.get('until', '')[5:]}") if scope else '')
        self.lectures_note.configure(text=value.get('scope', ''))
        stamp = time.strftime('%H:%M:%S', time.localtime(snapshot.checked_at))
        self.clock.configure(text=f'업데이트 {stamp}' + (f'\n{snapshot.queue_error}' if snapshot.queue_error else ''),
                             fg=ui.AMBER if snapshot.queue_error else ui.MUTED)
        self.update_buttons()

    def power_state(self) -> str:
        if self.snapshot is None:
            return 'unknown'
        state = control.read(self.runs)
        agent = bool(self.snapshot.agent_pid)
        if self.power_wish and time.monotonic() < self.power_wish[1]:
            if self.power_wish[0] == 'on' and not agent:
                return 'starting'
        if not agent:
            return 'off'
        return 'stopping' if state.get('stopping') else 'held' if state.get('paused') else 'on'

    def render_power(self):
        self.power = state = self.power_state()
        count, waiting = self.working(), len(self.value.get('waiting', []))
        paused = bool(control.read(self.runs).get('paused'))
        title, color, note, caption, kind = {
            'unknown': ('확인 중…', ui.FAINT, '', '러너 켜기', None),
            'starting': ('켜는 중…', ui.AMBER, '러너가 붙는 것을 확인하고 있습니다.', '러너 끄기', None),
            'on': ('러너 켜짐', ui.GREEN, f'작업 {count}개 실행 중' if count else '일감을 기다리는 중', '러너 끄기', 'off'),
            'stopping': ('끄는 중', ui.AMBER, (f'도는 작업 {count}개가 끝나면 꺼집니다.' if count else '곧 꺼집니다.') +
                         ' 새 일감은 받지 않습니다.', '끄기 취소', 'keep'),
            'held': ('멈춤', ui.AMBER, '전체 일시정지 중입니다. 켜면 멈춘 단계부터 이어 갑니다.', '러너 켜기', 'on'),
            'off': ('러너 꺼짐', ui.FAINT, ('멈춘 작업은 켜면 이어 갑니다.' if paused else
                                          f'대기 {waiting}개가 기다립니다.' if waiting else '켜야 일감을 받습니다.'),
                    '러너 켜기', 'on'),
        }[state]
        self.power_title.configure(text=title)
        self.power_note.configure(text=note)
        self.power_dot.delete('all')
        size = ui.px(10)
        self.power_dot.create_oval(1, 1, size - 1, size - 1, fill=color, outline=color)
        self.power_button.configure(text=caption)
        role = 'primary' if kind == 'on' or state == 'unknown' else 'tonal'
        if self.power_button.kind != role:
            self.power_button.role(role)
        self.power_button.able(kind is not None and not self.busy)

    def clear(self, frame):
        for widget in frame.winfo_children():
            widget.destroy()

    def empty(self, frame, text):
        ui.label(frame, text, 10, ui.MUTED).pack(fill='x', pady=(ui.px(2), ui.px(6)))

    def line(self, parent, lead, title, tags, meta, buttons):
        """One list row: lead · title + pills / meta … buttons. A hairline closes it."""
        px = ui.px
        row = tk.Frame(parent, bg=ui.BG)
        row.pack(fill='x')
        inner = tk.Frame(row, bg=ui.BG)
        inner.pack(fill='x', pady=px(9))
        if lead:
            ui.label(inner, lead, 10, ui.MUTED, width=3).pack(side='left')
        side = tk.Frame(inner, bg=ui.BG)
        side.pack(side='right')
        for caption, command, kind, action, key in buttons:
            button = ui.Button(side, caption, command, kind, padx=px(10), pady=px(3))
            button.pack(side='right', padx=(px(4), 0))
            if action:
                self.row_buttons.append((button, action, key))
        text = tk.Frame(inner, bg=ui.BG)
        text.pack(side='left', fill='x', expand=True)
        top = tk.Frame(text, bg=ui.BG)
        top.pack(fill='x')
        ui.label(top, title, 10).pack(side='left')
        for word, tone in tags:
            ui.pill(top, word, tone).pack(side='left', padx=(px(8), 0))
        if meta:
            ui.label(text, meta, 9, ui.MUTED).pack(fill='x', pady=(px(2), 0))
        tk.Frame(row, bg=ui.LINE, height=1).pack(fill='x')

    def render_now(self):
        px = ui.px
        now = self.snapshot.checked_at
        value, cards = self.value, self.cards
        waiting = self.waiting_rows()
        failed = [row for row in self.section_rows['finished'] if row['state'] == 'failed']
        today = datetime.fromtimestamp(now).date()
        done_today = sum(1 for row in value.get('requests', []) if row['state'] == 'done'
                         and (local(row.get('finishedAt')) or local(row.get('updatedAt')) or datetime.min).date() == today)
        for key, number in (('running', len(cards)), ('queue', len(waiting)), ('today', done_today), ('attention', len(failed))):
            self.tiles[key].configure(text=str(number), fg=ui.RED if key == 'attention' and number else ui.TEXT)
        for name, number in (('now', len(cards) or ''), ('lectures', len(self.task_rows) or ''),
                             ('requests', sum(1 for r in value.get('requests', []) if r['state'] in ('running', 'queued')) or '')):
            self.nav[name][3].configure(text=str(number))
        finishes = [card['finish'] for card in cards]
        self.now_note.configure(text=f'모두 {clock(max(finishes), now)}쯤 끝남'
                                if len(finishes) > 1 and all(finishes) and not waiting else '')
        if self.power in ('off', 'held') and (waiting or cards):
            self.banner_text.configure(text=f'러너가 꺼져 있습니다 — 대기 {len(waiting)}개는 러너를 켜야 시작합니다.')
            if not self.banner.winfo_manager():
                self.banner.pack(fill='x', padx=px(32), pady=(px(14), 0), before=self.running_count.master)
        elif self.banner.winfo_manager():
            self.banner.pack_forget()

        self.running_count.configure(text=str(len(cards)) if cards else '')
        keys = tuple(card['key'] for card in cards)
        rebuilt = keys != self.keys.get('cards')
        if rebuilt:
            self.build_cards(cards)
            self.keys['cards'] = keys
        for card, widgets in zip(cards, self.card_widgets):
            widgets['title'].configure(text=card['title'])
            widgets['meta'].configure(text=card_meta(card, now))
            widgets['bar'].set(card['fraction'], ui.AMBER if card['late'] else ui.ACCENT)
            widgets['note'].configure(text=card['note'], fg=ui.AMBER if card['late'] else ui.TEXT)
            shown = widgets['stage'] if card['phase'] is None else widgets['strip']
            hidden = widgets['strip'] if card['phase'] is None else widgets['stage']
            if hidden.winfo_manager():
                hidden.pack_forget()
            if not shown.winfo_manager():
                shown.pack(fill='x', pady=(ui.px(6), 0))
            if card['phase'] is None:
                widgets['stage'].configure(text=card['stage'])
            else:
                for index, (chip, name) in enumerate(zip(widgets['chips'], card.get('names') or phases.PHASES)):
                    done, current = index < card['phase'], index == card['phase']
                    chip.configure(text=('✓ ' if done else '● ' if current else '') + name,
                                   fg=ui.ACCENT if current else ui.SUB if done else ui.FAINT,
                                   font=(ui.FONT, 9, 'bold') if current else (ui.FONT, 9))

        queue_sig = tuple((row['id'], row['title'], row['meta'], row['key']) for row in waiting)
        failed_sig = tuple((self.row_id(row), row.get('message', ''), last_try(row, now)) for row in failed)
        if rebuilt or (queue_sig, failed_sig) != self.keys.get('lines'):
            self.keys['lines'] = (queue_sig, failed_sig)
            # Card buttons outlive a rebuild of the lines below them; line buttons do not.
            self.row_buttons = [entry[:3] for entry in self.card_buttons]
            self.clear(self.queue_frame)
            self.clear(self.attention_frame)
            for place, row in enumerate(waiting, 1):
                key = row['key']
                buttons = [('취소', lambda k=key: self.row_action('cancel', k), 'danger', 'cancel', key),
                           ('중지', lambda k=key: self.row_action('stop', k), 'ghost', 'stop', key)] if key else []
                # Any waiting line can move, in the block or not: the same rule as the web board's buttons.
                if row['id'] is not None and len(waiting) > 1:
                    buttons += [('맨 뒤', lambda i=row['id']: self.move(i, 'back'), 'ghost', 'move', place < len(waiting)),
                                ('맨 앞', lambda i=row['id']: self.move(i, 'front'), 'ghost', 'move', place > 1)]
                self.line(self.queue_frame, str(place), row['title'], row['tags'], row['meta'], buttons)
            if not waiting:
                self.empty(self.queue_frame, '기다리는 작업이 없습니다.')
            for row in failed:
                key = self.row_id(row)
                self.line(self.attention_frame, '', row['title'], [(row['label'], 'neutral'), ('실패', 'red')],
                          ' · '.join(x for x in (last_try(row, now), plain(row.get('message'))[:90]) if x),
                          [('기록 보기', lambda k=key: self.open_lecture(k), 'ghost', '', key),
                           ('다시 시작', lambda k=key: self.row_action('start', k), 'tonal', 'start', key)])
            if not failed:
                self.empty(self.attention_frame, '확인할 것이 없습니다.')
        self.queue_count.configure(text=str(len(waiting)) if waiting else '')
        self.attention_count.configure(text=str(len(failed)) if failed else '')

    def waiting_rows(self):
        """The server's waiting line in claim order, block or not, with who asked and when."""
        now = self.snapshot.checked_at
        requests = {row['id']: row for row in self.value.get('requests', [])}
        keys = {self.row_id(row) for row in self.task_rows}
        found = []
        for row in self.value.get('waiting', []):
            full = requests.get(row.get('id'), row)
            key = control.job_key(row.get('subject', ''), row.get('runId', ''), row.get('kind', ''))
            task = self.task(key) if key in keys else None
            meta = [full.get('subject', '')] if not task else []
            meta.append(f"{who(full) or '요청자 기록 없음'} · {when(full.get('createdAt'), now)} 요청")
            if row.get('resumeAt'):
                meta.append(f"{when(row['resumeAt'], now)} 이후 시작")
            if row.get('priority'):
                meta.append(row['priority'])
            found.append(dict(id=row.get('id'), key=key if task else '',
                              title=(task or full).get('title') or row.get('runId', ''),
                              tags=[(kind_label(full), 'neutral')], meta='  ·  '.join(x for x in meta if x)))
        return found

    def build_cards(self, cards):
        px = ui.px
        self.clear(self.cards_frame)
        self.card_widgets, self.card_buttons = [], []
        if not cards:
            self.empty(self.cards_frame, '지금 실행 중인 작업이 없습니다.')
        for card in cards:
            frame = ui.card(self.cards_frame)
            frame.pack(fill='x', pady=(0, px(10)))
            inside = tk.Frame(frame, bg=ui.BG)
            inside.pack(fill='x', padx=px(18), pady=px(14))
            top = tk.Frame(inside, bg=ui.BG)
            top.pack(fill='x')
            key = control.job_key(card['subject'], card['runId'], card['serverKind'])
            if card['owner'] in OWN and self.task(key):
                for action, caption, kind in [('cancel', '취소', 'danger'), ('stop', '중지', 'ghost')]:
                    button = ui.Button(top, caption, lambda a=action, k=key: self.row_action(a, k), kind,
                                       padx=px(10), pady=px(3))
                    button.pack(side='right', padx=(px(4), 0))
                    self.card_buttons.append((button, action, key, card['runId']))
            title = ui.label(top, card['title'], 13, bold=True)
            title.pack(side='left', fill='x', expand=True)
            meta = ui.label(inside, '', 9, ui.MUTED)
            meta.pack(fill='x', pady=(px(3), px(10)))
            bar = ui.Bar(inside)
            bar.pack(fill='x')
            note = ui.label(inside, '', 10)
            note.pack(fill='x', pady=(px(8), 0))  # an empty note still holds its line: the card does not jump
            stage = ui.label(inside, '', 9, ui.MUTED)
            strip = tk.Frame(inside, bg=ui.BG)
            chips = []
            for _ in phases.PHASES:
                chip = ui.label(strip, '', 9, ui.FAINT)
                chip.pack(side='left', padx=(0, px(14)))
                chips.append(chip)
            self.card_widgets.append(dict(title=title, meta=meta, bar=bar, note=note, stage=stage, strip=strip,
                                          chips=chips))
        self.row_buttons = [entry[:3] for entry in self.card_buttons]

    def render_lectures(self):
        now = self.snapshot.checked_at
        counts = {'all': len(self.task_rows)}
        for row in self.task_rows:
            counts[lecture_filter(row)] = counts.get(lecture_filter(row), 0) + 1
        self.paint_chips('lectures', self.lecture_chips, counts)
        chosen = self.filters['lectures']
        rows = []
        for row in self.task_rows:
            if chosen != 'all' and lecture_filter(row) != chosen:
                continue
            tag = STATE_TAGS.get(row['state'], '')
            note = plain((row.get('message') or detail_text(row)) if section_of(row) == 'finished' else detail_text(row))
            rows.append((self.row_id(row), (row['date'][5:], row['title'], row['label'], state_label(row),
                                            last_try(row, now), note), (tag,) if tag else ()))
        self.fill('lectures', self.lecture_table, rows)
        selected = self.selected()
        if selected:
            self.show_result_log(selected, scroll=False)

    def render_requests(self):
        self.requests = request_rows(self.value, self.cards, self.snapshot.checked_at)
        counts = {'all': len(self.requests), 'open': sum(1 for r in self.requests if r['state'] in ('running', 'queued')),
                  'people': sum(1 for r in self.requests if r['person']), 'auto': sum(1 for r in self.requests if r['auto'])}
        self.paint_chips('requests', self.request_chips, counts)
        chosen = self.filters['requests']
        keep = {'all': lambda r: True, 'open': lambda r: r['state'] in ('running', 'queued'),
                'people': lambda r: r['person'], 'auto': lambda r: r['auto']}[chosen]
        self.fill('requests', self.request_table,
                  [(str(row['id']), row['values'], (STATE_TAGS.get(row['state'], ''),) if STATE_TAGS.get(row['state']) else ())
                   for row in self.requests if keep(row)])
        self.show_request()

    def show_request(self):
        chosen = self.request_table.selection()
        row = next((r for r in self.requests if chosen and str(r['id']) == chosen[0]), None)
        ui.set_text(self.request_detail, row['detail'] if row else '요청을 고르면 단계와 메시지가 보입니다.')

    # ── clock ───────────────────────────────────────────────────────────
    def desktop_tick(self):
        if self.closed:
            return
        try:
            result, phase_info = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.fetching = False
            self.next_check = time.monotonic() + self.interval
            self.render(result, phase_info)
        try:
            data, path, error = self.history_results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.render_history(data, path, error)
        try:
            self.status_message, action = self.actions.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if action in ('on', 'auto', 'start'):
                self.power_wish = ('on', time.monotonic() + 20)
            self.refresh_now()
        if not self.fetching and time.monotonic() >= self.next_check:
            self.request()
        state = control.read(self.runs)
        off = bool(state.get('paused') or state.get('stopping'))
        if off:
            # The user left the runner off; opening the window must not turn it back on.
            self.auto.cancel()
        if self.snapshot is not None:
            self.render_power()
        self.cancel_auto.able(self.auto.pending)
        if self.auto.pending:
            if not self.cancel_auto.winfo_manager():
                self.cancel_auto.pack(side='right')
            remaining = max(0, math.ceil(self.auto.deadline - time.monotonic()))
            self.notice_label.configure(text=f'선택이 없으면 {remaining}초 뒤 준비된 신규 작업을 올리고 러너를 켭니다.')
            if self.auto.due(time.monotonic()):
                if self.fresh():
                    self.perform('auto')
                else:
                    self.status_message = '강의 상태를 확인하지 못해 자동 시작을 보류했습니다. 새로고침 후 「러너 켜기」를 눌러 주세요.'
        else:
            if self.cancel_auto.winfo_manager():
                self.cancel_auto.pack_forget()
            self.notice_label.configure(text=self.status_message)
        self.update_buttons()
        self.now_scroll.fit()
        self.root.after(250, self.desktop_tick)


def single_window(runs: Path):
    """One window per runs folder. Returns the held lock, or None when another window already has it."""
    runs.mkdir(parents=True, exist_ok=True)
    stream = (runs / 'desktop-window.lock').open('a+b')
    try:
        if stream.seek(0, 2) == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return stream
    except OSError:
        stream.close()
        return None


def raise_existing(title: str = TITLE):
    if os.name != 'nt':
        return
    import ctypes
    handle = ctypes.windll.user32.FindWindowW(None, title)
    if handle:
        ctypes.windll.user32.ShowWindow(handle, 9)  # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=Path, default=ROOT / 'runs')
    parser.add_argument('--no-auto-start', action='store_true', help='화면만 갱신하며 자동 시작 대기를 다시 켜지 않는다')
    args = parser.parse_args()
    lock = single_window(args.runs)
    if lock is None:
        raise_existing(window_title(args.runs))
        return
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp text on a scaled display
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    DesktopWindow(root, args.runs, auto_start=not args.no_auto_start)
    root.mainloop()
    lock.close()


if __name__ == '__main__':
    main()
