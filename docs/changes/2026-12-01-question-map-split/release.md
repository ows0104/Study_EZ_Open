# Main-Quiz 지도 분리 — 검사와 배포

## 검사(2026-12-01, worktree claude/question-map-split)
- 계약: `python -m pytest tests/contracts` — 485 통과(`concept_map` 칸 검사 포함).
- 서버: `server/`에서 `PYTHONPATH=.. python -m tests` — 171개 중 169 통과. 남은 둘(`test_root_map_tree`·`test_root_map_tree_v3`)은 이 PC의 서버 venv에 pymupdf가 없어 시작하지 못한 것이다(이 변경과 무관, #293 때도 같았다). `test_root_lecture_map`은 통과(문항 지도 재료·지도 유무·기록 한 번).
- 웹 타입: `npm --prefix web run typecheck` 통과.
- 웹 화면: `scripts/check_root_learning.py --check root-ui` — 9/9 통과. 첫 실행은 개발 서버가 처음 뜨며 첫 검사가 시간 초과(15초)였고, 다시 돌려 통과했다.
- 배치: `web/tests/question-map.html` 8항목 PASS(선행은 왼쪽 열·겹침 없음·혼자 선 문항·돌고 도는 선행).
- 눈으로: v6 시험의 피부근염 67문항(선행 95줄)을 같은 고정물에 넣어 한 화면에 전부 보이는 것, 문항을 고르면 이어진 문항과 전문이 나오는 것을 확인했다.

## 확인하지 못한 것
- 운영 데이터(공개된 /4·/5 판)로는 그려 보지 않았다. 선행 칸이 드문 판은 「혼자 선 문항」이 많을 수 있다.
- 좁은 화면(휴대전화)에서의 모양.
- `concept_map: "none"`인 판은 아직 없다(v6 게시 뒤에 생긴다). 그 갈래는 계약 검사와 코드로만 확인했다.

## 배포
- master 병합이 API·웹을 배포한다. 사용자 승인 대기.
- DB·저장 데이터 변경 없음. 되돌리기는 revert 한 번.
