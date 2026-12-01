# 족보 이어풀기·그림 만료 자동 갱신 — 구현 계획

## 변경 범위·대상 파일·순서

1. `web/src/jokbo/resume.ts`(저장·복원), `web/src/jokbo/figures.tsx`(그림 갱신).
2. `JokboPage.tsx`: JokboSolve initial/onProgress·Z 하한, 강의 하나 저장·복원·버튼.
3. `JokboMix.tsx`: 모아풀기 저장·복원·버튼, 다른 조합 이동.
4. `JokboBody.tsx`: 그림 주소·error. `WrongNotePage.tsx`: 그림 갱신 context.
5. `bank/StudyOverview.tsx`·`BankBatch.tsx`: 막대 「이어풀기」. `jokbo.css`·`overview.css`.
6. `notices/GuidePage.tsx` 한 줄.
7. 새 `web/tests/jokbo-resume.test.cjs`(복원 순수 함수).

## 검사 명령과 성공 조건

- `npm run typecheck`, `npm run build`(web).
- `node --test web/tests/jokbo-resume.test.cjs` 및 기존 jokbo 검사.
- 로컬 dev에서 모아풀기 몇 문항 → 새로고침 → 같은 위치, 강의 목록 막대 버튼, 끝 화면 뒤 버튼 사라짐.

## 위험·복원·승인할 범위

웹만. 되돌리기는 git revert. 승인 범위: 위 파일, 사용자 「네, 진행해」.
