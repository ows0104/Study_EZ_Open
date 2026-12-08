# 필기 파일명 제목 속 `_`에서 교수를 놓치는 버그

## Intent

복습 대화 프롬프트에 「올해 담당 교수: 교수 미상」이 떴다(사용자 2026-12-08).
파일: `[261207_02] 연구설계-1_사례군연구, 단면연구, 생태학적연구(이동욱)_이해인v1.pdf`.

## 원인

올해 필기 파일명에서 교수를 읽는 두 곳이 **첫 번째** `_`에서 잘라 그 앞을 강의 제목으로 봤다.
강의 제목 안에 `_`가 있으면 제목이 `연구설계-1`로 끊겨 `(이동욱)`을 못 본다.

- `web/src/lecture/reviewProfessor.ts` `professorsFromNotesFilename` → 복습 대화 「교수 미상」
- `web/src/bank/prompt.ts` `professorInformation` → Quiz Bank 「미확인」(올해 교수 기출 우선이 꺼짐)

## 고침

앞의 `[runId]`를 뗀 뒤 **마지막** `_`(필기자 꼬리)만 떼고 나머지를 제목으로 읽는다. `_`가 없으면 전체를 제목으로 본다.
필기자 꼬리 안의 괄호(`_김필기(허기영)`)는 여전히 교수로 읽지 않는다.

## 검사

- `node --test web/tests/review-professor.test.cjs web/tests/bank-prompt-current.test.cjs` 12/12 통과(이 파일명 회귀 포함)
- `npm run typecheck` 통과, `node --test tests/bridge/*.cjs` 132/132 통과
- 그 밖의 web/tests 실패는 이 변경과 무관: playwright 미설치 28개, `preview-actions` 2개는 변경 전에도 같은 실패

이미 만들어진 은행·문항·기록은 건드리지 않는다. 프롬프트는 다음에 복사·생성할 때부터 바뀐다.
