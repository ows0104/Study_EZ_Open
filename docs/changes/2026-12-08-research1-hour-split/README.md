# 의학연구 1 — 2시간 통강 나누기·연구계획서 칸 분류·연구설계/통계 분야 줄 (2026-12-08)

사용자 요청(2026-12-08 KST):

1. 「2시간 통강 있잖아. 근데 이게 필기가 2개씩 붙어있어. 작년이던, 올해던. 필기는 1시간 단위로 하거든.
   그래서 시간표에서 2개로 분리하던지, 강의록을 합치던지 해야할듯.」
2. 「'연구계획서 작성법 및 학생 주도 연구 실습 소개'는 실습 강의가 아니야. … 실습 번호 매기는 것도 고쳐야해.」
3. 「연구 설계인지, 통계인지도 제목에 넣지 말고, 감염과 면역 1차에서 미생물학, 감염학 넣은 것처럼 아래에 넣어줘.」

## 고른 길 — 시간표를 나눈다

필기 파일명은 교시 단위다(`[251209_05] T 검정과 분산분석 1`, `[251209_06] … 2`). 2시간 칸 하나에는 교시가 하나라
뒤 시간 필기는 어느 칸에도 안 붙고(`server/app/matching.find_timetable_event`는 필기의 교시로 칸을 찾는다),
예습도 앞 필기 하나만 물렸다(`runs/_pairs/의학연구 1.json`의 「1편째를 적는다」). 필기를 합치는 대신
시간표 칸을 1시간 둘로 나눠 필기 한 편이 칸 하나에 앉게 했다. 다른 블럭은 2시간 이상 칸에 필기가 하나라 해당 없다.

작년 필기(`SynologyDrive/의학연구 1/필기/2025`)로 확인한 나눌 칸 6개: 통계강의-1~5, 연구윤리 사례학습.
연구계획서 작성법은 작년(`[251209_02] … 1, 2`)·올해(`[261208_02]`) 모두 필기 하나라 2시간 칸 그대로 둔다.

## 바꾼 것

시간표 원본(`data/timetable/2026_본1_2학기_시간표.json`) — `build_patch.py`가 12-06 판에서 만든다.

| 칸 | 바꾼 것 |
|---|---|
| 12-08 13:00 통계-1, 15:00 통계-2, 12-09 10:00 연구윤리 사례학습, 13:00 통계-3, 15:00 통계-4, 12-10 09:00 통계-5 | 앞 칸: id·시작 그대로, 끝 HH:50. 뒤 칸: 새 id, 다음 정각 ~ 원래 끝. 제목·세부·담당·분류는 같다 |
| 12-08 10:00 연구계획서 작성법 및 학생 주도 연구 실습 소개 | 분류 practice → lecture (실습 번호는 학생 주도 연구 실습-1부터 1) |
| 연구설계-1~5, 통계강의-1~6 | 제목 → 「의학연구 1」, 세부 첫 줄 → 「연구설계) …」·「통계) …」. 괄호 줄(담당·시각)은 그대로 |

3번은 감염과 면역의 모양(제목 「감염과 면역 12」, 세부 「감염학) …」)과 같아 웹 코드 변경 없이
`kinds.splitSubject`가 분야 줄과 제목을 가른다. 번호(강의 1, 2 …)는 그대로 붙는다.

새 칸 6 + 바뀐 칸 13. 패치 `timetable-patch.json`(새 칸은 `before: null`), 판 해시 `source.json`.

- `runs/_pairs/의학연구 1.json`: 뒤 칸 6개를 작년 2편째에 물리고(261208_06 → 251209_06 …), 연구윤리 사례학습과
  연구대상수 산출(세부가 바뀌어 점수기 대신)도 적었다.
- `runs/_materials/의학연구 1/pins.json`: 통계 뒤 칸(2612xx) 5개를 족보 「B 통계학」에.
- 앞 시간표 도구 여섯이 이 판을 받게 했다(`LATER`, 감염 도구의 칸 수 369 → 369·375).

## 반영 도구 `update.py`

12-04·12-06 도구와 같은 틀: 19칸이 DB에서 검토한 전·후와 정확히 같을 때만 쓰고(새 칸은 「없음」이 전),
다른 칸이 그대로인지 확인한다. 강의 표는 한 가지만 쓴다 — 새 뒤 칸 교시에 앉았는데 연결도 관리자 확인도 없는
강의(나누기 전에 올라온 뒤 시간 필기)를 그 칸에 붙인다. 되돌리기 `--reverse`는 새 칸을 지우고 그 연결만 비운다.

    server/.venv/Scripts/python.exe docs/changes/2026-12-08-research1-hour-split/update.py --database production
    ... --database production --apply --output runs/_development/2026-12-08-research1-hour-split/production.json
    ... --sqlite <러너 사본 studyez.db> --apply --output ...

## 확인

- `web/tests/calendar-titles.test.cjs` 8/8(의학연구 1 세 검사 추가), `tests/runner/test_timetable_*` 18,
  `server tests test_immunity_timetable` 통과.
- 러너 사본의 복사본에서 적용 → 재실행(`changed_events: 0`) → 되돌리기 → 다시 적용.
- 운영 읽기(반영 전, 12-08): `was: origin`, 붙일 강의 0.

## 반영 기록

2026-12-08 KST, 사용자 「Yes, apply」 뒤:

- 운영 DB: `was: origin` → 19칸 적용(새 6 · 바뀐 13), 붙인 강의 0. 재실행 `changed_events: 0`, `was: target`.
- 러너 사본 `server/local_test_data/studyez.db`(러너 설치본 `.runtime/main-quiz-*`이 같은 파일): 같은 결과.
  반영 전 백업 `runs/_development/2026-12-08-research1-hour-split/runner-copy-before.db`.
- 영수증 `runs/_development/2026-12-08-research1-hour-split/production.json`·`runner-copy.json`.
- 메인 폴더의 살아 있는 `runs/_pairs/의학연구 1.json`·`runs/_materials/의학연구 1/pins.json`을 이 판으로 바꿨다.

반영 시점에 통계-1·2(12-08 오후)의 뒤 시간 필기는 아직 안 올라왔다. 올라오면 서버가 새 뒤 칸에 바로 붙인다.
