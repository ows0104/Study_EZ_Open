"""끝난 작업의 worktree·브랜치를 치운다. 기본은 보고만 하고 `--apply`일 때만 지운다.

지우는 조건은 하나다(docs/development/collaboration.md 「정리」).

- 브랜치가 `origin/master`에 다 들어가 있고(병합 커밋으로 들어간 것),
- 그 worktree에 미커밋 변경도, 다시 못 만드는 무시 파일도 없고,
- 대시보드의 진행·예정·제안 칸에 그 브랜치가 없고,
- worktree가 있으면 마지막으로 움직인 지 하루가 지났다(그 안에 세션이 살아 있을 수 있다).
  `--mine <브랜치>`로 자기 것을 지정하면 이 조건만 뺀다.

하나라도 어긋나면 지우지 않고 이유를 적는다. 대시보드를 못 읽으면 아무것도 지우지 않는다.
master·dashboard, 브랜치 없는(detached) worktree, 메인 폴더는 대상이 아니다.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

BASE = 'origin/master'
DASHBOARD = 'origin/dashboard'
KEEP_BRANCHES = {'master', 'dashboard'}
# 대시보드에서 이 제목부터는 끝난 일이다. 그 앞(진행·예정·제안)에 이름이 있으면 쓰는 중으로 본다.
DONE_HEADING = '## 완료 기록'
MIN_AGE_HOURS = 24
# 자기 커밋이 없는 브랜치는 방금 만든 것일 수 있다. 이만큼 조용해야 버려진 것으로 본다.
EMPTY_AGE_DAYS = 7
# worktree와 함께 사라져도 되는 무시 파일. 캐시·빌드·환경 사본뿐이다.
# 여기 없는 무시 파일(runs/ 산출물, out/, PDF 등)이 있으면 그 worktree는 남긴다.
DISPOSABLE = (
    '__pycache__/', '*.py[cod]', '.venv/', 'venv/', 'node_modules/',
    '.pytest_cache/', '.ruff_cache/', '.tmp_uv_cache/', '.tmp_card_review/',
    'web/dist/', 'web/pilot-dist/', 'web/prototype-dist/', 'web/public/pdfjs/',
    'web/public/studyez-extension.zip', '*.tsbuildinfo', 'bridge/release/',
    'server/local_test_data/', 'runs/_llm/', '.env', '.env.*',
)


def git(*args: str, cwd: Path | str | None = None, check: bool = True) -> str:
    done = subprocess.run(['git', '-c', 'core.quotepath=false', *args], cwd=cwd,
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout if done.returncode == 0 else ''


def ok(*args: str, cwd: Path | str | None = None) -> bool:
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True).returncode == 0


@dataclass
class Worktree:
    path: Path
    branch: str | None = None
    locked: bool = False


@dataclass
class Report:
    removed: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)

    def lines(self, apply: bool) -> list[str]:
        out = [('지움' if apply else '지울 것') + f' {len(self.removed)}']
        out += [f'  - {line}' for line in self.removed]
        out.append(f'남김 {len(self.kept)}')
        out += [f'  - {line}' for line in self.kept]
        if self.failed:
            out.append(f'실패 {len(self.failed)} (다음 쓸기에서 다시 시도)')
            out += [f'  - {line}' for line in self.failed]
        return out


def worktrees(repo: Path) -> list[Worktree]:
    found: list[Worktree] = []
    for line in git('worktree', 'list', '--porcelain', cwd=repo).splitlines():
        if line.startswith('worktree '):
            found.append(Worktree(Path(line[9:])))
        elif line.startswith('branch refs/heads/'):
            found[-1].branch = line[18:]
        elif line.startswith('locked'):
            found[-1].locked = True
    return found


def active_text(repo: Path) -> str | None:
    """대시보드에서 끝나지 않은 일이 적힌 부분. 못 읽으면 None."""
    text = git('show', f'{DASHBOARD}:DASHBOARD.md', cwd=repo, check=False)
    return text.split(DONE_HEADING)[0] if text.strip() else None


def disposable(path: str) -> bool:
    is_dir = path.endswith('/')
    parts = path.rstrip('/').split('/')
    for pat in DISPOSABLE:
        if not pat.endswith('/'):
            if not is_dir and (fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(parts[-1], pat)):
                return True
        elif '/' in pat[:-1]:
            if path.startswith(pat):
                return True
        elif pat[:-1] in (parts if is_dir else parts[:-1]):
            return True
    return False


def blockers(worktree: Path) -> list[str]:
    """이 worktree를 지우면 잃는 것. 비어 있어야 지운다."""
    found = []
    for line in git('status', '--porcelain', '--ignored=matching', cwd=worktree).splitlines():
        mark, path = line[:2], line[3:].strip('"')
        if mark != '!!':
            found.append(path)
        elif not disposable(path):
            found.append(f'{path} (무시 파일)')
    return found


def is_link(path: Path) -> bool:
    """심볼릭 링크나 Windows 정션. 따라 들어가면 다른 폴더의 파일을 지우게 된다."""
    attrs = getattr(os.lstat(path), 'st_file_attributes', 0)
    return path.is_symlink() or bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def husk(folder: Path) -> list[Path] | None:
    """빈 폴더와 링크만 남은 껍데기면 지울 차례(안쪽부터)를, 파일이 하나라도 있으면 None을 준다.

    worktree에 메인 폴더의 node_modules·.venv를 정션으로 걸어 두면 worktree를 지운 뒤 이 모양이 남는다.
    링크는 따라 들어가지 않고 링크만 뗀다.
    """
    order: list[Path] = []
    for child in folder.iterdir():
        if is_link(child):
            order.append(child)
        elif child.is_dir():
            inner = husk(child)
            if inner is None:
                return None
            order += inner
        else:
            return None
    return [*order, folder]


def unlink_or_rmdir(path: Path) -> None:
    if not is_link(path):
        path.rmdir()
        return
    try:
        path.unlink()
    except OSError:
        os.rmdir(path)


def last_moved(repo: Path, ref: str) -> int:
    stamp = git('reflog', 'show', '-1', '--format=%ct', ref, cwd=repo, check=False).strip()
    return int(stamp or git('log', '-1', '--format=%ct', ref, cwd=repo).strip())


def verdict(repo: Path, ref: str, name: str, active: str, mainline: set[str],
            now: float, wait_hours: float) -> str | None:
    """남기는 이유. 지워도 되면 None."""
    if not ok('merge-base', '--is-ancestor', ref, BASE, cwd=repo):
        ahead = git('rev-list', '--count', f'{BASE}..{ref}', cwd=repo).strip()
        return f'병합 안 됨({ahead}커밋 앞)'
    if name in active:
        return '대시보드에 있음'
    age_hours = (now - last_moved(repo, ref)) / 3600
    if git('rev-parse', ref, cwd=repo).strip() in mainline:
        if age_hours < EMPTY_AGE_DAYS * 24:
            return f'자기 커밋 없음(새 브랜치일 수 있음, {EMPTY_AGE_DAYS}일 뒤 정리)'
    elif age_hours < wait_hours:
        return f'움직인 지 {age_hours:.0f}시간(쓰는 세션이 있을 수 있음)'
    return None


def sweep(repo: Path, apply: bool = False, mine: str | None = None, remote: bool = False,
          min_age_hours: float = MIN_AGE_HOURS, now: float | None = None) -> Report:
    report = Report()
    now = now or time.time()
    trees = worktrees(repo)
    main = trees[0].path
    active = active_text(main)
    if active is None:
        report.kept.append(f'전부 — {DASHBOARD}의 DASHBOARD.md를 못 읽어 쓰는 중인지 알 수 없다')
        return report
    mainline = set(git('rev-list', '--first-parent', BASE, cwd=main).split())
    by_branch = {tree.branch: tree for tree in trees[1:] if tree.branch}
    if apply:
        git('worktree', 'prune', cwd=main)

    kept_names = set(KEEP_BRANCHES)
    for name in git('for-each-ref', '--format=%(refname:short)', 'refs/heads', cwd=main).split():
        if name in KEEP_BRANCHES:
            continue
        tree = by_branch.get(name)
        where = f' [{tree.path}]' if tree else ''
        # 기다림은 worktree 안에 살아 있을 세션을 위한 것이다. 폴더가 없으면 기다릴 것이 없다.
        wait = min_age_hours if tree and mine != name else 0
        why = verdict(main, f'refs/heads/{name}', name, active, mainline, now, wait)
        if not why and trees[0].branch == name:
            why = '메인 폴더가 쓰는 브랜치'
        if not why and tree:
            lost = blockers(tree.path)
            if tree.locked:
                why = '잠긴 worktree'
            elif lost:
                why = f'미커밋·무시 파일 {len(lost)}개: {", ".join(lost[:3])}'
        if why:
            kept_names.add(name)
            report.kept.append(f'{name}{where}: {why}')
            continue
        if apply:
            # --force는 쓰지 않는다. 위 확인 뒤에 생긴 변경이 있으면 git이 한 번 더 막는다.
            if tree and not ok('worktree', 'remove', str(tree.path), cwd=main):
                kept_names.add(name)
                report.failed.append(f'{name}{where}: 폴더를 못 지움(쓰는 프로세스가 있음)')
                continue
            git('branch', '-D', name, cwd=main)
        report.removed.append(f'{name}{where}')

    folder = main / '.worktrees'
    registered = {tree.path.resolve() for tree in trees}
    for child in sorted(folder.iterdir()) if folder.is_dir() else []:
        if not child.is_dir() or child.resolve() in registered:
            continue
        order = husk(child)
        if order is None:
            report.kept.append(f'{child}: 등록 안 된 폴더에 파일이 있음(직접 확인)')
            continue
        if apply:
            for item in order:
                unlink_or_rmdir(item)
        report.removed.append(f'{child} (빈 폴더)')

    if remote:
        refs = git('for-each-ref', '--format=%(refname:short)', 'refs/remotes/origin', cwd=main)
        for ref in refs.split():
            name = ref.removeprefix('origin/')
            if ref == 'origin' or name in ('HEAD', *KEEP_BRANCHES):
                continue
            why = '로컬 브랜치를 남김' if name in kept_names else verdict(
                main, f'refs/remotes/{ref}', name, active, mainline, now, 0)
            if why:
                report.kept.append(f'{ref}: {why}')
            elif apply and not ok('push', 'origin', '--delete', name, cwd=main):
                report.failed.append(f'{ref}: 원격에서 못 지움')
            else:
                report.removed.append(ref)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--apply', action='store_true', help='실제로 지운다(없으면 보고만)')
    parser.add_argument('--mine', metavar='BRANCH', help='방금 끝낸 자기 브랜치. 하루 기다림을 뺀다')
    parser.add_argument('--remote', action='store_true', help='병합이 끝난 원격 브랜치도 지운다')
    parser.add_argument('--no-fetch', action='store_true', help='git fetch를 건너뛴다')
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    repo = Path.cwd()
    if not args.no_fetch:
        git('fetch', '--prune', 'origin', cwd=repo)
    report = sweep(repo, apply=args.apply, mine=args.mine, remote=args.remote)
    print('\n'.join(report.lines(args.apply)))
    if not args.apply and report.removed:
        print('지우려면 --apply를 붙인다.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
