# 관리 화면 가볍게 — 이용현황 첫 화면 (2026-12-06)

사용자 요청(2026-12-05 KST): 「사이트에서 관리 화면이 지금 뭔가 너무 무거워… 쓸데없는 기능은 좀 정리해줘.
내가 가장 많이 쓰는 기능은 이용현황을 보는거야. 이거 말고는 거의 안 써. 근데 이용현황도 뭔가 직관적으로 잘 안 보여.」

같은 대화에서 고른 것: 지울 탭은 **퀴즈 · 카드 검토 · Quiz Bank 신고 · Main 문항 검토**. 이용현황은
「사람들이 어떤 행동을 많이 했는지를 보고 싶어」.

## 원인 (운영 Cloud Run 로그, 최근 3주)

| 경로 | 평균 | 최대 | 크기 |
|---|---|---|---|
| `GET /api/admin/overview` | 5.1초 | 9.8초 | 855KB |
| `GET /api/admin/usage?window=block` | 7.1초 | 8.7초 | 41KB |
| `GET /api/admin/bank-feedback` | 14.2초 | 31.9초 | 278KB |

겉틀(`AdminPage`)이 overview를 다 읽기 전에는 어느 탭도 그리지 않았다. 이용 탭은 overview를 쓰지 않는데도 그 뒤에
줄을 서서, 이용현황을 보려면 5초 + 7초를 기다렸다. 같이 일감 판·계정·검토 숫자 둘도 읽었다.

## 바꾼 것

- `web/src/admin/AdminPage.tsx`: 탭은 이용(첫 화면) · 계정 · 강의 · 피드백함. 겉틀이 읽는 것은 계정 목록 하나
  (승인 대기 숫자). overview는 강의 탭을 열 때만 읽는다. 지운 탭과 옛 주소(`/admin/usage` 등)는 `/admin`으로 보낸다.
- 지운 화면: `QuizTab` · `RunnerBoard` · `LectureCell` · `CardReviewTab` · `BankReportTab`, Main 문항 검토 경로
  (`/admin/bank-cards`)와 강의 패널의 「기존 문항 검토·수정 →」 링크. `BankCardReview.tsx` 파일은 남는다 —
  Main-Quiz 풀이 화면의 공통 문항 수정(`CommonQuestionDialog`)이 그 안의 `QuestionEditor`를 쓴다.
- `web/src/admin/UsageTab.tsx`: 위에 **많이 한 행동** 순위(행동마다 막대 하나, 합계·단위·한 사람 수. 누르면 누가
  했는지), 아래에 **사람별**(가장 많이 한 행동 셋, 누르면 그 사람의 전부와 전체 기간 강의별 내역). 횟수 순/사람 수
  순, 「관리자 빼고 보기」. 설명문은 「숫자 읽는 법」으로 접었다. 행동 목록은 여전히 서버 카탈로그에서만 온다.
- `server/app/routes/usage.py`: root_event를 줄째(`payload`·`result` 포함)로 읽던 것을 DB에서 갈래별로 세게 했다.
  `payload`를 봐야 하는 reveal만 그 칸 하나를 받는다. 응답 모양은 그대로다.

## 없어진 기능 (서버 경로는 그대로 있다)

- 일감 판: 대기 줄 순서 바꾸기, 일감 취소, **러너가 물어 놓은 전략 고르기**(`/prequiz-jobs/{id}/choose`).
  전략을 묻도록 표시해 둔 편은 웹에서 답할 곳이 없어졌다.
- 걸린 카드 고치기·빼기(`/admin/cards`), Quiz Bank 신고 처리, 강의별 옛 Quiz Bank 문항 검토.
- 겉틀의 「러너가 안 붙어 있습니다」 경고와 강의 탭 이름 옆 남은 일 숫자.

## 검사

- `npm --prefix web run typecheck`, `npx vite build` 통과. `node --test tests/adminPolling.test.cjs tests/preferences.test.cjs` 6/6.
- `server`: `python -m tests usage` 3개 파일 통과(`test_usage`·`test_root_usage`·`test_usage_actions`).
- 고정물 `web/tests/admin-usage.html`(가짜 데이터): 첫 화면 요청이 `/api/admin/usage`·`/api/admin/users` 둘뿐이고,
  `/api/admin/overview`는 강의 탭을 누를 때만 나간다. 행동·사람 펼치기 확인.
- **재지 못한 것**: 서버 고침이 7초를 실제로 얼마나 줄이는지. 운영 데이터 크기에서만 드러난다 — 배포 뒤 같은 로그
  질의로 `/api/admin/usage` 지연을 다시 본다.

## 되돌리기

git revert 후 master 자동 배포(API·웹). DB 변경 없음.

## 후속 (2026-12-06, 같은 날)

사용자: 「열어 봤어. 응답 시간 다시 재 줘. 그리고 이용에서 맨 위의 막대그래프는 필요없을듯.」

- **다시 잰 값**(배포 뒤 운영 로그): `/api/admin/usage?window=block` 6.7초 · 3.0초 · 7.3초(세 번, 마지막은
  overview 5.4초와 겹침). 첫 화면 요청은 usage와 users(0.05초) 둘뿐으로 줄었지만, **root_event 집계를 가볍게 한
  서버 고침은 7초를 줄이지 못했다** — 느린 곳이 거기가 아니었다.
- `server/app/routes/usage.py`: 구간별 소요 시간을 로그 한 줄로 남긴다(`usage timing window=… total=… counts=…
  root=… saves=… files=… bank=… opens=… last=… rows=…`). 그 크기의 자료가 운영에만 있어 로컬에서 잴 수 없다.
  원인을 고치면 이 로그도 걷는다. 응답 모양 그대로.
- `web/src/admin/UsageTab.tsx`: 맨 위 「많이 한 행동」 순위 막대 구역(순서 고르기·안 한 행동 접기 포함)을 걷었다.
  남은 것은 기간 · 「관리자 빼고 보기」 · 사람별 표(많이 한 행동 셋, 펼치면 전부와 강의별 내역) · 「숫자 읽는 법」.
- 검사: 웹 typecheck, 서버 `python -m tests usage` 3개 파일, 고정물 `web/tests/admin-usage.html`.

## 후속 2 — 7초의 원인 (2026-12-06)

위에서 넣은 시간 로그는 운영에서 찍히지 않았다 — 서버에 로깅 설정이 없어 앱 로거의 INFO는 버려진다(WARNING부터
나간다). 사용자 승인(「운영 DB를 읽기 전용으로 재기」)을 받아, 배포본과 같은 코드를 로컬에서 운영 DB에 읽기 전용
트랜잭션으로 돌려 쟀다(`C:\sez\usage_prof\`, 쓰기 없음).

| 구간 | 걸린 시간(로컬→운영 DB) | 원인 |
|---|---|---|
| 옛 Quiz Bank 풀이 기록 | 12~14초 | 기록 4천 줄이 49MB — 줄마다 되돌리기용 상태(`undo`)·점수 내역이 붙어 있고 통째로 내려받았다 |
| Main Quiz 이벤트 | 1.6~5초 | reveal 2만 줄의 `payload` 14MB를 `attempted` 하나 보려고 받았다 |
| 나머지 30여 개 질의 | 0.6초 | — |

- `server/app/routes/usage.py`
  - `_history`: 풀이 기록에서 이 화면이 읽는 여섯 칸만 DB가 골라 보낸다(Postgres JSON 함수). 다른 DB(검사용
    SQLite)는 예전처럼 통째로 받는다.
  - root_event는 요약·사람별 내역 모두 DB가 갈래·`payload.attempted`로 묶어 센다. 줄을 받지 않는다.
  - 시간 로그를 걷었다.
- **확인**: 고치기 전·후 코드로 운영 자료의 `usage`(이번 블럭·지난 블럭)와 사람 7명의 `usage/{id}`를 받아 견줬다 —
  차이 0건. 시간은 `usage` 14.1초 → 3.8초, 사람 7명 내역 43.8초 → 15.4초(로컬에서 잰 값이라 운영 서버 안에서는 더
  짧다. 전에는 운영 7초가 로컬 14초였다).
- **남은 것**: 3.8초 중 2.7초는 DB가 JSON(`json` 형, `jsonb` 아님) 49MB를 풀어 읽는 시간이다. 더 줄이려면 결과를
  기억해 두거나 기록 칸을 따로 떼어야 한다 — 이번에는 하지 않았다.
- 검사: `python -m tests usage` 3개 파일 통과.

## 후속 3 — 옛 Quiz Bank 풀이는 세지 않는다 (2026-12-06)

위 표를 본 사용자: 「옛 Quiz Bank 풀이 기록 12~14초 — 이거는 아예 버려도 되겠는데?」

- 이용현황에서 옛 Quiz Bank(복습 카드) 풀이 집계를 뺐다. 행동 `bank_quiz_answer`(「복습 퀴즈 풀이 (복습 카드)」)가
  목록에서 사라지고, 응답의 `quizzes.bank` · 강의별 `bank` · `quizLastAt.bank` 칸이 없어진다. `cards`는 예습+기존
  복습만 더한다. 옛 Quiz Bank만 푼 사람·강의는 「마지막 활동」과 강의별 내역에 나오지 않는다.
- **기록은 지우지 않았다.** `bank_state` · `bank_state_archive` 표와 학생 화면의 옛 Quiz Bank는 그대로다. 이
  화면이 읽지 않을 뿐이다.
- 근거: 운영 자료에서 이번 블럭 풀이 0명, 지난 블럭 1명 12장. 살펴본 7명의 마지막 풀이는 2026-11-03.
- 후속 2의 `_history`(칸 고르기)는 쓸 곳이 없어져 같이 뺐다. root_event 집계 고침은 그대로다.
- 시간(로컬→운영 DB, 읽기 전용): `usage` 14.1초 → **1.2초**, 사람 7명 내역 43.8초 → 7.7초. 고치기 전·후 요약에서
  달라진 것은 옛 Quiz Bank 칸뿐이다(강의별 내역은 그 강의 줄이 빠지며 순서가 당겨진다).
- 검사: `python -m tests usage` 3개 파일(`test_usage` [8]을 「세지 않고 기록은 건드리지 않는다」로 바꿈), 웹 typecheck.

## 후속 4 — 「많이 한 행동」을 걷고 시간순 행동 기록으로 (2026-12-06)

관리자 지시: 「이 기간에 많이 한 행동. 이거 없어도 될 것 같아. 나는 차라리 이 사람이 (어느 시간에) 무슨 행동을 했는지가 궁금한거야. 그래프도 빼도 될듯.」

- 사람 표에서 「이 기간에 많이 한 행동」 칸을 뺐다. 줄은 이메일·마지막 활동뿐이다.
- 펼친 줄의 행동별 수·막대를 뺐다. 그 자리에 고른 기간의 행동이 날짜 → 시각 순으로 선다.
  30분 넘게 조용하면 줄을 가르고, 한 줄 안에서는 강의·행동마다 합친다(답 확인 200번이 200줄로 오지 않는다).
- 새 읽기 API `GET /api/admin/usage/{user_id}/timeline?window=`. 쓰지 않는다. 풀이 상태·답 내용·개인 대화 주소는 내보내지 않는다.
- 전체 기간의 강의별 누계 표는 「강의별 누계 (전체 기간)」로 접었고 펼 때만 받는다(사람을 펼 때마다 받던 조회가 준다).

한계: 족보 문항·링크 열기·대화 만들기·링크 저장·메모·자료 요청은 표에 **마지막 시각만** 남는다.
여러 번 했어도 시간순 기록에는 마지막 한 번만 선다. 화면의 「기록 읽는 법」에 적었다.
예습/복습 퀴즈는 평가 기록(`*_review_log`)으로 세므로 되돌린 평가는 서지 않는다.

검사: `python -m tests usage`(서버, [10] 추가), 웹 typecheck·build, 견본 화면 `web/tests/admin-usage.html`.

