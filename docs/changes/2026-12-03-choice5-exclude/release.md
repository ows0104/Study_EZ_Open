# 주관식 5번 선지 — 검증

- `tsc -b --noEmit` 통과.
- `tests/root-choice-keys.html`(vite 로컬 고정물, 운영 DB·API 미사용)에 검사 3개 추가: 5지선다에서 5 → 5번 선지 선택·기록 없음,
  답 보기에 5번 선지 ID(`선택: E`), 답 본 뒤 5 → 제외. 고치기 전 코드에서는 첫 검사가 실패, 고친 뒤 ALL PASSED.
- `bank-interactions.test.cjs` 14/17. 실패 3개는 `bank-buffer`(예전 `BankSolve`, 「management actions wait for pending saves」)이고
  고치기 전 master에서도 같은 자리에서 실패한다. 이 변경과 무관.
- 미확인: 실제 Main-Quiz 화면(운영 데이터)에서의 손 조작.
