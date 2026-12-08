# 구현 계획

## 변경 범위·대상 파일·순서

1. 웹 — `web/src/settings/SettingsPage.tsx`(창·탭·회원 탈퇴), `settings.css`, `layer.ts`(주석), `web/src/App.tsx`(설정 겹층 부분), `web/src/notices/GuidePage.tsx`(설정 설명 세 곳).
2. 서버 — 새 `server/app/withdrawal.py`, `server/app/routes/me.py`(`/me/withdraw`).
3. 검사 — 새 `server/tests/test_withdrawal.py`, `web/tests/redesign-shell.tsx`(설정을 캘린더 위에, `/api/cohorts` 빈 목록).

## 검사·리뷰·배포·롤백

웹 typecheck·build·node 검사, 서버 `-m tests withdrawal preferences shortcuts`. 고정물 화면을 브라우저 창에서 사용자에게 보이고 OK 뒤 병합.
롤백은 PR 되돌리기(스키마 변경 없음). 이미 탈퇴한 계정의 익명화는 되돌릴 수 없다 — 의도된 동작.
