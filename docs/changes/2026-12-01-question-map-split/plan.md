# Main-Quiz 지도 분리 — 구현 계획

## 승인
- 사용자 2026-12-01: 지도 분리·개념 지도 선택화·열람 기록·패널 표시 세 가지에 「이거 모두 적용해줘」.
- 사용자 2026-12-01(계획을 보인 뒤): 「구현시작. 문항 지도에 Optional 문항도 그리자. 지금 네가 만든 그래프 느낌 좋아.」

## 방식
- 엔진을 바꾸지 않는다. 지도 응답 하나에 문항 지도 재료를 더하고, 화면이 어느 지도를 그릴지만 고른다.
  그래서 열람 기록(R3)은 기존 경로를 그대로 탄다.
- 「개념 지도 없음」은 문서의 선택 칸 하나다. 목표·방향 뼈대를 없애는 계약 변경(엔진 전면 수정)은 하지 않는다.

## 변경 파일
1. `studyez_contracts/roots/validate.py`: 선택 칸 `concept_map`(`"none"`만) 허용(R4).
2. `server/app/root_learning/question_map.py`(새 파일): 준비된 과제의 문항 행 — id, 발문, 답, 선행, 중요도, 쪽. `question_list.row`를 쓴다(R1).
3. `server/app/routes/root_learning.py`: `map_payload`에 `questionMap`·`conceptMap`, `overview_data`에 `conceptMap`(R1·R4). 지도 구역과 overview 반환 줄만.
4. `web/src/types/rootLearning.ts`: `RootMapData.questionMap`·`conceptMap`, `RootOverview.conceptMap`.
5. `web/src/bank/QuestionMap.tsx`·`questionMapLayout.ts`(새 파일): 층 배치와 그리기(R1). v6 시험의 `graph.py` 배치를 옮긴다.
6. `web/src/bank/RootLearning.tsx`: 지도 탭을 `map`·`qmap` 둘로, `showMap(kind)`(R2·R4·R5).
7. `web/src/bank/RootToday.tsx`·`RootSolve.tsx`: 버튼 글자 「문항 지도」(R2).
8. `web/src/calendar/EventPanel.tsx`: `conceptMap === false`면 버튼을 그리지 않는다(R4).
9. `web/src/bank/main-quiz.css`: 문항 지도 색·테두리.
10. `web/src/notices/GuidePage.tsx`: 안내 두 줄.
11. 검사: `tests/contracts`(concept_map 칸), `server/tests/test_root_lecture_map.py`(questionMap·conceptMap·기록 한 번), `web/tests/root-learning.test.cjs`(버튼 이름·문항 지도 그리기), 배치 단위 검사.

## 겹침(2026-12-01 확인)
- 대시보드의 #293·#180·#228은 병합됐다. 열린 PR은 #191(브리지)뿐이라 같은 파일이 없다.
- `claude/edited-question-choices`·`claude/choices-collapse` 행이 `RootSolve.tsx`를 적고 있다. 버튼 한 줄만 고친다.

## 검사
- 계약: `python -m pytest tests/contracts`.
- 서버: `server/`에서 `PYTHONPATH=.. python -m tests`(격리된 로컬 DB).
- 웹: `tsc -b --noEmit`, `scripts/check_root_learning.py --check root-ui`.

## 되돌리기
- 서버는 응답 칸 추가, 계약은 선택 칸 허용이라 revert 한 번이면 된다. DB·저장 데이터 변경 없음.
- `concept_map: "none"`인 판이 공개된 뒤에 계약을 되돌리면 그 판이 검증에 걸린다. v6 게시 전에는 그런 판이 없다.

## 정한 것
1. 문항 지도 화면 안에 「개념 지도」 전환 버튼을 둔다(개념 지도가 있는 판에서만). 사용자 답이 없어 덜 잃는 쪽으로 정했다 —
   풀이 중에 개념 지도를 보던 길이 남고, 기존 화면 검사도 그 길로 개념 지도를 연다. 빼려면 `onConcept`을 넘기지 않으면 된다.
2. Optional 문항도 그린다, 옅게(사용자 승인).

## 구현 뒤 달라진 것
- 배치 검사는 고정물 페이지 `web/tests/question-map.html`(서버 없이 화면만)에 두었다.
- 옛 서버 응답(`questionMap` 없음)이면 버튼 글자는 「문항 지도」여도 개념 지도가 그려진다. API가 웹보다 먼저 배포되므로 잠깐이다.
