# 배포 기록

- 웹만 바뀐다. 서버·DB 변경 없음. master 병합 → 자동 배포.
- 로컬 검사(2026-12-03): `npx tsc -b --noEmit` 통과, `node --test tests/jokbo-selection.test.cjs tests/jokbo-resume.test.cjs` 17/17.
  브라우저 고정 화면 새 `tests/jokbo-year-pick.html`, 기존 `jokbo-order.html`·`jokbo-undo.html`·`jokbo-notes.html` 모두 ALL PASSED.
- 미실행: `tests/jokbo-mix.test.cjs`(로컬에 playwright 없음 — CI에서 돈다). 로그인한 실제 화면 확인.
- 되돌리기: 이 PR의 병합 커밋을 revert. 데이터는 건드리지 않았다.
