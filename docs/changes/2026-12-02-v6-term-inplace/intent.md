# v6 게시판 발문 병기 제자리 수정

사용자 2026-12-02: 「지금 있는 문제도 수정할 수 있나? 병기니까 학습기록 유지할 수 있을 것 같은데?」→「v6 전부」.
v6로 게시된 10편의 발문에서, 같은 판의 답·선지가 이미 병기한 용어가 병기 없이 나온 곳에 그 꼴을 붙인다.
지시문 쪽 고침은 PR #304(claude/v6-term-parallel)다.

- 판·문항·과제 ID 그대로, 발문만 바꾼다(11-24 용어 표기 제자리 수정과 같은 길). 기록은 task_id로 이어진다.
- fetch.py(읽기) → scan.py(목록: edits.json) → apply.py(사본·검사) → verify.py(실제 이벤트로 기록 대조, 읽기)
  → **사용자 확인** → write.py(운영 쓰기) → check_live.py.
- 작업 원본·백업: `runs/_development/2026-12-02-v6-term-inplace/<runId>/before|after`, 검토용 목록 `review.md`.
- 병기하지 않은 말(scan.py `EXCLUDE`)은 작업자 판단이다.
