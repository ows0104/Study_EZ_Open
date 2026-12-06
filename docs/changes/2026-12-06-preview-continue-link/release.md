# Release

- 승인: 2026-12-06 사용자 지시와 같은 날 선택(「읽기」가 내 대화를 연다).
- 검사: `npm --prefix web run typecheck`·`build` 통과. `tests/shared-preview-prompt.test.cjs` 2/2,
  `tests/calendar-loading.test.cjs`의 새 예습 대화 줄 검사 2/2 통과. 같은 파일의 옛 검사 3개는
  origin/master 판으로도 같은 이유(`/api/study-plan` 요청 등)로 실패해 이번 변경과 무관하다.
- 배포: 웹만. master 병합이 Pages 자동 배포다. 병합은 사용자 확인 후.

## 후속 (같은 날)
- 사용자: “공통대화 버튼을 빼줘.” 예습 대화 줄의 「공통 대화 ↗」 글자 링크를 뺐다. 줄에는 「↗ 읽기」 하나만 남고,
  원본 공통 대화는 「더 보기」의 공통 대화 칸에서 연다(확장 감시·share 기록은 그 칸이 그대로 한다).
- 검사: typecheck·build 통과, `calendar-loading`의 예습 대화 줄 검사 2/2.
