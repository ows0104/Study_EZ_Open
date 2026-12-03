# 족보 내 메모·별표·별표만 모아풀기 (+ #306 이어풀기 서버 저장) — 배포 준비

## 검사 결과

- server(임시 SQLite·저장소, `PYTHONPATH=..`): `python -m tests jokbo`(test_jokbo·test_jokbo_run·새 test_jokbo_note) 통과,
  `route_contract`(새 경로 3: `GET /api/jokbo/notes`, `PUT …/memo`, `PUT …/star`) 통과, `usage` 3개 통과.
  test_jokbo_note: 별표 붙이기·다시 붙여도 처음 시각·떼면 줄 없음, 메모 공백 떼기·별표와 서로 안 건드림·둘 다 비면 줄 없음,
  2000자 상한·없는 문항/칸 404, 읽기(전부·한 칸·별표만), 답 Z 취소로 jokbo_mark 줄이 지워져도 남음,
  오답노트 줄에 memo·starred, 남의 것 안 보임·못 건드림, 이어풀기 자리 `starred`, 로그인 없으면 거절.
- web: `tsc -b --noEmit` 통과, `node --test tests/jokbo-resume.test.cjs tests/jokbo-selection.test.cjs` 16개 통과.
  `tests/jokbo-mix.test.cjs`는 이 PC에 playwright가 없어 돌리지 못했다(미실행).
- 브라우저 고정물(가짜 API, `web/tests/*.html`): 새 `jokbo-notes.html` 29항목 ALL PASSED —
  `` ` ``·`~`(숫자 1 왼쪽 키)로 별표 켜기·끄기(답 전·후), 메모 상자는 답 뒤에만, 메모 입력 중 `` ` ``·숫자는 별표·평가로 안 감,
  Ctrl+Enter 저장, Z로 돌아가면 별표·메모 그대로, 시작 화면 「별표만」, 별표 모아풀기는 강의를 넘어 별표 문항만·회독 안 셈, 별표 없을 때 안내.
  기존 `jokbo-undo.html`·`jokbo-order.html`도 ALL PASSED.
- `scripts/map_numbers.py --check` 정상.
- 확인하지 못한 것: 실제 서버에 붙인 화면(운영 표가 없어 로컬 고정물로만 봄), 오답노트 화면과 강의 목록 막대의 새 단추는 타입 검사만 거쳤다.

## 데이터 변경·배포 순서

1. **운영 DB에 새 표 둘 생성**(사람 승인 필요 — 「사람에게 묻는 것」의 스키마 변경):
   `cd server` → `.venv\Scripts\python.exe ../docs/changes/2026-12-03-jokbo-memo-star/create_table.py <운영 .env 경로>`
   → `jokbo_run: 새로 만듦 · RLS 켜짐`, `jokbo_note: 새로 만듦 · RLS 켜짐` 확인. 기존 표·행은 바뀌지 않는다.
2. PR Ready → 필수 검사 통과 → master 병합(API 자동 배포 → Pages). #306도 이 병합에 들어 있어 함께 닫힌다.

표 없이 배포하면 메모·별표·이어풀기 서버 저장과 **오답노트 읽기**가 실패한다. 그래서 1번이 먼저다.

## 배포 후 확인·롤백

- 확인: 운영 `/api/health` revision, 족보 한 문제에서 `` ` `` → 새로고침 뒤 별표 유지, 메모 저장 → 오답노트에서 보임,
  강의 목록 막대 「별표 모아풀기」, 폰에서 풀던 판이 PC 「이어풀기」에 보임.
- 롤백: PR revert. 새 표 둘은 남아도 옛 코드와 무관하다(읽지 않는다). 웹 이어풀기는 브라우저 판으로 돌아간다.

## 실행 기록

- 2026-12-03 운영 표 생성(사용자 「네, 진행해」 — 「운영 DB에 표 둘을 만들고 병합까지 진행할까요?」에 대한 답):
  `jokbo_run: 새로 만듦 · RLS 켜짐`, `jokbo_note: 새로 만듦 · RLS 켜짐`.

## 후속: 별표 키 Q·단추 자리 (2026-12-03, 사용자 「별표를 q로 해주고 space, 다음 버튼 왼쪽에 배치해줘」)

- 단축키 `` ` ``·`~` → `Q`(한글 입력 상태의 `ㅂ`, `KeyQ`도). 메모 입력 중에는 무시(그대로).
- 별표 단추를 문항 머리줄에서 아래 독으로: 답 보기 전에는 「답 보기」 왼쪽, 답을 본 뒤에는 「다음」 바로 왼쪽. 오답노트 카드의 별표는 그대로.
- 검사: web typecheck·build, tests/jokbo-notes.html 33항목 통과(독 자리·Q·ㅂ·` 무시 확인 추가). 웹만, 서버·DB 변경 없음.

## 후속: 답 화면 담기·빼기 두 단추 (2026-12-03, 사용자 「오답노트에서 빼기 단축키를 가장 오른쪽에」→「맞았을때도 오답노트 넣기를 만들자… 담기, 빼기로 해서 정오에 따라 기본 선택되도록」)

- 답 화면 독: 별표 · 「오답노트에 담기」 · 「오답노트에서 빼기」(가장 오른쪽). 누르면 그대로 쓰고 다음 문제로.
- Enter·Space(`jokbo.next`)는 틀리면 담기, 맞으면 빼기, 채점 못 한 문제는 지금 상태 그대로. 맞힌 문제도 담을 수 있다(high).
- 맞혔는데 전부터 오답노트에 있던 문제는 Enter로 빠진다(이전에는 맞히면 표시를 건드리지 않았다).
- 단축키: `jokbo.keep` = 담고 다음, 새 `jokbo.drop` = 빼고 다음(둘 다 기본 키 없음). z는 넘기기 전 표시로 되돌린다.
- 검사: web typecheck·build, shortcuts 11, tests/jokbo-undo.html 35·jokbo-notes.html 34항목 통과. jokbo-mix Playwright는 로컬에 playwright가 없어 CI에 맡김.
