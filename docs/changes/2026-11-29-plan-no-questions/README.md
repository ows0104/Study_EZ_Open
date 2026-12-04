# 「오늘 복습」 — 풀 문제가 없으면 목표 숨기기 (2026-11-29)

사용자: 생식·성장·발달 1 블럭 첫날 전(11-29, 일) 캘린더 머리에 「오늘 복습 15.1%p · 푼 문제 0」이 떴다 —
「복습 퀴즈 15.1%는 왜 붙어있지?」 → 설명 뒤 「문제 없으면 숨기기」.

원인: 같은 날 12-04 평가를 이 블럭의 시험으로 묶자(`2026-11-29-repro-timetable`) 19강의 시험 계획이 생겼다.
계획(`study_engine/planning.daily_plan`)은 Main-Quiz 미준비 강의를 0%로 두고 시험 2일 전까지의 목표를
오늘부터 나눈다. 열린 문제가 하나도 없어도 하루 목표가 나온다 — 풀 수 없는 목표다.

바꾼 것(웹만, 계획 계산·API 그대로):
- `web/src/types/studyPlan.ts` `hasNoQuestions(plan)`: 시험 범위 강의 전부가 Main-Quiz 미준비(`unassessedLectures ≥ lectureCount`, 범위가 비면 아님)
- 캘린더 머리 「오늘 복습」 카드: 그때 숫자 「–」, 작은 글씨 「아직 풀 문제 없음」, 막대 없음
- 시험까지 오늘의 학습 목표 판: 배지 「아직 풀 문제 없음」과 안내 한 줄, 진행 막대 없음
- 이용방법 문구 한 줄

검사: `npm run typecheck`·`npm run build` 통과, 새 `web/tests/study-plan-empty.test.cjs` 3 통과.
(`web/tests/study-blocks.test.cjs`의 StudyOverview 카드 열 검사 1개는 이 변경 전부터 실패 — 건드리지 않은 파일, CI 밖)
