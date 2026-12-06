# 「오늘」 페이지: 오늘 할 일을 순서대로, 시작 화면 고르기 — 배포 준비

## 코드 리뷰·검증 결과

2026-12-06, `claude/today-home`(base `origin/master` e40050f2)에서 실행했다.

| 검사 | 결과 |
|---|---|
| `npm run typecheck` | 통과 |
| `npm run build` | 통과. 「오늘」은 따로 받는 조각(`TodayPage-*.js`, `today-*.css`) |
| `node --test tests/today.test.cjs` | 6개 통과 |
| `firstScreen` 6 · `preferences` 3 · `calendar-titles` 5 · `study-plan-empty` 3 · `shortcuts` 12 | 모두 통과 |
| `tests/study-blocks.test.cjs` | 14 통과, **1 실패 — 기존 결함.** 「a Main-Quiz-only lecture shows per-question numbers…」는 이 변경 전 `StudyOverview.tsx`로 돌려도 똑같이 실패한다 |
| `study-loading`·`study-mix-pick` (playwright) | **미실행.** 이 worktree에 playwright가 없다 |

화면 확인(가짜 응답, `web/tests/today.html`):

- 진행 중·새 블럭·다 끝남·카드 수 실패 네 경우의 줄·강조·빈 상태 글.
- 단추가 가는 곳: `/prequiz/…`, `/mainquiz/…`, `/study/mix?l=…`, `/study/jokbo-mix?e=…`, `/calendar?date=…&event=…`.
- 실제 앱 틀: `/` → `/today`, `/?date=…&event=…` → `/calendar?…`, 좌측 메뉴 「오늘」이 캘린더 위,
  설정에서 캘린더를 고르면 `/` → `/calendar`, 「오늘」 맨 아래에서 다시 바꾸면 저장값이 `today`.
- 휴대폰 폭(375): 가로 넘침 없음, 단추는 줄 아래 전체 폭, 끝난 줄은 한 줄.

확인하지 못한 것: 운영 데이터로 그린 화면(실제 계정의 카드 수·예습 진행), 실제 휴대폰, 다른 기기에서 풀던 족보 판 이어 풀기.
`state.json`에는 승인·검사를 기록하지 않았다. 사용자 발언은 설계 요청과 ① 결정이고 ②~⑥은 AI 추천안이다.

## 배포 대상 버전·순서·데이터 변경

- 대상: 이 PR의 병합 커밋. 웹만 바뀐다 — API 응답·DB 스키마·학습 기록·문항 변경 없음.
- 순서: master 병합 → GitHub 검사 → API(변경 없음) → Pages.
- 병합하면 모든 학생의 첫 화면이 「오늘」로 바뀐다.

## 배포 후 확인·롤백·필요한 사람 승인

- 확인: 운영 사이트 `/`가 `/today`로 가는지, 예습 강의 수가 캘린더 머리 「내일 예습」과 같은지,
  새 카드·복습 수가 강의 목록의 같은 강의 값과 같은지, `/calendar`와 옛 `/?date=…` 주소가 캘린더를 여는지.
- 롤백: 병합 커밋 `git revert` → 자동 배포. 남는 데이터 없음.
- 병합 전: 사용자가 화면과 ②~⑥(예습 범위·복습 묶기·족보 줄·설정 저장 위치·캘린더 머리 카드)을 본다.
