# 강의 목록 「별표 모아풀기」: 체크한 강의의 별표만 (2026-12-10)

## Intent

사용자(12-10, 강의 목록에서 연구윤리 3강의를 체크한 화면. 막대에 「★ 별표 모아풀기 37」):
「이 강의에는 표시한 별표가 없는데도 그냥 체크하기만 하면 별표가 나오는 거 같아. 정확히 체크한 강의들의 별표만 모아풀 수 있게 변경해줘.」

## 원인

막대의 「별표 모아풀기」는 체크와 무관했다(`2026-12-03-jokbo-memo-star` 「강의를 가리지 않고 전부」).
`BankBatch`가 계정의 족보 별표 문항 수만 세어 넘겼고, 단추는 늘 `/study/jokbo-mix?starred=1`(전부)을 열었다.
그래서 별표가 없는 강의만 체크해도 전체 수(37)가 붙은 단추가 체크한 강의의 단추들과 같은 줄에 보였다.

## 변경

- `web/src/bank/BankBatch.tsx`: 별표 문항의 수 대신 문항마다의 시간표 칸(`eventId`)을 넘긴다. 요청은 그대로(`/api/jokbo/notes?starred=true`).
- `web/src/bank/StudyOverview.tsx`: 강의를 체크하면 체크한 강의(칸)의 별표만 센다.
  - 수는 그 강의들의 별표 문항 수, 누르면 그 강의들만 연다(`?starred=1&e=…`).
  - 체크한 강의에 별표가 없으면 단추가 없다.
  - 체크가 없으면 지금처럼 별표 전부(수·주소 그대로).
- `web/src/bank/mixLinks.ts`: `jokboStarredHref(eventIds)`.
- `web/src/notices/GuidePage.tsx`: 안내 한 줄.

족보 모아풀기 화면(`JokboMix`의 `StarredMix`)은 이미 `e=`로 넘어온 칸의 별표만 낸다(오답노트가 쓰던 길). 건드리지 않았다.
서버·DB 변경 없음. 복습 퀴즈(Main-Quiz) 별표는 이 단추의 대상이 아니다(오답노트 퀴즈 탭의 「별표 모아풀기」, `2026-12-08-mq-star`).

## Test

- `tsc -b --noEmit`, `vite build` 통과.
- 고정물(브라우저, 가짜 API):
  - 새 `tests/list-star-mix.html` ALL PASSED — 체크 없음 5(전부) / 별표 없는 강의만 체크하면 단추 없음 /
    별표 강의를 체크하면 그 수(3 → 4)와 그 칸만(`e=0`, `e=0&e=2`) / 선택 해제하면 다시 전부.
  - `tests/jokbo-notes.html` ALL PASSED — `?starred=1&e=E2`는 그 강의의 별표 문항만(추가한 검사 2개).
  - `tests/wrong-notes.html` ALL PASSED, `tests/study-management.html` 화면 정상.
