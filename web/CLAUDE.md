# web 작업 안내

Study_EZ의 Vite·React·TypeScript 화면이다.
서버 HTTP API를 사용하며 로컬 생성기를 직접 부르지 않는다.

## 수정 위치

| 화면·책임 | 경로 |
|---|---|
| 오늘 할 일·시작 화면 | `src/today/` |
| 캘린더·강의 패널 | `src/calendar/` |
| 관리·카드 검토 | `src/admin/`, `src/cards/` |
| 기존 예습·복습 풀이 | `src/lecture/` |
| Quiz Bank | `src/bank/` |
| 공지·이용방법 | `src/notices/` |
| 자유 노트 | `src/notes/` (저장 HTML은 `sanitize.ts`를 거쳐 그린다) |
| 덱 모아받기 | `src/bundle/` |
| API 데이터 타입 | `src/types/`의 해당 기능 파일 |
| 색·여백 | `src/styles/` |

Quiz Bank의 `BankStudy.tsx`는 진입점이고 시작·풀이·문항 표시를
`BankStart.tsx`·`BankSolve.tsx`·`BankQuestion.tsx`로 나눈다.
생성 프롬프트의 정본은 `../content/prompts/bank/bankPrompt.md`이며 변경 시 버전을 갱신한다.

## 계약

- 캘린더의 교수 변경/신규 교수 및 실제 예습 연도는 서버 `previewSource` 요약을 사용한다.
  신규 교수는 보유 최근 5년 동일 강의 필기 기준이며 담당 미상/충돌/검색 실패는 확인 필요다.
  원본 선택과 실제 첨부가 다르면 새 예습 시작을 보류하고 기존 링크는 출처 변경 안내와 함께 보존한다.

- 기존 퀴즈 복습 간격은 서버 `app/srs.py`, Quiz Bank 문항 선택은 `app/study_engine/`의 책임이다.
- 2026-11-11부터 Quiz Bank는 legacy다. 학생 화면의 학습률은 Main-Quiz 하나이고 서버가 계산한 값(`mastery`, Main-Quiz 요약)을 표시만 한다.
  Quiz Bank 화면은 `?legacy=1`로만 연다.
- 학생에게는 관리자가 공개한 은행만 보인다.
- `/api/me`의 `isAdmin`은 플랫폼 관리자, `canManage`는 내 학번을 관리하는 사람(플랫폼 관리자·그 학번 운영자)이다(2026-12-07).
  「관리」와 강의 옆 관리 도구는 `canManage`를, 학번을 가로지르는 것(학번 탭의 열기·토큰, 운영자 지정, 전체 공지, 공용 프롬프트 고치기, 피드백함)은 `isAdmin`을 본다.
  학번이 하나뿐이면(`multiCohort` false) 학번 고르기·학번 이름·「모든 학번에」를 그리지 않는다. 화면 확인은 `tests/cohorts.html`.
- 카드 없음·오늘 학습 완료·몰아보기 완료는 다음 행동이 달라 별도로 표시한다.
- 학생용 생성 진행 API는 관리자 API와 다르다. 관리자 응답을 숨겨 그리는 방식으로 바꾸지 않는다.
- 공용 세션 원본은 `../platform/session/session.js`다.
- 학습 현황의 기본 블록은 한국 시간의 시간표·마지막 시험 종료를 기준으로 `src/bank/studyBlocks.ts`에서 고른다. 퀴즈 준비 여부는 전환 조건이 아니다. 토요일은 이전 금요일의 주, 일요일은 다음 월요일의 주다(2026-11-01 사용자 재확인). 같은 기본 블록 안의 수동 선택은 유지하고 기본 블록이 바뀌면 자동 전환한다.
- 학생이 보는 이름은 **예습 퀴즈 · 복습 퀴즈 · 족보 퀴즈**다(2026-12-06). 코드·주소·API의 Pre-Quiz·Main-Quiz는 그대로 두고,
  학생 화면의 글에만 이 이름을 쓴다. 진척 숫자는 학습률 하나를 앞에 두고 나머지는 「자세히」·「더 보기」 뒤에 둔다.
- **스위치(2026-12-08 사용자 지시, 앞으로 만드는 모든 스위치에 적용)**: 켜짐/꺼짐은 전부 공용 `<Toggle>`(`src/Toggle.tsx`) 하나로 그리고, 값은 계정마다 저장한다.
  체크박스·눌린 모양 버튼·자체 스위치로 따로 만들지 않고, `useState`만 쓰거나 localStorage에 직접 저장하지 않는다.
  화면이 정하는 값은 `useFlagPreference("studyez:<화면>-<이름>")`(`src/preferences.ts` — 서버 `/api/me/preferences`에 계정별 저장, 이 브라우저에는 사본)로 받는다.
  서버 계산을 바꾸는 스위치(Optional 제외·오늘 학습의 선행 문항)는 그 기능의 계정별 API 값을 `<Toggle>`에 넘긴다. 모양은 `styles/base.css`의 `.toggle`만 쓴다.
  스위치가 아닌 것: 목록에서 여러 개를 고르는 체크, 한 번의 제출에 딸린 확인·양식 값, 문항 내용 편집. 여럿 중 하나를 고르는 보기 선택도 `usePreference`로 계정에 남긴다.
  `tests/toggles.test.cjs`가 `role="switch"`를 직접 그린 화면을 막는다. 설계: `docs/changes/2026-12-08-account-switches/`.
- **화면 배율(2026-12-08)**: 화면 가로가 1700 CSS px보다 좁은 노트북은 `src/uiScale.ts`가 `<html>`에 zoom을 걸어 1700 화면과 같은 비율로 줄인다.
  그래서 CSS에서 화면 전체 높이·폭은 `100vh`·`100dvh`·`100vw` 대신 `var(--full-h)`·`var(--full-dh)`·`var(--full-w)`를 쓰고,
  `getBoundingClientRect`·`clientX` 값을 style 길이(left·top·height·translate)로 넣을 때는 `toCssPx()`로 바꾼다. 설계: `docs/changes/2026-12-08-viewport-scale/`.
- 버튼·단축키·화면 이름을 바꾸면 `src/notices/GuidePage.tsx`도 확인한다.
- 예습(Pre-Quiz)·Main-Quiz·족보 풀이의 단축키는 사용자가 바꾼다(2026-12-03). 키를 코드에 직접 비교하지 않고 `src/shortcuts/catalog.ts`의 행동으로 받는다.
  행동을 더하면 그 표에 한 줄(같은 상황·같은 Phase의 기본 키가 겹치면 `tests/shortcuts.test.cjs`가 막는다)과 화면의 갈래를 같이 더한다.

## 검사·배포

이 폴더에서 `npm run typecheck`, 필요하면 `npm run build`를 실행한다.
`dev`·`build`는 `scripts/pack-extension.mjs`로 확장 ZIP도 만든다.
확장 코드는 [bridge](../bridge/CLAUDE.md)를 수정한다.

설치·실행은 [README](README.md), 운영 배포는
[Pages 실행서](../docs/cloudflare-pages-runbook.md)를 따른다.
master push의 GitHub 검사 후 API가 먼저 배포되고, Pages는 같은 SHA의 API를 확인한 뒤 웹을 배포한다.
다른 브랜치/PR은 검사만 한다. [협업·자동 배포](../docs/development/collaboration.md)를 따른다.

사용자 행동을 추가/변경할 때 [이용현황 행동 등록](../docs/development/usage-actions.md)을 함께 따른다. 이용현황의 행동 이름/단위는 서버 카탈로그를 사용하며 별도 목록을 만들지 않는다.
