# 강의 패널 족보 칸을 처음부터, 족보 없으면 비활성 (2026-12-09)

## Intent

사용자(12-09): 「사이드 패널 눌렀을때 족보가 일시적으로 없었다가 생겨. 처음부터 다 있게 해줘.
그리고 족보도 붙어있지 않다면 비활성화해줘.」

원인: 강의 패널의 `JokboAction`이 패널이 열린 뒤에야 칸 하나의 요약(`GET /api/jokbo/events/{id}/summary`,
서버 캐시 없이 R2에서 읽음)을 물었고, 답이 오기 전과 404일 때는 칸을 아예 그리지 않았다.
그래서 다른 단계가 다 선 뒤 족보 칸이 끼어들었고, 족보가 없는 강의에는 칸이 없었다.

## 변경

- `web/src/calendar/jokboSummaries.ts`(새): 시간표 칸 → 족보 요약 캐시(요약 / 없음 확인 / 모름).
  - `usePrefetchJokbo(ids)`: 보이는 칸들의 요약을 기존 `POST /api/jokbo/summaries`(서버 60초 캐시, 200개씩)로 미리 받는다.
  - `useJokboSummary(id)`: 캐시 값으로 바로 그리고, 칸 하나를 다시 물어 새로 올라온 족보도 반영한다.
- `web/src/calendar/CalendarPage.tsx`: 보이는 주의 칸 요약을 미리 받는다.
- `web/src/bank/StudyOverview.tsx`: 이미 받던 블럭의 족보 요약을 같은 캐시에 넘긴다(학습 현황에서 여는 패널도 처음부터).
- `web/src/calendar/JokboAction.tsx`: 강의 단계 줄에서는 족보 칸이 늘 선다. 족보가 없거나 아직 모르면
  「▶ 풀기」가 다른 단계와 같은 비활성 모양(`is-disabled`, 툴팁 「이 강의에 붙은 족보가 없습니다.」).
  자료가 없는 칸(시험·행사 등)에서는 지금처럼 족보가 있을 때만 선다 — 모든 행사 칸에 빈 족보 칸이 서지 않게.

서버·DB 변경 없음.

## Test

- `npm run typecheck` 통과.
- `node tests/run-professor-preview.cjs --all`(web): 새 검사 「jokbo slot is drawn from the prefetched week summaries…」 통과 —
  fixture가 칸 하나의 요약 요청에 답하지 않아도 족보 칸이 「▶ 풀기」로 바로 서고, 족보 없는 강의는 비활성.
  같은 파일의 기존 세 검사(「복습 50%」 대기)는 이 변경 전 master에서도 같은 자리에서 실패한다(이번 변경과 무관).
