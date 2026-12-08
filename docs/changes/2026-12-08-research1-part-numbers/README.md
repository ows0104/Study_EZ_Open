# 의학연구 1 — 나눈 통강 칸에 1·2 (2026-12-08)

사용자(2026-12-08 KST, 캘린더 12-08~12-09 화면): 「이거 위 아래가 똑같은데 왜 다르게 보이지? 그리고 뭔가 1,2 이런식으로 구별은 해야할듯?」
이어서 「아 참고로 나는 차라리 11, 18이 마음에 들어」.

## 위아래가 달라 보인 까닭

데이터는 같다. 위 칸(앞 시간)에는 작년 필기로 만든 예습 강의가 붙어 학습 막대가 그려지고, 낮은 칸에 막대가 있으면
제목을 한 줄로 자른다(`web/src/styles/calendar.css` `@container cell (max-height: 85px)`의
`.calendar-event.has-learning .calendar-event-primary { -webkit-line-clamp: 1 }`). 아래 칸(뒤 시간)은 붙은 강의가
아직 없어 막대가 없고 제목이 두 줄로 편다(사용자가 좋다고 한 11·18).

막대가 있어도 두 줄로 펴는 것은 `calendar.css` 변경이라 이 작업에 넣지 않았다 — 같은 날 다른 사람의
「캘린더 정리」 세션(`claude/calendar-panel-trim`)이 같은 파일과 칸의 교수 표시(N→New)를 고치는 중이다(대시보드). 조정 뒤 따로 한다.

## 바꾼 것 — 12칸의 이름 끝에 1·2

[12-08 통강 나누기](../2026-12-08-research1-hour-split/README.md)의 6쌍. 작년 필기 이름(`T 검정과 분산분석 1`·`… 2`)과 같은 꼴이다.
분야 줄이 있는 칸은 세부 첫 줄 끝(「통계) 생존분석 1」), 없는 칸은 제목 끝(「연구윤리 사례학습 1」).
날짜·시각·담당·분류·과목은 그대로라 교시·run ID·작년 짝·족보 핀은 바뀌지 않는다.

- `build_patch.py`(12-08 통강 판에서 만든다), 패치 `timetable-patch.json`(12칸 전·후), 판 해시 `source.json`.
- 반영 도구 `update.py`(12-06 도구와 같은 틀: DB가 검토한 전·후와 정확히 같을 때만, 다른 칸·강의 표 그대로 확인).
- 앞 시간표 도구 일곱이 이 판을 받게 했다(`LATER`).

## 확인

- `web/tests/calendar-titles.test.cjs` 8/8(쌍의 앞은 「… 1」, 뒤는 「… 2」), `tests/runner/test_timetable_*` 18, `server test_immunity_timetable`.
- 러너 사본의 복사본에서 적용 → 재실행 0 → 되돌리기. 운영 읽기(반영 전): `was: origin`, 12칸.

## 반영 기록

2026-12-08 KST, 사용자 「Yes, apply」 뒤: 운영 DB·러너 사본(`server/local_test_data/studyez.db`) 모두 `was: origin` → 12칸 적용,
재실행 `changed_events: 0`. 영수증·러너 사본 백업 `runs/_development/2026-12-08-research1-part-numbers/`.
