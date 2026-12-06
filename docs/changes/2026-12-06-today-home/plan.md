# 「오늘」 페이지: 오늘 할 일을 순서대로, 시작 화면 고르기 — 구현 계획

## 변경 범위·대상 파일·순서

웹만 바뀐다. 서버·DB·러너·문항·학습 기록은 건드리지 않는다.

1. 계산과 설정 — `web/src/today/plan.ts`(예습 줄·복습 줄, 화면과 떼어 검사), `web/src/today/startScreen.ts`(시작 화면 설정, `/`가 갈 곳).
2. 화면 — `web/src/today/TodayPage.tsx`, `web/src/today/today.css`.
   이미 있는 계산을 내보내 쓴다: `bank/StudyOverview.tsx`의 `lectureRows`, `calendar/CalendarPage.tsx`의 `nextExam`(둘 다 `export`만 붙였다).
3. 주소 — `web/src/App.tsx`: `/today` 추가, 캘린더를 `/calendar`로, `/`는 시작 화면으로 보냄. 「오늘」은 따로 받는 조각이고 시작 화면일 때만 미리 받는다.
4. 들어오는 길 — `shell/Sidebar.tsx`(「오늘」을 캘린더 위에), `StudyNav.tsx`(풀이 화면 위 메뉴), `bank/BankBatch.tsx`·`bank/DailyGoal.tsx`(「캘린더로」 링크를 `/calendar`로).
5. 설정·안내 — `settings/SettingsPage.tsx`(「시작 화면」), `notices/GuidePage.tsx`(「한눈에」 문단), `docs/map.md`, `web/CLAUDE.md`.
6. 검사 자료 — `web/tests/today.test.cjs`, 화면 확인용 `web/tests/today.html`·`today.tsx`(가짜 응답으로 네 경우와 실제 앱 틀을 그린다).

## 검사 명령과 성공 조건

- `npm --prefix web run typecheck` — 오류 없음.
- `npm --prefix web run build` — 성공, 「오늘」이 따로 받는 조각으로 나온다.
- `node --test web/tests/today.test.cjs` — 6개 통과(예습 줄 범위, 복습 줄 나누기, 못 받은 카드 수를 0으로 그리지 않음, 날짜 글, `/`가 갈 곳).
- 건드린 파일의 기존 검사: `firstScreen`·`preferences`·`calendar-titles`·`study-plan-empty`·`shortcuts`·`study-blocks`.
- 화면 확인(`/tests/today.html`): 진행 중·새 블럭·다 끝남·실패 네 경우, 휴대폰 폭,
  실제 앱 틀에서 `/` → `/today`, 옛 `/?date=…&event=…` → `/calendar?…`, 설정과 맨 아래에서 시작 화면 바꾸기.

## 위험·복원·승인할 범위

- 병합하면 모든 학생의 첫 화면이 캘린더에서 「오늘」로 바뀐다(사용자 2026-12-06 「모두 「오늘」로」). 캘린더는 메뉴 한 번, 설정에서 되돌릴 수 있다.
- `/calendar`로 옮겼으므로 즐겨찾기한 `/`는 시작 화면으로 간다. 날짜·강의가 붙은 옛 주소는 캘린더로 간다.
- 복습 줄은 이번 블럭 강의마다 Main-Quiz 요약을 한 번씩 묻는다(강의 목록과 같은 요청·같은 60초 캐시). 블럭 밖 강의는 묻지 않는다.
- 복원: 병합 커밋 하나를 `git revert`하면 전과 같다. 저장되는 것은 이 브라우저의 설정 두 개(`studyez-start-screen`, `studyez-today-flow-closed`)뿐이라 남는 데이터가 없다.
- 사람에게 묻는 것에 닿는 일(운영 DB·학습 기록·공개 범위)은 없다. ②~⑥은 AI 추천안이라 병합 전에 사용자가 화면을 본다.
