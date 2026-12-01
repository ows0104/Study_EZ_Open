# 이전 문제 잔상 — 검증

- `tsc -b --noEmit` 통과. `node --test tests/root-order.test.cjs` 4/4 통과.
- `tests/root-order.html`(vite 5219, 운영 DB·API 미사용)에 검사 2개 추가: 순서 맞추기를 편 문항 → 다음 문항에서
  카드 안 발문이 하나, 앞 발문 글이 없음. 고치기 전 코드에서는 실패(발문 둘: 「폭스바이러스의 복제주기 단계는?」 / 「다음 문항의 발문」),
  고친 뒤 ALL PASSED.
- `root-choice-keys.html`·`root-photo-quiz.html` ALL PASSED.
- 미실행: `root-solve-bar.html`(requestAnimationFrame을 기다리는 검사라 숨은 미리보기 창에서는 끝나지 않았다. 이 변경과 무관).
- 미확인: 실제 Main-Quiz 화면(운영 데이터)에서의 손 조작.
