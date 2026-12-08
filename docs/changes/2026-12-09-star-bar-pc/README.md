# 복습 퀴즈 별표: PC는 아래 막대로, 첫 문제 뒤 사라짐 고침 (2026-12-09)

## Intent

사용자(12-09): 「모바일 버전 말고 pc 버전 (가로폭이 충분히 넓은 상태)에서 별표를 다시 아래쪽 되돌리기/난이도 선택 줄로 옮겨줘.
위치는 되돌리기와 again 사이로. 그리고 … 새로고침해서 처음 들어가면 딱 한문제만 별표가 보이고 그 뒤에는 버튼이 사라지는데 이 현상도 좀 해결해줘」

## 원인 (사라짐)

`RootSolve`는 `task.starred`가 없으면 옛 서버로 보고 별표 단추를 그리지 않는다. 첫 문제는 서버가 회차를 직접 그려 `starred`가 있지만,
그 뒤 문제는 미리 받은 문항(`/prepare` 프레임)으로 바로 그린다(`rootPredict.moveAhead`). 여기서 과제를 새로 만들며 `starred`를 빠뜨렸다.
서버 프레임에는 값이 있다. 그래서 새로고침 직후 첫 문제만 별표가 보였다.

## 변경

- `web/src/bank/rootPredict.ts`: 미리 받은 다음 문항의 `starred`를 옮긴다.
- `web/src/bank/RootSolve.tsx`: 화면 폭 900px 이상이면 별표 단추를 아래 막대의 되돌리기 바로 다음(답 전에는 답 보기, 답 뒤에는 Again 앞)에,
  그보다 좁으면 지금처럼 문제 카드 오른쪽 위(`2026-12-08-star-in-card`)에 둔다. 단추는 한 자리에만 그린다. 동작·단축키·보이는 조건은 그대로.
- `web/src/bank/main-quiz.css`: 막대 안 별표 모양(되돌리기 틀, 켜지면 노란 별·테두리) 복원.
- `web/src/notices/GuidePage.tsx`: 별표 자리 안내 한 줄.
- `web/tests/root-star.tsx`: 폭에 따라 자리 검사, 답 화면 넓은 막대 순서(되돌리기·별표·Again), 미리 받은 문항으로 넘어가도 별표가 보이는지.

서버·DB 변경 없음.

## Test

- `tsc -b --noEmit` 통과.
- 고정물(브라우저): `tests/root-star.html` ALL PASSED(1400px·375px), `root-solve-bar`·`root-choice-keys`·`root-star-mix`·`root-prerequisite-tag` ALL PASSED(1400px).
- 참고: `root-star`는 새 origin에서 처음 열 때(단축키 보관본이 없을 때) 「`를 삼킨다」가 한 번 떨어질 수 있다. master에서도 같다(이번 변경과 무관).
