# 모든 스위치를 공용 토글로·값은 계정별 저장 — 구현 계획

## 변경 범위·대상 파일·순서

1. 서버: `server/app/models/accounts.py`(UserPreferences, RLS)·`models/__init__.py`, `server/app/routes/me.py`(GET·PATCH `/api/me/preferences`),
   `server/tests/test_preferences.py`, `server/tests/test_route_contract.py`.
2. 웹 저장소·컴포넌트: `web/src/preferences.ts`(서버 저장, 함수 이름·키 그대로), 새 `web/src/Toggle.tsx`, `web/src/styles/base.css`(`.toggle`).
3. 화면 연결: `bank/quizTimer.ts`·`quizMode.ts`·`lectureNameHidden.ts`(훅으로), `bank/RootBatch.tsx`·`RootSolve.tsx`·`RootToday.tsx`·`RootQuestionList.tsx`·
   `RootMap.tsx`·`StudyOverview.tsx`, `jokbo/JokboPage.tsx`, `admin/BankCardReview.tsx`·`UsageTab.tsx`, 화면별 중복 스위치 CSS 삭제.
4. 검사: 새 `web/tests/preferences.html`·`.tsx`(가짜 API), 새 `web/tests/toggles.test.cjs`(규칙), 기존 검사의 선택자(`root-today-prereqs.tsx`, `root-batch.test.cjs`, `root-learning.test.cjs`).
5. 문서: `web/CLAUDE.md`(앞으로의 규칙), `docs/deployment.md`, `docs/development/usage-actions.md`, `docs/map.md`, `create_table.py`.

## 검사 명령과 성공 조건

- server: `PYTHONPATH=.. python -m tests preferences`, `shortcuts`, `route_contract`, `cohort_isolation`.
- web: `npm run typecheck`, `npm run build`, `node --test tests/toggles.test.cjs tests/shortcuts.test.cjs`.
- 브라우저(가짜 API 고정물): `tests/preferences.html`·`root-today-prereqs.html` ALL PASSED, `study-overview.html`·`root-solve-bar.html`에서 토글 모양 확인.

## 위험·복원·승인할 범위

- 운영 DB에 새 표 하나. 표 없이 배포돼도 `/api/me/preferences`만 실패하고 스위치는 이 브라우저 사본으로 동작한다.
- 복원: 병합 커밋 revert. 표는 남겨도 옛 코드와 무관하다.
- 사람 승인이 필요한 것: 운영 표 생성, 스키마 변경이 든 master 병합.
