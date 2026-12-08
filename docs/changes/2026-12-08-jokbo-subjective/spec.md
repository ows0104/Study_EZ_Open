# 족보 주관식 문항 표시 — 설계

## 요구사항과 수용 기준

- `JokboBody`: `choices`가 비고 `answerStatus === "missing"`이면 주관식. 답을 펴면(또는 판정이 ungraded면) 판정 글 「주관식」,
  `answerText`가 있으면 「답안지 답 <answerText>」. 그 밖의 문항은 기존 규칙 그대로.
- `convert_item`: 선지가 없고 전원 정답이 아니면 원본 `answerText`(앞뒤 공백 제거)를 `answerText`로 싣는다. 그 경우 「범위 밖」 메모·problems 줄을 만들지 않는다.
  선지가 있는데 답이 글뿐인 문항은 예전처럼 메모를 남긴다.
- 해설 작업 묶음(`keep`)에도 `answerText`를 넣는다.

## 책임·입출력 계약·오류 상태

- jokbo-solve/1 문항에 선택 칸 `answerText: string`을 더한다. 있으면 비지 않은 글이고, 선지 0개·`answerStatus = "missing"`일 때만 허용한다. 어기면 `JokboSolveError`.
- 채점(`selection.grade`)·풀이 기록·`ungraded` 판정은 바꾸지 않는다.

## 호환성과 데이터 보존

- 새 칸은 선택이라 지금 운영에 있는 강의 문서는 그대로 통과하고, 새 화면에서도 「주관식」으로 보인다(`answerText`만 없음).
- 옛 서버 계약은 모르는 칸을 막지 않으므로 업로드 순서에 제약이 없다.
- 문항 ID·풀이 기록·메모·별표는 건드리지 않는다.
