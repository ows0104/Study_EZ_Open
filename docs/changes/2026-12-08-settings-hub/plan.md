# 설정 개편 1차: 설정 메뉴·사이드바 고정·자판 단축키·시작 화면·뒤로가기 — 구현 계획

## 변경 범위·대상 파일·순서

웹만.

1. 겹층 — 새 `web/src/settings/layer.ts`, `web/src/App.tsx`, `web/src/styles/base.css`(`.route-layer` 두 줄), `web/src/bank/quizTimer.ts`.
2. 들어오는 길 — `web/src/shell/Sidebar.tsx`(설정 메뉴, 고정·순서 반영, 계정 메뉴의 설정 뺌), `web/src/StudyNav.tsx`(설정),
   `web/src/shortcuts/ShortcutDialog.tsx`(「단축키」가 설정을 연다, 옛 창 삭제)·`shortcuts.css` 삭제, `web/src/bank/RootSolve.tsx`(「단축키 지정」).
3. 설정 — `web/src/settings/SettingsPage.tsx`·`CohortPicker.tsx`(설정 줄 꼴), 새 `ShortcutKeyboard.tsx`·`settings.css`, 새 `web/src/shell/menuPrefs.ts`.
   강의 패널 순서 — 새 `web/src/calendar/panelOrder.ts`, `calendar/EventPanel.tsx`(KeyActions 칸을 순서대로), `calendar/ReviewAction.tsx`(`sub`).
4. 시작 화면 — `web/src/today/startScreen.ts`(강의 목록), `TodayPage.tsx`·`today.css`(맨 아래 고르기 삭제).
5. 안내 — `web/src/notices/GuidePage.tsx`(설정 세 군데).
6. 검사 — 새 `web/tests/settings-menu.test.cjs`, `web/tests/today.test.cjs`(강의 목록).

## 검사 명령과 성공 조건

- `npm --prefix web run typecheck`, `npm --prefix web run build` — 통과.
- `node --test web/tests/settings-menu.test.cjs web/tests/today.test.cjs web/tests/shortcuts.test.cjs` — 통과.
- 화면(`web/tests/today.html?shell=/today`, 가짜 응답): 설정 열기·뒤로 후 같은 DOM·스크롤, 풀이 화면(StudyNav)에서 열고 돌아오기, 숨은 화면 키 차단, 자판 지정·충돌·Esc·조합 키, 사이드바 고정·순서.

## 위험·복원·승인할 범위

- 숨은 화면이 `display:none`이라 크기를 재는 화면은 돌아올 때 다시 잰다.
- 숨은 화면의 window 캡처 단계 키 처리(캘린더 채팅 분할 창)는 막지 않는다.
- 복원: 병합 커밋 revert. 남는 데이터는 이 기기의 `studyez-sidebar-menu`뿐(무시된다).
