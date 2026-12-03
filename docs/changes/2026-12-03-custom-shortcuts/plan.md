# 풀이 단축키 사용자 지정(계정별 서버 저장) — 구현 계획

## 변경 범위·대상 파일·순서

1. 서버: `server/app/models/accounts.py`(UserShortcuts, RLS)·`models/__init__.py`, `server/app/routes/me.py`(GET·PUT `/api/me/shortcuts`),
   `server/tests/test_shortcuts.py`, `server/tests/test_route_contract.py`.
2. 웹 새 모듈 `web/src/shortcuts/`: `catalog.ts`(행동 표·판정), `store.ts`(저장 훅), `ShortcutDialog.tsx`(창·버튼·키 표시), `shortcuts.css`. 검사 `web/tests/shortcuts.test.cjs`.
3. 웹 화면 연결(키 처리와 키 표시만): `lecture/PreQuiz.tsx`, `bank/RootSolve.tsx`, `bank/BankQuestion.tsx`(사진 ←→·선지 aria), `bank/RootOrder.tsx`(aria),
   `jokbo/JokboPage.tsx`(JokboSolve), `jokbo/JokboBody.tsx`(aria), `jokbo/itemNotes.tsx`(StarButton, isStarKey 삭제).
4. `web/src/notices/GuidePage.tsx` 안내 문단, `docs/deployment.md` 표 생성 줄, `docs/development/usage-actions.md`·`docs/map.md` 한 줄, `create_table.py`.

## 검사 명령과 성공 조건

- server: `PYTHONPATH=.. python -m tests shortcuts`, `route_contract`, `personal_prompts`, `usage_actions`.
- web: `npm run typecheck`, `npm run build`, `node --test tests/shortcuts.test.cjs tests/jokbo-selection.test.cjs tests/jokbo-resume.test.cjs`.
- 브라우저(격리 고정물 서버): 복습에서 창 열기 → 겹치는 키 거절 → 새 키 저장(PUT 200) → 그 키로 동작 → 새로고침 뒤 유지.
  예습·족보 창, 기존 고정물(root-choice-keys·root-solve-bar·root-order·root-photo-quiz·jokbo-notes·jokbo-undo·jokbo-order 등) ALL PASSED.

## 위험·복원·승인할 범위

- 운영 DB 새 표 생성(사람 확인) → PR 병합(API → Pages). 스키마 변경이 섞인 배포라 병합도 사람 승인.
- 롤백은 PR revert(표는 남아도 옛 코드와 무관, 웹은 기본 키로 돌아간다).
- 표를 안 만들고 병합해도 풀이·로그인은 영향 없고 단축키 저장만 실패한다(창이 「불러오지 못했습니다」).
