# 족보 담기 1 · 빼기 2 — 검증

- `npm run typecheck` 통과. `node --test tests/shortcuts.test.cjs` 12/12(기본 키 겹침 없음, 뒷면 1→담기·2→빼기, 앞면 1→1번 고르기).
- vite 로컬 고정물(가짜 fetch, 운영 DB·API 미사용) ALL PASSED: `jokbo-undo`(두 단추 키 표시 1·2, 2로 빼고 다음, 1로 맞은 문제 담기),
  `jokbo-notes`, `jokbo-order`.
- 못 돌린 것: playwright `jokbo-mix.test.cjs`(CI에서 돈다), 로그인한 운영 화면 손 조작.
- 배포: 웹만. master 병합 → Pages 자동 배포. 롤백은 이 PR revert.
