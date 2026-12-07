"""scripts/sweep_worktrees.py: 병합이 끝나고 깨끗하고 대시보드에 없는 것만 지운다."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import sweep_worktrees  # noqa: E402

DASHBOARD = '## 1. 지금 하고 있는 작업\n\n| P2 | 일 | feat/active |\n\n## 완료 기록\n\n- feat/done\n'


def git(cwd, *args):
    done = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8')
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    origin = tmp_path / 'origin.git'
    git(tmp_path, 'init', '-q', '--bare', '-b', 'master', str(origin))
    work = tmp_path / 'work'
    git(tmp_path, 'clone', '-q', str(origin), str(work))
    for key, value in (('user.name', 't'), ('user.email', 't@example.com'), ('commit.gpgsign', 'false')):
        git(work, 'config', key, value)
    (work / '.gitignore').write_text('runs/**\n!runs/**/\n__pycache__/\n', encoding='utf-8')
    git(work, 'add', '.')
    git(work, 'commit', '-q', '-m', 'init')
    git(work, 'push', '-q', '-u', 'origin', 'master')
    git(work, 'switch', '-q', '--orphan', 'dashboard')
    git(work, 'rm', '-rqf', '--ignore-unmatch', '.')
    (work / 'DASHBOARD.md').write_text(DASHBOARD, encoding='utf-8')
    git(work, 'add', 'DASHBOARD.md')
    git(work, 'commit', '-q', '-m', 'dashboard')
    git(work, 'push', '-q', '-u', 'origin', 'dashboard')
    git(work, 'switch', '-q', 'master')
    return work


def feature(work, name, merged=True, commit=True):
    """`.worktrees/<이름>`에 브랜치를 만들고, merged면 병합 커밋으로 master에 넣는다."""
    tree = work / '.worktrees' / name.replace('/', '-')
    git(work, 'worktree', 'add', '-q', str(tree), '-b', name, 'origin/master')
    if commit:
        (tree / f"{name.replace('/', '-')}.txt").write_text('x', encoding='utf-8')
        git(tree, 'add', '.')
        git(tree, 'commit', '-q', '-m', name)
        git(tree, 'push', '-q', 'origin', name)
    if merged:
        git(work, 'merge', '-q', '--no-ff', '-m', f'Merge {name}', name)
        git(work, 'push', '-q', 'origin', 'master')
    git(work, 'fetch', '-q', '--prune', 'origin')
    return tree


def branches(work):
    return set(git(work, 'for-each-ref', '--format=%(refname:short)', 'refs/heads').split())


def sweep(work, **kwargs):
    kwargs.setdefault('min_age_hours', 0)
    return sweep_worktrees.sweep(work, **kwargs)


def test_merged_clean_branch_and_worktree_are_removed(repo):
    tree = feature(repo, 'feat/done')
    report = sweep(repo, apply=True)
    assert not tree.exists()
    assert 'feat/done' not in branches(repo)
    assert len(report.removed) == 1 and not report.failed


def test_report_only_removes_nothing(repo):
    tree = feature(repo, 'feat/done')
    report = sweep(repo)
    assert tree.exists() and 'feat/done' in branches(repo)
    assert len(report.removed) == 1


def test_unmerged_branch_is_kept(repo):
    tree = feature(repo, 'feat/open', merged=False)
    report = sweep(repo, apply=True)
    assert tree.exists() and 'feat/open' in branches(repo)
    assert '병합 안 됨' in report.kept[0]


def test_branch_on_dashboard_is_kept(repo):
    tree = feature(repo, 'feat/active')
    report = sweep(repo, apply=True)
    assert tree.exists() and '대시보드에 있음' in report.kept[0]


def test_uncommitted_work_is_kept(repo):
    tree = feature(repo, 'feat/done')
    (tree / 'note.txt').write_text('아직 안 넣은 것', encoding='utf-8')
    report = sweep(repo, apply=True)
    assert (tree / 'note.txt').exists() and 'note.txt' in report.kept[0]


def test_ignored_run_output_is_kept_but_cache_is_not(repo):
    kept = feature(repo, 'feat/runs')
    (kept / 'runs' / '261207_01').mkdir(parents=True)
    (kept / 'runs' / '261207_01' / 'result.json').write_text('{}', encoding='utf-8')
    cache = feature(repo, 'feat/cache')
    (cache / 'pkg' / '__pycache__').mkdir(parents=True)
    (cache / 'pkg' / '__pycache__' / 'a.pyc').write_bytes(b'')
    (cache / 'runs' / '_llm' / 'usage').mkdir(parents=True)
    (cache / 'runs' / '_llm' / 'usage' / 'a.lock').write_text('', encoding='utf-8')
    report = sweep(repo, apply=True)
    assert (kept / 'runs' / '261207_01' / 'result.json').exists()
    assert not cache.exists(), report.lines(True)
    assert any('무시 파일' in line for line in report.kept)


def test_new_branch_without_commits_is_kept(repo):
    tree = feature(repo, 'feat/new', merged=False, commit=False)
    report = sweep(repo, apply=True)
    assert tree.exists() and '자기 커밋 없음' in report.kept[0]


def test_recent_branch_waits_unless_named_as_mine(repo):
    tree = feature(repo, 'feat/done')
    report = sweep(repo, apply=True, min_age_hours=24)
    assert tree.exists() and '시간' in report.kept[0]
    sweep(repo, apply=True, min_age_hours=24, mine='feat/done')
    assert not tree.exists()


def test_recent_branch_without_worktree_does_not_wait(repo):
    tree = feature(repo, 'feat/done')
    git(repo, 'worktree', 'remove', str(tree))
    sweep(repo, apply=True, min_age_hours=24)
    assert 'feat/done' not in branches(repo)


def test_unreadable_dashboard_removes_nothing(repo, monkeypatch):
    tree = feature(repo, 'feat/done')
    monkeypatch.setattr(sweep_worktrees, 'DASHBOARD', 'origin/no-such-branch')
    report = sweep(repo, apply=True, remote=True)
    assert tree.exists() and not report.removed


def test_remote_branch_follows_the_local_verdict(repo):
    feature(repo, 'feat/done')
    feature(repo, 'feat/active')
    report = sweep(repo, apply=True, remote=True)
    remotes = git(repo, 'ls-remote', '--heads', 'origin')
    assert 'feat/done' not in remotes and 'feat/active' in remotes
    assert 'dashboard' in remotes and 'master' in remotes
    assert 'origin/feat/done' in report.removed


def test_unregistered_folder_is_removed_only_when_empty(repo):
    empty = repo / '.worktrees' / 'left-empty' / 'web'
    empty.mkdir(parents=True)
    full = repo / '.worktrees' / 'left-full'
    full.mkdir(parents=True)
    (full / 'a.txt').write_text('x', encoding='utf-8')
    sweep(repo, apply=True)
    assert not empty.parent.exists() and (full / 'a.txt').exists()


def test_leftover_link_is_unlinked_without_touching_its_target(repo, tmp_path):
    target = tmp_path / 'node_modules'
    target.mkdir()
    (target / 'pkg.json').write_text('{}', encoding='utf-8')
    link = repo / '.worktrees' / 'left-link' / 'web' / 'node_modules'
    link.parent.mkdir(parents=True)
    if os.name == 'nt':
        made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True)
        assert made.returncode == 0, made.stderr
    else:
        link.symlink_to(target, target_is_directory=True)
    sweep(repo, apply=True)
    assert not (repo / '.worktrees' / 'left-link').exists()
    assert (target / 'pkg.json').exists()
