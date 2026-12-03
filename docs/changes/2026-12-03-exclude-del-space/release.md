# 제외 Del · 하단 제외하기 · 기억 확인형 Space — 검증

- `tsc -b --noEmit` 통과.
- `tests/root-choice-keys.html`(vite 로컬 고정물, 운영 DB·API 미사용) ALL PASSED. 바꾸거나 더한 검사:
  5번 선지가 없을 때 5는 아무 일도 안 함, Del 제외(답 보기 전·후, 버튼에 포커스가 있을 때), 메뉴 단축키 표기 Del,
  하단 줄 첫 버튼 되돌리기·끝 버튼 제외하기와 누르면 제외, 답 뒤 하단 줄 버튼 여섯,
  기억 확인형에서 가려진 동안 번호 무시 → 첫 Space/Enter는 선지만 폄(기록 없음) → 다음 Space/Enter가 고른 선지로 답 보기.
- 회귀(같은 방식, 브라우저에서 직접 열어 확인): `root-solve-bar`·`choice-explanations`·`root-conflict-badge`·
  `root-prerequisite-tag`·`root-order` ALL PASSED.
- 하단 줄 폭 실측: 1280px에서 여섯 버튼이 190px씩 좌우 대칭, 375px에서 되돌리기·제외하기 58px, 평가 넷 51px, 모두 한 줄(높이 46px).
- 못 돌린 것: `bank-interactions.test.cjs`(이 worktree에 playwright 없음). 그 묶음의 Main-Quiz 고정물은 위에서 따로 열어 확인했고,
  예전 풀이 화면(`bank-buffer` 등) 고정물은 이 변경이 건드리지 않아 돌리지 않았다.
- 미확인: 실제 Main-Quiz 화면(운영 데이터)에서의 손 조작, 맥 자판(Del은 `fn+⌫`).
