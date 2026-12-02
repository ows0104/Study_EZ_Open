# 미열람 먼저(오늘 학습·모아풀기) — 설계

2026-11-18-prereq-toggle·2026-11-19-mix-urgency-order 위의 변경이다.

## 요구사항과 수용 기준
- R1 오늘 학습: `planning.plan(..., unseen_first)`이 켜지면 계획의 과제를 「본 적 없음」 → 「본 것」으로 안정 분할한다(`unseen_ahead`).
  본 것 = 강의 목록 칸·모아풀기 분류와 같은 기준(learned 또는 rating 있음). /4 판은 과제마다, 그 전 판은 방향마다.
- R2 저장: `PUT …/focus`에 `unseenFirst: bool`(생략하면 지난 선택). focus 기록 payload·result에 `unseenFirst`. 기본 false.
  `GET …`(overview)의 `focus.unseenFirst`. 칩처럼 저장 뒤 `refocus_stream`이 오늘 흐름의 안 푼 뒷부분을 다시 놓는다.
- R3 모아풀기: `POST …/mix-sessions`에 `unseenFirst: bool`. `unseen`이 켜졌을 때만 회차 조건 `state.mix.unseenFirst = true`.
  `mix.arrange(..., unseen_first)`은 묶음 순서를 미열람 → 복습 대상 → 나중으로 하고, `mixPhases`에 `unseenFirst: true`를 더한다
  (칸은 미열람 수부터 이어진다). 웹 `nextLane`은 첫 묶음 칸 수를 `unseenFirst`에 따라 읽는다.
- R4 화면: 라벨만(「미열람 먼저」). 설명 문장 없음.

## 책임·입출력 계약·오류 상태
- 새 경로·DB 표·칼럼 없음. 기존 root_event(kind='focus') payload에 키 하나, root_session.state.mix·mixPhases에 키 하나.
- 꺼진 요청은 예전 요청과 같은 모양(키 생략)이라 멱등 비교·회차 ID·재개 조건이 그대로다.

## 호환성과 데이터 보존
- 학습 이벤트·복습일·학습률·카드 단계 계산은 그대로다.
- 옛 서버(롤백)는 focus payload의 `unseenFirst`와 회차의 `unseenFirst`를 무시한다(그 회차는 예전 묶음 규칙으로 읽혀 강의 사이 순서만 달라진다).
