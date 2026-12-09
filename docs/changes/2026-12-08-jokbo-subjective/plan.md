# 족보 주관식 문항 표시 — 구현 계획

## 변경 범위·대상 파일·순서

1. `studyez_contracts/jokbo/solve.py` — `answerText` 검사, 머리글 설명.
2. `runner/jokbo_solve.py` — `convert_item`이 `answerText`를 싣는다, `keep`에 추가.
3. `web/src/types/jokbo.ts`(`answerText?`), `web/src/jokbo/JokboBody.tsx`(「주관식」 판정 글·답안지 답), `web/src/jokbo/jokbo.css`(여러 줄 답).
4. `quizgen/jokbo.py` — 정답표 글 답 읽기·붙이기, `answer_many`. `runner/jokbo_pdf.py` — 글 답 쪽 머리.
5. 검사: `tests/contracts/test_jokbo_solve_contract.py`, `tests/runner/test_jokbo_solve.py`, 새 `tests/quizgen/test_jokbo_text_answers.py`,
   새 `web/tests/jokbo-subjective.html`·`.tsx`.
6. git 밖 데이터: `runs/_materials/의학연구 1/jokbo-solve/source-manual/mr-LB.json`·`extra.json`에 답 글, 의학연구 1 다시 자르기 → 원천 → `research-1` 빌드.

## 검사 명령과 성공 조건

- regression: `python -m pytest tests/runner tests/contracts tests/quizgen -k jokbo -q` 통과.
- server: `server/`에서 `PYTHONPATH=.. .venv/Scripts/python.exe -m tests jokbo` 전부 통과.
- web: `npm --prefix web run typecheck`, 브라우저 고정물 `web/tests/jokbo-subjective.html` ALL PASS.
- 다른 과목 회귀: 생식성장발달 1·미생물학·병리학·약리학·기생충학(실습 포함)을 옛·새 절단기로 잘라 문항 목록·객관식 답·다른 칸이 같고 선지 없는 문항 답만 늘어야 한다.
- 의학연구 1: 새 판의 주관식 36개 모두 `answerText`, 원천·강의 문서 id 그대로, 강의 문서 계약 통과.

## 위험·복원·승인할 범위

- DB 변경 없음. 복원은 병합 커밋 revert, git 밖 데이터는 백업(세션 scratchpad)과 앞 절단 판 261208-1445가 남아 있다.
- master 병합은 웹·API 자동 배포(되돌릴 수 있음). 두 과목 강의 문서 다시 업로드는 운영 데이터라 따로 확인받는다.
