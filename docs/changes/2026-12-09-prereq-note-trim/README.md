# Main-Quiz 「선행 문항」 설명 문장 제거 (2026-12-09)

## Intent

사용자(12-09): 「퀴즈에서 선행 문항에 설명 붙는 것 좀 제거해줘 … 머지 배포까지」

## 변경

- `web/src/bank/RootSolve.tsx`: 선행 문항으로 들어온 과제의 표시에서 태그 뒤 설명 문장을 지우고 「선행 문항」 태그만 남긴다. 보이는 조건은 그대로.
- `web/tests/root-prerequisite-tag.tsx`: 표시가 태그 하나뿐인지 검사.

서버·DB 변경 없음.

## Test

- `tsc -b --noEmit`, 고정물 `tests/root-prerequisite-tag.html`.
