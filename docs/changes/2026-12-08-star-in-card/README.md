# 복습 퀴즈 별표 단추를 문제 카드 안으로

## 의도

사용자(2026-12-08, 복습 퀴즈 풀이 화면 캡처와 함께): 「별표 위치를 바꿔줘. 문제 박스 안 오른쪽 위에, 중요도 아래쯤에 있으면 될듯.」

## 범위

- `web/src/bank/RootSolve.tsx`: 별표 단추(`2026-12-08-mq-star`)를 아래 막대(되돌리기와 답 보기 사이)에서 빼고 문제 카드(`.mq-card`)의 맨 앞에 둔다.
  동작·단축키(`review.star`)·보이는 조건(옛 서버·내 문제에는 없음)은 그대로.
- `web/src/bank/main-quiz.css`: 카드 오른쪽 위에 겹쳐 놓는 작은 알약(바로 위 줄의 「내 중요도」와 같은 오른쪽 선).
  별표가 있는 카드는 윗 여백을 52px(폰 46px)로 늘려 가운데 정렬한 발문과 겹치지 않는다.
- `web/src/notices/GuidePage.tsx`: 이용방법의 별표 위치 문장.
- `web/tests/root-star.tsx`: 위치 검사를 「카드 안 맨 앞, 막대에는 없음」으로.

하지 않는 것: 족보 풀이 화면의 별표(그대로 아래 막대), 오답노트 카드의 별표. 서버·DB 변경 없음.

## 검사

- `tsc -b --noEmit` 통과.
- 고정물(브라우저): `tests/root-star.html` ALL PASSED(데스크톱·375px 폰 폭), `root-solve-bar`·`root-choice-keys` ALL PASSED.
