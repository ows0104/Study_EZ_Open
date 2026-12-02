# Main-Quiz 자동 요청을 v6(map-tree/6)로

## 무슨 일

2026-12-02 저녁, 러너가 오늘 강의(261202_03·07)를 「지도·포인트 (1/11단계)」로 돌고 있었다. v6가 아니었다.
사용자: 「그럼 지금 러너가 v6가 아니야? 어디에서부터 그런거야?」→「네, 바꿔줘」.

## 까닭

v6는 「요청할 때만 열리는 길」로 만들었다(`docs/changes/2026-12-01-main-quiz-v6-runner/`). 기본을 바꾸지 않았다.

- 11-30·12-01 강의 10편은 12-01에 손으로 v6를 요청했다(`C:\sez\req_v6.py`).
- 올해 필기 첫 업로드 때 서버가 넣는 자동 요청(`auto_request`, 2026-11-24)은 `map-tree/3`에 고정돼 있었다.
  검사 두 곳(`test_root_generation_v5.py`·`_v6.py`)이 그 고정을 지키고 있었다.
- 그래서 12-02 강의 5편이 자동으로 map-tree/3에 들어갔다: 261202_02·05·06은 18:45~18:57에 요청돼 공개됐고,
  261202_03·07은 21:15에 시작됐다.

## 고친 것

- `server/app/routes/root_generation.py` `auto_request`: `pipeline=map_tree.PIPELINE6`.
- 검사: `test_root_auto_request.py`(자동 요청의 packet이 map-tree/6, 관리자가 이어 하기·새로 출제도 같은 길),
  `test_root_generation_v5.py`·`_v6.py`의 고정 문장.
- `server/CLAUDE.md` 한 줄.

요청의 나머지(CLI 원본, 학생 공개, 한 번도 요청·공개된 적 없는 강의만, 실습·CBL·PBL 제외, 하루 자동 상한)는 그대로다.
관리자 화면의 「Main Quiz 만들기」 버튼은 기본이 새 구조 2(map-tree/3)이고 「v6로 출제」를 체크하면 v6다 — 바꾸지 않았다.
자동 요청을 이어 하기·새로 출제하면 화면이 원래 요청의 길(v6)을 그대로 쓴다(`RootGenerationPanel.tsx`).

## 운영에서 한 것 (2026-12-02 21:25, 사용자 「네, 다시 요청해」)

- 출제 중이던 261202_03(job 810)·261202_07(job 811)을 `cancel_requested`로 멈췄다(러너는 그대로, 공개 전).
- 두 편을 v6로 다시 요청했다(job 812·813, 영수증 `runs/_development/2026-12-01-v6-publish/receipt.jsonl`).

## 남은 것

- 이미 공개된 261202_02·05·06은 map-tree/3 판 그대로다. v6로 바꾸면 문항이 전부 달라져 그 사이 기록이 끊긴다. 사용자 결정 대기.
- 병합(=API 배포) 뒤부터 자동 요청이 v6다. 러너는 이미 v6를 돈다(설치본 `main-quiz-2251dd6b07da`).
- 검사: 서버 173개 중 171개 통과. `test_root_map_tree`·`_v3`는 로컬 서버 venv에 pymupdf가 없어 못 돈다(CI에서 돈다).
