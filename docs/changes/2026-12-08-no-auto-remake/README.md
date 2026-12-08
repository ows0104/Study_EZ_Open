# 재료가 바뀌어도 이미 만든 퀴즈를 저절로 다시 만들지 않기 (2026-12-08)

## Intent

사용자 12-08(#385 작업 중): 「러너에서 재료가 바뀌었다고 해서 무조건 다시 돌지 않게 해줘.」
#385가 자료가 바뀐 편의 「다시 만들기」에 색을 넣었으니, 다시 만들지는 관리자가 그 단추로 정한다.

## 바꾸기 전 자동으로 다시 돌던 곳

| 자리 | 신호 | 이전 | 이후 |
|---|---|---|---|
| 서버 `admin` 예습 링크 저장 | 링크가 바뀜 | 예습 자동 일감을 세움 | 이미 만든 편(웹 문항·덱·다 만든 일감)은 안 세움. 처음 링크는 그대로 자동 |
| 러너 `prequeue.prepare` | 예습 대화가 바뀜 | `STALE`+force, 처음부터 다시 | `DONE`, 적기만 |
| 러너 `prequeue.prepare` | 작년 필기가 새 판 | `STALE`, 다시 | `DONE`, 적기만 |
| 러너 `cycle.sync_previews`→`hold_pre` | 위 `STALE` | 옛 덱 올리기를 미룸 | 사람이 누른 편만 미룸 |

이미 자동으로 다시 돌지 않던 곳(확인만): Main-Quiz 자동 요청은 한 번도 요청·공개되지 않은 강의에만 선다(`root_generation.auto_request`,
족보가 늦게 와도 같은 조건). 옛 복습 덱(`watch`)은 Main이 Quizbank로 바뀐 뒤 일감이 서지 않는다.

## 그대로

사람이 누른 「다시 만들기」(force)는 지금처럼 처음부터 다시 만든다. 처음 만드는 것(덱이 없는 편)은 지금처럼 자동이다.

## 검사

- `server/tests/test_no_auto_remake.py`(격리 sqlite): 처음 링크 → 자동 일감, 다 만든 뒤 링크 변경 → 일감 없음·`materialsChanged`, 누르면 force 일감.
- `tests/runner/test_prequeue_force.py`: 링크 변경만·새 판 필기만 → `DONE`·force 없음, 누르면 `STALE`·`--force`.
- 러너 검사 1025 통과·1 실패(`test_shortcut_installer…`, worktree에 `server/.env` 없음 — 무관).

## 반영

서버는 master 병합으로 배포된다. 러너는 노트북의 `.runtime` 설치본을 새로 깔아야 반영된다(그 전까지는 서버가 일감을 안 세우므로
링크 변경으로는 안 돈다. 12-08 이 PC의 예약 작업은 `StudyEZ Agent` 하나이고 야간 예습 작업은 없다).
