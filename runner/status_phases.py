"""Main-Quiz phases and time-based remaining estimates for the status window.

Read-only: looks at file names and modification times under runs/_root-generation.
A phase only moves forward. Durations come from earlier local runs; with no sample
for a phase we return no number rather than invent one.
"""
from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

PHASES = ('지도·포인트', '커버 확인', '추가 출제', '검토·수정', '의학 검토', '게시')
SAMPLE_RUNS = 12
# Main-Quiz v6 (map-tree/6, docs/changes/2026-12-01-main-quiz-v6-runner): 단계가 다르다. 실행 폴더에 `v6/`가 있으면 이 이름으로 보인다.
# 각 단계는 시작할 때 `v6/<단계>/task.md`를 쓴다. 형식 검사는 걸린 문항이 있을 때만 흔적(repair-1)이 남는다.
V6_PHASES = ('최초 출제', '채우기', '형식 검사', '선지', '의학 검토', '조립·게시')
V6_MARKS = ('author', 'fill', 'repair-1', 'choices', 'review')


def phase_of(relative: str) -> int | None:
    """Phase index for one file path relative to a generation folder."""
    path = relative.replace('\\', '/')
    name = path.rsplit('/', 1)[-1]
    if path.startswith('front/'):
        return 0
    if path == 'published.json' or path == 'generation/result.json':
        return 5
    if not path.startswith('generation/') or path.count('/') != 1:
        return None
    stem = name.removesuffix('.json')
    if stem == 'normalize':
        return 1
    if re.match(r'medical-\d', stem) or re.match(r'v\d-context-\d', stem):
        return 4
    if re.match(r'v\d-(review|fix|coverage-fix)-', stem):
        return 3
    if re.match(r'v\d-add-\d', stem):
        return 2
    if re.match(r'v\d-(brief-fix|coverage|map-check|supplement)', stem):
        return 1
    return None


def starts(folder: Path, since: float = 0.0) -> dict[int, float]:
    """First time each phase began in one run. Files older than `since` are a resumed run's past."""
    first: dict[int, float] = {}
    try:
        files = [p for p in folder.rglob('*.json') if p.is_file()]
    except OSError:
        return {}
    for path in files:
        relative = path.relative_to(folder).as_posix()
        if relative.endswith('.input.json'):
            # A stage's input is written when it starts; use it as that stage's start.
            relative = relative.removesuffix('.input.json') + '.json'
        elif relative.endswith(('.raw.json', '.usage.json')):
            continue
        index = phase_of(relative)
        if index is None:
            continue
        try:
            stamp = path.stat().st_mtime
        except OSError:
            continue
        if stamp < since:
            continue
        first[index] = min(first.get(index, stamp), stamp)
    # Phases only move forward: a later phase cannot start before an earlier one.
    ordered: dict[int, float] = {}
    floor = 0.0
    for index in sorted(first):
        floor = max(floor, first[index])
        ordered[index] = floor
    return ordered


LATE = 'generation/v4-supplement-late.input.json'  # the closing supplement after every review batch
LEDGER = 'generation/ledger.json'                   # `batchPhases`: how many review batches, side by side or not
OUTLIER = 3 * 3600  # a step this long was a stop, a sleeping laptop or a usage-limit wait, not a run


def review_plan(folder: Path) -> tuple[str, int] | None:
    """(`parallel`|`sequential`|`single`, batch count) once the review phase has started, else None.

    The generator writes it when review starts (`quizbank/connection_batches.review_phase`)."""
    try:
        ledger = json.loads((folder / LEDGER).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    for row in ledger.get('batchPhases') or []:
        if row.get('phase') == 'item-review' and int(row.get('batches') or 0) > 0:
            return str(row.get('mode') or 'sequential'), int(row['batches'])
    return None


def _mtime(path: Path, since: float = 0.0) -> float | None:
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return None
    return stamp if stamp >= since else None


def _batch_starts(folder: Path, count: int, since: float = 0.0) -> list[float]:
    """When each review batch began (its first review input), for the batches that have begun so far."""
    found = []
    for b in range(count):
        stamp = _mtime(folder / f'generation/v4-review-{b}-0.input.json', since)
        if stamp is None:
            break
        found.append(stamp)
    return found


def _full_run(folder: Path) -> dict | None:
    """Step lengths of one run that went from the map to publishing with nothing skipped or resumed.

    Backfills skip the front phases and resumed runs keep older files. Both made the old sample say a phase
    takes 0 minutes, so estimates ran early (2026-11-29: review measured ~58 min, estimated ~20)."""
    if any(folder.glob('**/.resume-*')):
        return None
    begun = starts(folder)
    published = _mtime(folder / 'published.json')
    if set(begun) != set(range(len(PHASES))) or published is None or begun[1] - begun[0] < 180:
        return None
    late = _mtime(folder / LATE)
    review_end = late if late is not None and begun[3] <= late <= begun[4] else begun[4]
    row = {0: begun[1] - begun[0], 1: begun[2] - begun[1], 2: begun[3] - begun[2],
           'review': review_end - begun[3], 'late': begun[4] - review_end,
           4: begun[5] - begun[4], 5: published - begun[5]}
    if any(value < 0 or value > OUTLIER for value in row.values()):
        return None
    plan = review_plan(folder)
    if plan:
        mode, count = plan
        row['batches'] = count
        if mode == 'parallel':
            row['parallel'] = row['review']
        else:
            row['batch'] = row['review'] / count
    return row


def durations(root: Path, exclude: set[str] = frozenset()) -> dict:
    """Typical seconds per step, from the last `SAMPLE_RUNS` complete runs.

    Keys: 0·1·2 (map/points, coverage check, added questions); `batch` (one review batch when batches run one
    after another); `parallel` (the whole review when they run side by side); `review` (the review phase before
    its shape is known); `batches` (usual batch count); `late` (closing supplement); 4 (medical); 5 (publish)."""
    try:
        folders = sorted((p for p in root.iterdir() if p.is_dir() and p.name not in exclude),
                         key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return {}
    rows, v6_rows = [], []
    for folder in folders:
        if is_v6(folder):
            # v6는 v6끼리만 견준다(단계가 달라 /4·/5 표본과 섞지 않는다).
            row = _v6_run(folder) if len(v6_rows) < SAMPLE_RUNS else None
            if row:
                v6_rows.append(row)
            continue
        if len(rows) >= SAMPLE_RUNS:
            continue
        row = _full_run(folder)
        if row:
            rows.append(row)
    typical = {}
    if v6_rows:
        typical['v6'] = {i: statistics.median(row[i] for row in v6_rows) for i in range(len(V6_PHASES))}
    for key in (0, 1, 2, 'review', 'batch', 'parallel', 'batches', 'late', 4, 5):
        values = [row[key] for row in rows if key in row]
        if values:
            typical[key] = statistics.median(values)
    return typical


def is_v6(folder: Path) -> bool:
    return (folder / 'v6').is_dir()


def v6_starts(folder: Path, since: float = 0.0) -> dict[int, float]:
    """v6 실행에서 단계마다 처음 시작한 시각. 다시 해 본 시도(`<단계>.failed-N`)가 있으면 그 처음 것이다."""
    first: dict[int, float] = {}
    for index, name in enumerate(V6_MARKS):
        stamps = [s for s in (_mtime(p, since) for p in (folder / 'v6').glob(name + '*/task.md')) if s is not None]
        if stamps:
            first[index] = min(stamps)
    done = _mtime(folder / 'v6/result.json', since)
    if done is not None:
        first[5] = done
    ordered, floor = {}, 0.0
    for index in sorted(first):
        floor = max(floor, first[index])
        ordered[index] = floor
    return ordered


def _v6_run(folder: Path) -> dict | None:
    """끝까지 간 v6 실행 한 편의 단계별 길이(초). 형식 검사처럼 흔적이 없는 단계는 0이다."""
    begun, published = v6_starts(folder), _mtime(folder / 'published.json')
    if published is None or 0 not in begun or 5 not in begun:
        return None
    edges = [begun.get(i) for i in range(6)] + [published]
    for i in range(5, -1, -1):          # 흔적이 없는 단계는 다음 단계의 시작과 같다
        if edges[i] is None:
            edges[i] = edges[i + 1]
    row = {i: edges[i + 1] - edges[i] for i in range(6)}
    return None if any(v < 0 or v > OUTLIER for v in row.values()) else row


def _v6_progress(folder: Path, started_at: float, now: float, typical: dict) -> 'Progress':
    begun = v6_starts(folder, started_at - 60) or {0: started_at}
    phase = max(begun)
    usual_all = typical.get('v6') or {}
    usual = usual_all.get(phase)
    later = [usual_all.get(i) for i in range(phase + 1, len(V6_PHASES))]
    in_step = max(0.0, now - max(begun[phase], started_at))
    if usual is None or any(value is None for value in later):
        return Progress(phase, in_step, None, False, V6_PHASES[phase], phase + 1, len(V6_PHASES), usual or 0.0, V6_PHASES)
    return Progress(phase, in_step, max(0.0, usual - in_step) + sum(later), in_step > usual, V6_PHASES[phase], phase + 1,
                    len(V6_PHASES), usual, V6_PHASES)


@dataclass(frozen=True)
class Progress:
    phase: int                 # coarse phase index: the six chips
    in_phase: float            # seconds spent in the current step
    remaining: float | None    # seconds left, None when a step lacks a sample
    overrun: bool              # the current step is past its usual length
    label: str = ''            # the current step in plain words: 「검토·수정 묶음 2/5」
    index: int = 0             # 1-based step number …
    total: int = 0             # … out of this many steps
    usual: float = 0.0         # usual length of the current step
    names: tuple = ()          # chip names when they are not PHASES (v6)


def progress(folder: Path, started_at: float, now: float, typical: dict) -> Progress | None:
    """Where one running Main-Quiz is, in steps of roughly even length, and how long it should still take.

    Steps (2026-11-29 사용자 「검토, 수정 단계를 좀 더 쪼개자. 그래서 단계가 시간과 어느정도는 비례하게」):
    map/points · coverage check · added questions · review — one step per batch when batches run one after
    another (~13 min each), one step when they run side by side — · closing supplement · medical · publish.
    Before review starts the batch count is unknown; the usual count stands in for the step total."""
    if is_v6(folder):
        return _v6_progress(folder, started_at, now, typical)
    since = started_at - 60
    begun = starts(folder, since=since)
    if not begun:
        begun = {0: started_at}  # nothing written yet: at the start of the first phase
    phase = max(begun)
    plan = review_plan(folder) if phase >= 3 else None
    count = plan[1] if plan else max(1, round(typical.get('batches', 1)))
    serial = plan is None or plan[0] != 'parallel'
    review_steps = count if serial else 1
    total = 3 + review_steps + 3
    tail = [typical.get('late'), typical.get(4), typical.get(5)]
    if phase < 3:
        label, index, step_start, usual = PHASES[phase], phase + 1, begun[phase], typical.get(phase)
        later = [typical.get(i) for i in range(phase + 1, 3)] + [typical.get('review')] + tail
    elif phase == 3 and _mtime(folder / LATE, since) is not None:
        label, index, step_start, usual = '마무리 보충', 3 + review_steps + 1, _mtime(folder / LATE), typical.get('late')
        later = tail[1:]
    elif phase == 3 and serial:
        batch_starts = _batch_starts(folder, count, since) or [begun[3]]
        current = len(batch_starts) - 1
        label = f'검토·수정 묶음 {current + 1}/{count}' if count > 1 else PHASES[3]
        index, step_start = 3 + current + 1, max(batch_starts[-1], begun[3])
        per = typical.get('batch') if plan else typical.get('review')
        usual = per
        later = ([per] * (count - current - 1) if plan else []) + tail
    elif phase == 3:
        label, index, step_start, usual = f'검토·수정 (묶음 {count}개 동시)', 4, begun[3], typical.get('parallel')
        later = tail
    else:
        label, index, step_start, usual = PHASES[phase], 3 + review_steps + 1 + (phase - 3), begun[phase], typical.get(phase)
        later = [typical.get(i) for i in range(phase + 1, len(PHASES))]
    in_step = max(0.0, now - max(step_start, started_at))
    if usual is None or any(value is None for value in later):
        return Progress(phase, in_step, None, False, label, index, total, usual or 0.0)
    remaining = max(0.0, usual - in_step) + sum(later)
    return Progress(phase, in_step, remaining, in_step > usual, label, index, total, usual)


def fraction(elapsed: float, remaining: float | None, overrun: bool) -> float | None:
    """Share of time used. Never full while still running."""
    if remaining is None:
        return None
    total = elapsed + remaining
    value = elapsed / total if total > 0 else 0.0
    return min(value, 0.97 if overrun or remaining < 60 else 0.99)


def phase_line(phase: int) -> str:
    marks = ('✓' if index < phase else '●' if index == phase else '○' for index in range(len(PHASES)))
    return '   '.join(f'{mark} {name}' for mark, name in zip(marks, PHASES))
