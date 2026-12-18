# 가입 때 이름 받기 — 구현 계획

## 변경 범위·대상 파일·순서
1. 서버: `app/models/accounts.py`(`Profile.name`, `NAME_MAX`), `app/cli.py`(`ADDED_COLUMNS` 한 줄), `app/routes/me.py`(`/me`의 `name`, `PUT /me/name`),
   `app/routes/admin.py`(`list_users`에 `name`), `app/withdrawal.py`(탈퇴 때 비움).
2. 서버 검사: `tests/test_cohort_people.py`(`naming`), `tests/test_withdrawal.py`.
3. 웹: 새 `src/settings/NameField.tsx`(`NameForm`·`NameAsk`·`saveName`), `src/firstScreen.ts`(`rememberName`), `src/types/account.ts`,
   `src/auth.tsx`(승인 대기), `src/App.tsx`(띠), `src/settings/SettingsPage.tsx`(계정 줄), `src/admin/UsersTab.tsx`(이름 열), `src/PrivacyPage.tsx`, `src/styles/base.css`.
4. 화면 고정물: 새 `web/tests/signup-name.html`·`.tsx`, `web/tests/cohorts.tsx`(가짜 응답에 `name`).

## 검사 명령과 성공 조건
- `server/`에서 `-m tests`(전체). 새 검사: 승인 전 이름 적기, 검증 422 세 가지, 관리 목록에 이름, 일반 회원은 목록 403, 탈퇴 때 비움.
- `npm --prefix web run typecheck`·`build`, `python -m pytest tests/bridge`(가짜 useMe).
- 고정물 `tests/signup-name.html`(기본·`?page=users`·`?page=ask`)을 브라우저로 열어 저장·「나중에」를 눌러 본다.

## 위험·복원·승인할 범위
- **운영 DB 열 추가는 따로 승인받는다**([사람에게 묻는 것](../../development/README.md#사람에게-묻는-것)). master 병합이 API를 자동 배포하므로 **병합 전에** 열이 있어야 한다.
  순서: 승인 → 운영 `init-db`(잠금 대기 틀 `C:/sez/prod_initdb/apply.py`, lock_timeout) → 열 확인 → 병합.
- 열은 기본값이 있는 추가라 옛 API도 그대로 돈다. 되돌릴 때는 코드만 revert하고 열은 둔다(빈 값뿐이면 지워도 된다 — 지우는 것도 승인 사항).
- 개인정보처리방침 문구가 바뀐다(시행일 2026-12-17).
