# 족보 이어풀기 폰↔웹(서버 저장) — 배포 준비

## 코드 리뷰·검증 결과

- server(임시 SQLite·저장소): `python -m tests jokbo`(test_jokbo·새 test_jokbo_run), `route_contract`(새 경로 3) 통과.
  test_jokbo_run: 없음 → 저장 → 읽기, 덮어쓰기(나중 것), 자리별 분리, 남의 판 읽기·지우기 불가, 자리 형식 6종·판 모양 6종·크기 2종 422, 거절된 쓰기 안 남음, 지우기(없어도 성공), 로그인 없으면 거절.
- web: typecheck·build, `node --test tests/jokbo-resume.test.cjs tests/jokbo-selection.test.cjs`(동기화 5개 추가).
- 실제 앱 두 기기 흉내(같은 계정, 브라우저 저장소가 다른 두 주소 127.0.0.1·localhost, 격리 고정물 서버):
  - #303 때 한쪽 브라우저에만 있던 판(2/8)이 첫 목록 읽기에서 서버로 올라감.
  - 다른 쪽 목록 막대 「족보 이어풀기 2 / 8」 → 같은 조합 2/8로 이어 풀기 → 4/8.
  - 처음 쪽 목록 막대 4/8 → 이어서 끝까지 → 끝 화면 「8문항」, 로컬·서버 판 지움.
  - 다른 쪽 목록을 다시 열면 막대 사라짐(묵은 synced 사본 정리). 콘솔 오류 없음.
- 남은 위험: 두 기기에서 같은 판을 동시에 풀면 나중 저장이 남는다. 새로고침 전 답의 Z 답 취소 제한(#303)은 그대로.

## 배포 대상 버전·순서·데이터 변경

1. **러너 PC(운영 .env)에서 운영 DB에 `jokbo_run` 표 생성**:
   `cd server` → `.venv\Scripts\python.exe ../docs/changes/2026-12-02-jokbo-run-sync/create_table.py <운영 .env 경로>`
   → 출력 `jokbo_run: 새로 만듦 · RLS 켜짐` 확인.
2. PR 필수 검사 통과 → master 병합(API 자동 배포 → Pages).
- 데이터 변경: 새 표 하나. 기존 표·행은 바뀌지 않는다.

## 배포 후 확인·롤백·필요한 사람 승인

- 확인: 운영 `/api/health` SHA, 폰에서 족보 모아풀기 몇 문항 → PC 강의 목록 「족보 이어풀기」가 같은 번호.
- 롤백: PR revert(표는 남아도 옛 코드 무관, 웹은 브라우저 판으로 돌아감).
- 사람 승인: 운영 표 생성(러너 PC), master 병합.
