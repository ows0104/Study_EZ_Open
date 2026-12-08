# 「오늘」 플래너형 개편 — 구현 계획

- `web/src/today/plan.ts`: `jokboRows`·`needRows`·`mergeDay`·`planHash`·`PLAN_GROUPS` 추가(기존 `previewRows`·`reviewPlan` 그대로).
- `web/src/today/removed.ts`(새): 뺀 계획을 계정 설정에 저장.
- `web/src/today/TodayPage.tsx`·`today.css`: 플래너형으로 다시 씀.
- `web/src/types/jokbo.ts`: `JokboSummary.sameSeen`.
- `server/app/routes/jokbo.py`: `jokbo_summaries`에 `sameSeen`. `server/tests/test_jokbo.py` 보강.
- `web/src/notices/GuidePage.tsx`: 「오늘」 설명 세 곳.
- `web/tests/today.tsx`(고정물)·`today.test.cjs`(계산 검사 3개 추가).

검사: `node --test web/tests/today.test.cjs`, `npm --prefix web run typecheck`, `server -m tests jokbo`, 고정물 `/tests/today.html?shell=/today`(`&case=done`).
프로토타입은 사용자와 여섯 번 고쳐 확정했다(2026-12-08).
