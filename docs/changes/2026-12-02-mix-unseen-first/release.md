# 미열람 먼저(오늘 학습·모아풀기) — 배포 준비

## 코드 리뷰·검증 결과
- 원인 확인: 오늘 학습의 「어제 틀린 문항이 계속 먼저」는 slide_flow가 선행 복습에 그 선행을 필요로 하는 가장 이른 새 과제의 자리를 주고
  (모든 선행 복습이 첫 새 과제 앞으로 함께 온다), 「미평가 과제」가 새 학습 묶음이라서다. 기존 동작은 그대로 두고 선택으로 바꿀 수 있게 했다.
- server(격리 sqlite): root_unseen_first(새)·root_mix·root_focus·root_prereq·root_planning·root_api·route_contract 통과.
  `-m tests root` 63개 중 test_root_map_tree_v3만 실패 — 빌린 venv에 pytest가 없어 tests/runner/test_root_front_v3 import 실패(이 변경과 무관, CI는 pytest 있음).
- web: tsc 통과. root-batch Playwright 5/5(새: 미열람 먼저 체크·요청·강의를 건넌 nextLane 순서), root-ui 9/9.
  고정물 web/tests/root-today-prereqs.html 22개 PASS(새 4: 기본 꺼짐·모든 중요도에서도 누를 수 있음·켜기/끄기 전송).

## 배포 대상 버전·순서·데이터 변경
- DB 표·칼럼·migration 없음. root_event(kind='focus') payload와 root_session.state.mix·mixPhases에 키 하나씩.
- 일반 master 병합 → API 먼저, 같은 SHA 확인 뒤 Pages.

## 배포 후 확인·롤백·필요한 사람 승인
- 확인: 강의 하나 오늘 학습에서 「미열람 먼저」를 켜면 첫 문항이 본 적 없는 문항인지. 모아풀기 「미열람 문항 보기」 → 「미열람 먼저」.
- 롤백: git revert. 옛 서버는 새 키를 무시한다(켠 사용자는 예전 순서로 돌아갈 뿐 기록은 그대로).
- 사람 승인 필요 항목 없음(되돌릴 수 있는 코드 배포).
