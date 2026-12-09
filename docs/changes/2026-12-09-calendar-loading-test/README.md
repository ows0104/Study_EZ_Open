# 캘린더 로딩 검사 다시 살리기 (2026-12-09)

## Intent

사용자(12-09): 족보 패널 작업(#405) 중 `web/tests/calendar-loading.test.cjs`의 세 검사가 master에서도
「복습 50%」를 30초 기다리다 실패하는 것을 보고 「그것도 고쳐줘」. 이 검사는 CI에서 돌지 않고
`node tests/run-professor-preview.cjs --all`로만 돌아서 깨진 채 남아 있었다.

## 원인과 변경 (검사만, 사이트 코드 변경 없음)

- 캘린더 칸의 복습 막대·「복습 N%」(화면 낭독용)는 Main-Quiz로 바뀐 뒤(`00ccc314`) `marks.mainQuiz`가 있는 강의에만 그린다.
  fixture 강의에는 옛 `quiz: true`만 있었다 → `tests/calendar-loading.tsx` marks에 `mainQuiz: true`.
- 그 뒤에 있던, 한 번도 돌지 못한 확인 두 개도 지금 화면에 맞췄다.
  - 패널 제목: fixture는 교시명과 세부가 같아(「시간표 강의 0」) 제목이 두 번 이어진다 → 정확히 일치 대신 포함으로.
  - 「오늘」 단추: 2026-12-08 사용자 「조금 불편한 거 같아」로 머리 오른쪽에 되살렸다 → 없음(0) 대신 있음(1).

## Test

`node tests/run-professor-preview.cjs --all`(web): 7개 모두 통과, 두 번 돌려 같은 결과.
