# 족보 주관식 문항 표시 — 구현 계획

## 변경 범위·대상 파일·순서

1. `studyez_contracts/jokbo/solve.py` — `answerText` 검사, 머리글 설명.
2. `runner/jokbo_solve.py` — `convert_item`이 `answerText`를 싣는다, `keep`에 추가.
3. `web/src/types/jokbo.ts`(`answerText?`), `web/src/jokbo/JokboBody.tsx`(「주관식」 판정 글·답안지 답).
4. 검사: `tests/contracts/test_jokbo_solve_contract.py`, `tests/runner/test_jokbo_solve.py`, 새 `web/tests/jokbo-subjective.html`·`.tsx`.

## 검사 명령과 성공 조건

- regression: `python -m pytest tests/runner tests/contracts -k jokbo -q` 통과.
- server: `server/`에서 `PYTHONPATH=.. .venv/Scripts/python.exe -m tests jokbo` 전부 통과.
- web: `npm --prefix web run typecheck`, 브라우저 고정물 `web/tests/jokbo-subjective.html` ALL PASS.
- 실데이터 건조 실행: 생식성장발달 원본으로 `convert_item` → 계약 통과, 빌드된 주관식 13개 중 10개에 답 글.

## 위험·복원·승인할 범위

- 웹·변환기·계약만. DB 변경 없음. 복원은 병합 커밋 revert.
- master 병합은 웹·API 자동 배포(되돌릴 수 있음). 두 과목 강의 문서 다시 업로드는 운영 데이터라 따로 확인받는다.
