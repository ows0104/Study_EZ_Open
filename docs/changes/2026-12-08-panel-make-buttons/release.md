# 강의 패널 만들기 단추 — 배포 준비

## 코드 리뷰·검증 결과
- `npm --prefix web run typecheck`·`build`, `node --test tests/bridge/*.cjs web/tests/wait-for-api.test.mjs`,
  `web/tests/settings-menu.test.cjs`·`main-quiz-generation-button.test.cjs` 통과(결과는 PR 본문).
- 가짜 API 고정물(web/tests/calendar-loading.html): 관리자 — 세 줄에 점선 만들기, 관리자 접힘 없음, 강의 정보가 더 보기 밖.
  사정 한 줄이 길어도 단계 이름이 눌리지 않음(contain: inline-size). 학생(`?student`) — 만들기 없음, 예습 대화 도구 없음, 강의 정보 더 보기 밖.
- `calendar-loading.test.cjs` 기대값을 고쳤다. Playwright가 로컬에 없어 돌리지 못했다(CI에도 없음).

## 배포 대상 버전·순서·데이터 변경
웹만(Pages). 서버·DB 변경 없음. master 병합이 검사 → 배포를 자동으로 돈다.

## 배포 후 확인·롤백
관리자 계정으로 강의 패널의 세 줄에 만들기가 있는지, 학생 계정 더 보기에 예습 대화 도구가 없는지, 강의 정보가 더 보기 밖인지 본다. 롤백은 git revert.
