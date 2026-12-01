"""v6 로컬 실행의 진행 표. 러너와 무관하다 — run_all.sh가 쓰는 <이름>.log 와 결과 폴더만 읽는다.

    python progress.py [결과 폴더=C:/sez/v6] [이름 ...]

이름을 주지 않으면 lectures.txt · marked-lectures.txt 에 적힌 순서다.
"""
import json, sys, time
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else 'C:/sez/v6')
names = sys.argv[2:] or [line.split()[0] for f in ('lectures.txt', 'marked-lectures.txt') if (ROOT / f).exists() for line in (ROOT / f).read_text(encoding='utf-8').splitlines() if line.strip()]
STAGES = ['author', 'fill', 'check', 'choices', 'review', 'grade']
LABEL = {'author': '최초 출제', 'fill': '채우기', 'check': '형식 검사', 'choices': '선지', 'review': '의학 검토', 'grade': '등급'}
read = lambda p: json.loads(Path(p).read_bytes().decode('utf-8-sig'))   # noqa: E731


def count(path, key='questions'):
    try: return len(read(path)[key])
    except Exception: return None


def row(name):
    log = ROOT / f'{name}.log'
    out, filled = ROOT / name, ROOT / f'{name}F'
    title = read(out / 'input.json')['title'] if (out / 'input.json').exists() else ''
    marked = '★' if (out / 'task.md').exists() and '짚은 쪽에서만' in (out / 'task.md').read_text(encoding='utf-8') else ''
    if not log.exists(): return [name, title, '대기', '', '', '', '', '']
    text = log.read_text(encoding='utf-8', errors='replace')
    seen = [s for s in STAGES if f'== {s}' in text]
    done = 'ALL-DONE' in text
    failed = 'exit=' in text and not done
    started = log.stat().st_ctime
    last = log.stat().st_mtime
    elapsed = (last if done or failed else time.time()) - started
    stage = '끝' if done else ('실패: ' + LABEL[seen[-1]] if failed else LABEL[seen[-1]] + ' 중') if seen else '시작'
    bar = ''.join('■' if done or s in seen[:-1] else '▶' if seen and s == seen[-1] and not failed else '✗' if failed and seen and s == seen[-1] else '·' for s in STAGES)
    base = count(out / 'questions.json')
    total = count(filled / 'questions.json') if (filled / 'cover.json').exists() else None
    chosen = count(filled / 'choices.json', 'choices') if (filled / 'choices.json').exists() else None
    notes = count(filled / 'review' / 'reviews.json', 'reviews')
    return [name + marked, title[:26], stage, bar, f'{elapsed / 60:.0f}분', '' if base is None else str(base), '' if total is None else f'+{total - base}' if base is not None else str(total),
            ' '.join(x for x in ('' if chosen is None else f'선지 {chosen}', '' if notes is None else f'의견 {notes}') if x)]


rows = [row(n) for n in names]
width = lambda s: sum(2 if ord(c) > 0x2E7F else 1 for c in s)   # noqa: E731
head = ['이름', '강의', '단계', '출·채·형·선·검·등', '경과', '출제', '채우기', '뒤 단계']
cols = [max(width(r[i]) for r in [head] + rows) for i in range(len(head))]
print(time.strftime('%H:%M:%S'), '· v6 로컬 실행(러너 아님) ·', ROOT, '· ★ 족집게 문단')
for r in [head] + rows: print('  '.join(c + ' ' * (cols[i] - width(c)) for i, c in enumerate(r)))
finished = sum(r[2] == '끝' for r in rows)
print(f'끝 {finished}/{len(rows)} · 실패 {sum(r[2].startswith("실패") for r in rows)} · 대기 {sum(r[2] == "대기" for r in rows)}')
