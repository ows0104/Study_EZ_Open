# 배포

- 서버: 관리자 읽기 응답 `GET …/generation`에 `materialsChanges` 추가. 표·쓰기 변화 없음.
- 웹: 강의 패널 복습 퀴즈의 색 든 「다시 만들기」 아래 「바뀐 자료: …」 한 줄과 title의 파일명, Main-Quiz 화면 큰 패널에도 한 줄.
- 되돌리기: 이 PR revert. 데이터 변화 없음.

## 검사 (2026-12-09, 로컬)

- `server/`: `-m tests make_stale` 통과(종류·네 모양·notesOnly). 전체 `-m tests` 184/186 — 실패 2개(test_root_map_tree·_v3)는 로컬 서버 venv에 pymupdf가 없어 import에서 멈춘 것(CI에는 있다).
- `web/`: `typecheck` 통과, `build` 통과, `tests/main-quiz-generation-button.test.cjs` 18/18.
- `tests/bridge/*.cjs` + `wait-for-api.test.mjs` 135/135(web/src 변경).
- 화면: 고정물 `web/tests/calendar-loading.html?share&made&stale`에서 줄이 항목 단위로 꺾여 보이는 것 확인.
- 이번 변경이 건드리지 않은 파일의 실패(검사 대상·의존 모두 변경 밖): web `tests/*.test.cjs` 중 playwright 미설치 21개,
  `import.meta`를 CJS로 읽는 4개(answer-readable·answerPoints·evidence-resolution·main-quiz-render),
  bank-links(`./MainQuizWatch` 의존성 목록), study-blocks 3개.
