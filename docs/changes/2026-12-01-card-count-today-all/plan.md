# Main-Quiz: 오늘 학습을 나누지 않기 · 카드 수로 보이기 · 완료와 추가 학습 — 구현 계획

## 승인
- 사용자 2026-12-01 이 세션: 계획(나누지 않기 · 카드 수 · 완료 화면)을 보이고 추가 학습의 내용을 물음 → 「Early review, weakest first」.

## 변경 파일
1. `server/app/root_learning/planning.py`: `plan`·`plan_tasks`의 새 목표 몫을 `len(unseen)`으로(R1).
2. `server/app/root_learning/state.py`: `summary`에 `cards`(R2).
3. `web/src/types/rootLearning.ts`: `RootSummary.cards`.
4. `web/src/bank/RootToday.tsx`: `cardLine`, 카드 기준 `RootSummaryPanel`, 완료 상태·「추가 학습」(R2–R4).
5. `web/src/bank/RootSolve.tsx`: 마침 화면 제목·카드 줄·「추가 학습」(R2–R4).
6. `web/src/bank/RootLearning.tsx`: `extra()`(모아풀기 회차 열기), 링크 줄 카드 수(R2·R4).
7. `web/src/bank/RootBatch.tsx`·`BankPanel.tsx`·`calendar/ChipLearning.tsx`·`lecture/LectureMastery.tsx`: 목표 개수 문구(R2).
8. `web/src/bank/main-quiz.css`: `.mq-today.is-done`.
9. `web/src/notices/GuidePage.tsx`: 안내 두 줄.
10. 검사: `web/tests/root-learning.test.cjs`·`root-batch.test.cjs`·`bank-links.test.cjs`·`root-today-cards.tsx`.

## 겹침
- Draft PR #166(claude/mastery-target-half): `state.py`·`LectureMastery.tsx` 다른 줄. 나중 병합 쪽이 rebase.
- claude/optional-rate: `useRootCatalog.ts`만 — 겹치지 않음.

## 검사
- 서버: `server/`에서 `python -m tests`.
- 웹: `tsc -b --noEmit`, `scripts/check_root_learning.py --check root-ui`·`root-batch`.

## 되돌리기
- 서버 두 줄·웹 문구라 revert 한 번이면 된다. DB·저장 데이터 변경 없음.
  - 이미 열린 오늘 회차는 그대로다. 칩을 바꾸거나 다음 날 시작하면 새 규칙으로 계획된다.
