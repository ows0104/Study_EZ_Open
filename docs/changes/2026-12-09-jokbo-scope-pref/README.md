# 족보 시작 화면의 범위·순서를 계정에 저장 (2026-12-09)

## Intent

사용자(12-09): 「족보 들어갈때, 같은교수만, 다른교수도, 최신, 오래된. 이 선택이 사용자별 유지가 안되는거 같아.」

## 원인

12-08 스위치 계정 저장(`2026-12-08-account-switches`) 때 족보 시작 화면의 범위·순서 선택은 옮기지 않았다.
`JokboStart`가 `localStorage["jokbo-scope:<eventId>"]`에 **강의마다·이 브라우저에만** 남겼다.
그래서 새 강의에 들어가면 기본값(같은 교수만·최신 해부터)으로 돌아갔고, 폰↔PC·다른 브라우저에서도 이어지지 않았다.
web/CLAUDE.md 규칙상 여럿 중 하나를 고르는 보기 선택은 `usePreference`로 계정에 남긴다.

## 변경

- 새 `web/src/jokbo/scopePref.ts`: `studyez:jokbo-scope`(same|more, 기본 same)·`studyez:jokbo-order`(new|old, 기본 new)를 `usePreference`로.
- `web/src/jokbo/JokboPage.tsx`(`JokboStart`): 범위·순서를 계정 값에서 읽고 쓴다. 같은 교수 문항이 없는 강의는 그 화면에서만 「다른 교수까지」로 보이고 계정 값은 바꾸지 않는다.
  연도 버튼(「2020 석승혁」 등)은 강의마다 다른 값이라 지금처럼 이 브라우저에 강의별로 남긴다(키 `jokbo-scope:<eventId>`, 이제 years·sameYears만).
  옛 키에 들어 있던 강의별 scope·order는 읽지 않는다(첫 화면은 계정 값, 없으면 기본값).
- `web/src/jokbo/JokboMix.tsx`: 모아풀기 처음 범위도 같은 계정 값을 따르고, 위쪽 「같은 교수만 / 다른 교수까지」(전체)를 누르면 계정 값을 바꾼다.
  강의별 칩은 그 판에서만. 오답 풀기는 지금처럼 처음부터 「다른 교수까지」이고 계정 값을 건드리지 않는다.
- `web/src/notices/GuidePage.tsx`: 족보 안내에 한 줄.
- `web/tests/jokbo-order.tsx`: 다른 강의에서도 범위·순서가 남는지, 서버(가짜 `/api/me/preferences`)에 가는지, 같은 교수 문항 없는 강의가 값을 바꾸지 않는지.

서버·DB 변경 없음(기존 `/api/me/preferences`).

## Test

- `npm run typecheck` 통과. `node --test tests/jokbo-selection.test.cjs tests/toggles.test.cjs` 9/9.
- 고정물(브라우저, 가짜 API): `jokbo-order` 10항목 ALL PASSED, `jokbo-year-pick`·`jokbo-notes`·`jokbo-undo`·`jokbo-subjective`·`preferences` ALL PASSED(하나씩).
- 미실행: `jokbo-mix.test.cjs`(Playwright, 이 PC에 없음) — CI가 돌린다. 로그인한 운영 화면 확인.
