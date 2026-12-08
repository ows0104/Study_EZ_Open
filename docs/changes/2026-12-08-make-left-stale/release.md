# 배포

- 서버: 읽기 응답에 값 셋 추가(`materialsReady`·`materialsChanged`). 표 변경 없음.
- 웹: 강의 패널 관리자 단추 위치·모양, 복습 퀴즈 다시 만들기.
- 검사: `server/tests/test_make_stale.py`(격리 sqlite), `web/tests/main-quiz-generation-button.test.cjs`, typecheck·build,
  고정물 `web/tests/calendar-loading.html?share&made&stale`로 화면 확인.
- 되돌리기: 이 PR revert. 데이터 변화 없음.
