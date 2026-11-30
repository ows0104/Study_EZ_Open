# Main-Quiz: 오늘 학습을 나누지 않기 · 카드 수로 보이기 · 완료와 추가 학습 — 배포 준비

## 검사 결과(2026-12-01, worktree `../Study_EZ_card-count`, 격리 fixture)
- 서버 `python -m tests root`: 61개 중 59개 통과.
  - 실패 2개(`test_root_map_tree`·`test_root_map_tree_v3`)는 로컬 venv에 pymupdf(fitz)가 없어 import에서 멈춘다. 이 변경과 무관하다.
  - `test_root_planning`·`test_root_focus`의 「하루 새 목표 하나」 기대값을 R1에 맞게 고쳤다. `test_root_focus`에 요약 `cards`가 `questionProgress`와 같다는 검사를 더했다.
  - 서버 전체(`python -m tests`)는 구현 도중에 한 번 돌렸다(171개 중 위 넷만 실패). 마지막 코드로는 root 묶음만 다시 돌렸다.
- 웹 `tsc -b --noEmit`: 통과.
- `scripts/check_root_learning.py --check root-ui`: 9개 통과(마침 화면 「오늘 학습 완료!」·카드 줄·「추가 학습」으로 회차 열기 포함).
- `--check root-batch`: 4개 중 3개 통과.
  - 실패 1개(시작 화면 슬라이더, `root-batch.test.cjs:73`)는 master에서도 같은 줄에서 실패한다(같은 날 깨끗한 worktree로 확인).
  - 그래서 그 검사 뒤쪽의 강의별 결과 문구(「본 카드 3/3」) 기대값은 실행으로 확인하지 못했다.
- `web/tests/root-today-cards.html`: 11개 통과(완료 상태·「추가 학습」 버튼·본 카드 0이면 완료 아님).
- `web/tests/bank-links.test.cjs`: master에서도 「Unexpected dependency ./MainQuizWatch」로 실패한다. 기대 문구만 새 것으로 바꿨다.
- 운영 데이터·실제 계정으로는 확인하지 않았다.

## 배포 영향
- master 병합 시 API·웹이 함께 나간다. DB 변경 없음.
- 웹이 먼저 나가도 `cards`가 없으면 카드 줄을 그리지 않는다. API가 먼저 나가도 옛 웹은 `cards`를 무시한다.
- 이미 열린 오늘 회차는 그대로다(예: 12장). 다 풀면 남은 카드가 「더 풀기」로 붙는다. 칩을 바꾸거나 다음 학습일부터 전부가 한 번에 나온다.
- 하루 분량이 커진다: 시험이 먼 강의도 안 본 카드 전부가 오늘 추천에 나온다(강의 목록 「오늘 새 카드」 합계도 같이 커진다).

## 남은 것
- 중요도 칸의 Optional 개수는 「Optional 계산 제외」를 따르지 않는다(이번 범위 밖).
- 캘린더 칩·강의 학습률에는 카드 수를 새로 넣지 않고 목표 개수 문구만 뺐다.
