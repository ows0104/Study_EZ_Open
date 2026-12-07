# 세션이 끝난 것을 치운다 (2026-12-07)

## Intent

2026-12-07 사용자: 「지금 브랜치와 파일, 폴더들이 쌓이잖아. 작업 규칙을 변경하여 세션들이 알아서 정리하도록 하는 건 어때?」
→ 안을 보고 「규칙 고치고 정리도」.

그날 센 것: 병합이 끝났는데 남은 로컬 브랜치 15(전체 18), 원격 브랜치 18(전체 20), worktree 6(전체 13).
종료 규칙은 대시보드 행 지우기뿐이었고, GitHub는 병합 뒤 브랜치를 지우지 않았고, worktree 자리가 세 곳이었다.

## 바뀐 것

- 대원칙 2번에 쓸기(`python scripts/sweep_worktrees.py --apply`), 종료 절차에 자기 것 정리(`--mine`)를 넣었다.
  `CLAUDE.md`, `AGENTS.md`, [협업 문서 「정리」](../../development/collaboration.md#정리--끝난-것은-세션이-치운다).
- worktree 자리는 `.worktrees/<이름>` 하나(대시보드는 `.worktrees/dashboard`). `.gitignore`에 `/.worktrees/`.
- `scripts/sweep_worktrees.py`: 병합 커밋으로 master에 들어갔고, 미커밋·다시 못 만드는 무시 파일이 없고,
  대시보드에 없고, worktree가 있으면 하루 조용했던 것만 지운다. 정션만 남은 껍데기 폴더는 링크만 뗀다.
- GitHub 저장소 설정 `delete_branch_on_merge`를 켰다.

## 결과

`--apply --remote` 한 번: 로컬 브랜치 18 → 9, 원격 20 → 8, worktree 13 → 11, 빈 폴더 3과 껍데기 1 제거.
남은 병합 끝 worktree 넷(usage-timeline, jokbo-read-green, research1-titles, batch-order-test-count)은
움직인 지 하루가 안 돼 남겼다. 다음 세션의 쓸기가 치운다.

검사: `python -m pytest tests/development/test_sweep_worktrees.py`(13).

## 안 한 것

- `C:\sez`의 기존 폴더 55·파일 160은 분류하지 않았다(상시 도구와 일회용이 섞여 있다).
- `runtime-569a1a04`·`runtime-e88f5df1`은 어느 쪽이 살아 있는지 확인하지 않아 그대로 뒀다.
