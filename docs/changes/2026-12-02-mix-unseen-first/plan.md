# 미열람 먼저(오늘 학습·모아풀기) — 구현 계획

## 변경 범위·대상 파일·순서
1. server/app/root_learning/planning.py: `plan(..., unseen_first)` 감싸기, `unseen_ahead`.
2. server/app/root_learning/content.py: `focus_unseen_first`.
3. server/app/routes/root_learning.py: overview·refocus_stream·save_focus(오늘 학습), MixStart·mix_start(모아풀기).
4. server/app/root_learning/mix.py: `arrange(..., unseen_first)`.
5. web/src/types/rootLearning.ts, web/src/bank/RootToday.tsx·RootLearning.tsx(단추·저장), RootBatch.tsx(체크·nextLane).
6. 검사: server/tests/test_root_unseen_first.py(새), test_root_mix.py(추가), web/tests/root-today-prereqs.tsx(추가), web/tests/root-batch.test.cjs(추가).

## 검사 명령과 성공 조건
- `server/.venv/Scripts/python.exe -m tests root`(Main-Quiz 서버 검사 전부), `-m tests route_contract`
- `python scripts/check_root_learning.py --check root-batch`(모아풀기 Playwright), `--check web-types`
- 브라우저: web/tests/root-today-prereqs.html 전부 PASS

## 위험·복원·승인할 범위
- 데이터 변경 없음. 되돌리기는 git revert(코드만). 기본 꺼짐이라 켜지 않은 사용자는 동작이 같다.
