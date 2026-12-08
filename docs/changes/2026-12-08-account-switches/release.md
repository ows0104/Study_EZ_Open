# 모든 스위치를 공용 토글로·값은 계정별 저장 — 배포 준비

## 코드 리뷰·검증 결과

- 서버(격리 sqlite, 2026-12-08): `python -m tests preferences`·`shortcuts`·`route_contract`·`cohort_isolation` 통과.
- 웹: `npm run typecheck`·`npm run build` 통과. `node --test tests/toggles.test.cjs tests/shortcuts.test.cjs` 14/14.
- 브라우저(가짜 API 고정물, 운영 DB 아님): `tests/preferences.html` ALL PASSED — 사본으로 먼저 그림 → 서버 값이 이김 → 이 브라우저에만 있던 값은 올림 →
  누른 키만 보냄 → 끊긴 동안 누른 키를 다음 저장에 같이 보냄. `tests/root-today-prereqs.html` ALL PASSED. `study-overview.html`·`root-solve-bar.html`에서 토글 모양 확인.
- 미실행: playwright 검사(`root-batch.test.cjs`·`root-learning.test.cjs`·`jokbo-mix.test.cjs` — 이 PC에 playwright 없음). 선택자를 스위치로 맞추고
  `root-batch`의 「새로고침 뒤 기본값」 단언을 「켜 둔 스위치가 남는다」로 바꿨으나 돌려 보지는 못했다. 로그인한 운영 화면 확인도 미실행.
- 건드리지 않은 것: 오답노트(`jokbo/WrongNotePage.tsx`의 「전체 정답 보기」)·설정 화면·좌측 메뉴 — 진행 중인 다른 브랜치의 파일이다.

## 배포 대상 버전·순서·데이터 변경

- 브랜치 `claude/account-switches`(origin/master b8619328 기준). 서버 + 웹.
- 데이터 변경: 운영 DB에 새 표 `user_preferences`(user_id PK, prefs JSON, updated_at) 하나. 기존 표·행은 안 건드린다.
- 순서:
  1. (사람 승인 뒤) 운영 표 생성 — `cd server` → `.venv/Scripts/python.exe ../docs/changes/2026-12-08-account-switches/create_table.py <운영 .env>`.
     출력이 `user_preferences: 새로 만듦 · RLS 켜짐`이어야 한다.
  2. PR Ready → CI → master 병합(API → Pages 자동 배포).
- 표 없이 병합되면 `/api/me/preferences`만 500이고 스위치는 이 브라우저 사본으로 동작한다(지금과 같다).

## 배포 후 확인·롤백·필요한 사람 승인

- 확인: 라이브 openapi에 `/api/me/preferences` GET·PATCH, 로그인한 화면에서 스위치 하나를 누르고 → 다른 브라우저에서 같은 값인지.
- 롤백: 병합 커밋 revert. 표는 남겨도 옛 코드와 무관하다(지울 때는 별도 승인).
- 사람 승인이 필요한 것: ① 운영 DB 표 생성 ② 스키마 변경이 든 master 병합. 둘 다 아직 승인받지 않았다.
