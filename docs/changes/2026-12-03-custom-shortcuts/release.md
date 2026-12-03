# 풀이 단축키 사용자 지정(계정별 서버 저장) — 배포 준비

## 코드 리뷰·검증 결과

- 서버(격리 sqlite, 2026-12-03): `python -m tests shortcuts`·`route_contract`·`personal_prompts`·`usage_actions`·`startup_auth` 모두 통과.
- 웹: `npm run typecheck`·`npm run build` 통과. `node --test tests/shortcuts.test.cjs tests/jokbo-selection.test.cjs tests/jokbo-resume.test.cjs tests/prequiz-cloze.test.cjs` 32/32.
- 브라우저(격리 고정물 API·웹 서버, 운영 DB 아님):
  - 복습: 창이 지금 Phase 행동만 보인다 → 「이 문제 보류」에 Space → 「앞면의 「답 보기」에 쓰고 있습니다」로 거절 → S 지정(PUT 200) → S로 보류 동작 → 새로고침 뒤 유지.
  - 「자세히」: 앞면·뒷면·모두 세 묶음. 예습: Space 빼고 F 지정 → Space는 안 듣고 F로 답 보기, 뒷면 Space는 그대로 「이해했어요」. 족보 창 확인.
  - 서버 응답을 막으면 「불러오지 못했습니다 · 다시 불러오기」, 저장 버튼 잠김.
  - 기존 고정 화면 ALL PASSED: root-choice-keys, root-solve-bar, root-order, root-photo-quiz, jokbo-notes, jokbo-undo, jokbo-order,
    choice-explanations, root-prerequisite-tag, root-figure-masks, bank-advance, bank-suspension, matching, sequence.
- 리뷰에서 고친 것: 족보 별표의 Shift+Q가 빠졌던 것(기본 키에 추가). 기본 키 겹침은 `tests/shortcuts.test.cjs`가 막는다.
- 요청과 달라진 점(의도에 적음): 같은 Phase면 문제유형이 달라도 같은 키를 못 준다 — 유형은 한 문항에 같이 나온다(힌트 + 선지).
  「답 보기」 Space가 기억 확인형에서 먼저 선지를 펴는 것은 한 행동(`review.reveal`)으로 두었다.
- 기본 키로 쓰던 사람에게 달라지는 것: Main-Quiz에서 Shift+Space·Shift+Enter·Shift+Z는 더 이상 듣지 않는다(지정하면 듣는다).
  버튼에 포커스가 있어도 H·V 등 글자 키가 듣는다(Space·Enter만 그 버튼을 누른다).
- 미실행: 로그인한 운영 화면 확인, playwright 검사(`jokbo-mix.test.cjs` — CI). 옛 풀이 화면(BankSolve 등)은 건드리지 않았다.

## 배포 대상 버전·순서·데이터 변경

- 브랜치 `claude/custom-shortcuts`(origin/master 13736cf3 기준). 서버 + 웹.
- 데이터 변경: 운영 DB에 새 표 `user_shortcuts`(user_id PK, bindings JSON, updated_at) 하나. 기존 표·행은 안 건드린다.
- 순서:
  1. (사람 승인 뒤) 운영 표 생성 — `cd server` → `.venv\Scripts\python.exe ../docs/changes/2026-12-03-custom-shortcuts/create_table.py <운영 .env>`.
     출력이 `user_shortcuts: 새로 만듦 · RLS 켜짐`이어야 한다.
  2. PR Ready → CI → master 병합(API → Pages 자동 배포).
- 표 없이 병합되면 `/api/me/shortcuts`만 500이고 풀이·로그인은 그대로다(기본 키로 듣고 창은 「불러오지 못했습니다」).

## 배포 후 확인·롤백·필요한 사람 승인

- 확인: 라이브 openapi에 `/api/me/shortcuts` GET·PUT, 로그인한 화면에서 키 하나 지정 → 새로고침 뒤 유지 → 기본값으로 되돌리기.
- 롤백: 병합 커밋 revert. 표는 남겨도 옛 코드와 무관하다(지울 때는 별도 승인).
- 사람 승인이 필요한 것: ① 운영 DB 표 생성 ② 스키마 변경이 든 master 병합. 둘 다 아직 승인받지 않았다.
