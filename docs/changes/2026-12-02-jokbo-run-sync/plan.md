# 족보 이어풀기 폰↔웹(서버 저장) — 구현 계획

## 변경 범위·대상 파일·순서

1. `server/app/models/jokbo.py`(JokboRun, RLS)·`models/__init__.py`.
2. `server/app/routes/jokbo.py`: GET·PUT·DELETE `/api/jokbo/run`.
3. `server/tests/test_jokbo_run.py`, `server/tests/test_route_contract.py`.
4. `web/src/jokbo/resume.ts`: saveRun·dropRun·syncRun·flush, pagehide.
5. `JokboPage.tsx`·`JokboMix.tsx`·`bank/BankBatch.tsx`: 저장·지우기·읽기 교체.
6. `notices/GuidePage.tsx` 한 줄, `docs/deployment.md` 표 생성 줄, `create_table.py`.

## 검사 명령과 성공 조건

- server: `python -m tests jokbo_run`, `jokbo`, `route_contract`.
- web: typecheck·build·`node --test tests/jokbo-resume.test.cjs tests/jokbo-selection.test.cjs`.
- 로컬 격리 고정물로 두 브라우저 맥락(다른 저장소)에서: A에서 풀다 → B 목록 막대 「족보 이어풀기」 → 같은 문항.

## 위험·복원·승인할 범위

- 운영 DB 새 표 생성(사람 확인) → PR 병합(API → Pages). 롤백은 revert(표는 남아도 옛 코드 무관).
