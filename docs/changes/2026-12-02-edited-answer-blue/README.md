# 내가 고친 정답의 파란 표시·강조

- Intent: 사용자 2026-12-02 「내가 정답을 수정하면 파란색이 안돼. 그리고 강조표시도 안되는듯. 고쳐줘.」
- 원인: 서버는 고친 답의 채점 단위(answer_units)를 비운다(`bank_personal.apply_edit`). 화면의 파란 표시는
  채점 단위에서 나오므로 고친 답은 검은 글자로만 보였다. `**강조**`는 굵게만 되는데 정답 줄이 이미 굵어서 차이가 안 보였다.
- 변경(웹 표시만): `AnswerBody` 정답 줄에서, 내 수정본·내 문제이고 채점 단위가 없으면
  `**강조**`가 있을 때는 그 부분만, 없을 때는 답 전체를 파란 정답(`bank-answer-point`)으로 그린다.
  공용 답, 발문만 고친 문항, 서버·DB·채점은 그대로다.
- 검사: `node --test tests/answer-readable.test.cjs tests/answerPoints.test.cjs` 48개 통과.
