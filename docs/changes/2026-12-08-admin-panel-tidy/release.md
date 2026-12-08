# 강의 패널 관리자 정리 — 배포 준비

## 코드 리뷰·검증 결과
- `npm --prefix web run typecheck`·`build` 통과. `node --test tests/bridge/*.cjs web/tests/wait-for-api.test.mjs` 131/131 통과.
- `web/tests/main-quiz-generation-button.test.cjs` 13/13 통과 — v6·학생 공개 기본, 체크 박스는 「족보 빼고」 하나, 승인 안내 없음, 게시된 강의 잠금, 새로 출제 v6.
- 가짜 API 고정물(web/tests/calendar-loading.html)로 확인: 관리자 — 맨 위 접힌 「관리자」에 만들기 셋, 덱 글자 없음, 「더 보기」 → 「강의 정보」에 강의 화면 링크.
  학생(`?student`) — 관리자 묶음 없음, 「강의 정보」 있음, 덱 없음.
- `web/tests/calendar-loading.test.cjs` 기대값을 새 자리로 고쳤다. Playwright가 로컬에 없어 돌리지 못했다(CI에도 없음).
- `web/tests/bank-links.test.cjs`는 이 변경 전부터 BankPanel의 MainQuizWatch 의존으로 깨져 있다(CI 밖).

## 배포 대상 버전·순서·데이터 변경
웹만(Pages). 서버·DB 변경 없음. #369 병합 뒤 병합한다. master 병합이 검사 → 배포를 자동으로 돈다.

## 배포 후 확인·롤백
강의 패널 맨 위 「관리자」에 만들기 셋이 있는지, 복습 퀴즈 만들기에 체크 박스가 「족보 빼고」 하나인지, 덱 받기가 없는지,
학생 계정 「더 보기」에 「강의 정보」가 있는지 본다. 롤백은 git revert.
