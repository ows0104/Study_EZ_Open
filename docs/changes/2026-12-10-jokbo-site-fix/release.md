# 풀이용 족보 문항 사이트 교정 — 배포 준비

## 검사 결과

- contracts·runner(anaconda): `pytest tests/contracts/test_jokbo_site_fix.py tests/contracts/test_jokbo_solve_contract.py
  tests/runner/test_jokbo_solve.py tests/runner/test_jokbo_solve_auto.py` 47개 통과.
- server(임시 SQLite·저장소, `PYTHONPATH=..`): `python -m tests jokbo` 4개 파일 통과(새 `test_jokbo_fix` 포함),
  `route_contract`(새 경로 2: `PUT`·`DELETE /api/admin/jokbo/events/{event_id}/items/{item_id}/fix`) 통과, `cohort_isolation` 통과.
  test_jokbo_fix: 학생 403, 사유 없음·바뀐 것 없음·선지 밖 답 422, 없는 문항 404, 답만 고침(바꾼 칸만 저장·원래 답 남김·의심 풀림),
  학생 문서·오답노트에 반영, 발문·선지·해설 고침 + 그 문항 기록만 지움(메모 남음), 선지별 해설 수 불일치 422,
  전원 정답·답 없음, 족보 재업로드 뒤에도 유지, 안 맞게 된 교정은 원문, 되돌리기.
- web: `tsc -b --noEmit` 통과. 브라우저 고정물(가짜 API) `tests/jokbo-fix.html` 16항목 ALL PASS, `?student=1`(학생에게 단추 없음) ALL PASS,
  기존 `tests/jokbo-subjective.html` ALL PASS.
- 확인하지 못한 것: 실제 서버에 붙인 화면(운영 표가 없어 고정물로만 봄), 모아풀기·오답노트 화면에서의 폼(타입 검사만),
  `server/tests` 전체와 `web` 나머지 고정물은 돌리지 않았다(CI가 돈다).

## 데이터 변경·배포 순서

1. **운영 DB에 새 표 하나 생성**(사람 승인 필요 — 「사람에게 묻는 것」의 스키마 변경):
   `cd server` → `.venv\Scripts\python.exe ../docs/changes/2026-12-10-jokbo-site-fix/create_table.py <운영 .env 경로>`
   → `jokbo_item_fix: 새로 만듦 · RLS 켜짐` 확인. 기존 표·행은 바뀌지 않는다.
2. PR Ready → 필수 검사 통과 → master 병합(API 자동 배포 → Pages).

표 없이 배포하면 **족보 문서 읽기와 오답노트**가 실패한다(문서를 내려줄 때 교정 표를 읽는다). 그래서 1번이 먼저다.

## 배포 후 확인·롤백

- 확인: 운영 `/api/health` revision, 관리자 계정으로 의학연구 1 실험역학연구 족보 2022년 14번에서 「문항 수정」 → 답 2·사유 저장 →
  학생 화면에서 정답 2·「교정: …(원래 답안지 답 5)」.
- 롤백: PR revert. 새 표는 남아도 옛 코드와 무관하다(읽지 않는다) — 교정은 안 보이고 족보 원문이 나간다.
  지운 풀이 기록은 돌아오지 않는다.

## 실행 기록

(아직 없음)
