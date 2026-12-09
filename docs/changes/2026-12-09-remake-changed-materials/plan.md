# Implementation Plan

1. `server/app/routes/root_generation.py` `materials()`에 종류별 비교 `materialsChanges`.
2. `server/tests/test_make_stale.py`에 종류·모양·notesOnly 확인 추가.
3. `web/src/bank/RootGenerationPanel.tsx`: compact 공개판 다시 만들기 아래 한 줄 + title, 큰 패널에 한 줄.
4. `web/tests/main-quiz-generation-button.test.cjs`에 표시 검사.
5. 검사: 서버 해당 검사·전체 server 검사, web typecheck·test·build, tests/bridge(web/src 변경).
6. Draft PR → ready → CI → merge(되돌릴 수 있는 코드 배포, 표 변경 없음) → 라이브 응답 확인.

복원: PR revert. 데이터 변화 없음. 승인: 사용자 12-09 작업 요청.
