# Main-Quiz v6 러너 출제 길 — 구현 계획

## 승인
- 사용자 2026-12-01: 「러너도 업데이트하자. v6 기준으로.」
- 이 계획은 아직 보이지 않았다. 아래 「정할 것」과 함께 승인을 받은 뒤 구현한다.

## 조사로 알게 된 것
1. **뼈대는 코드만으로 만들 수 있다.** 피부근염 67문항을 문항당 하나의 뼈대로 조립해 `validate_document`를 통과시켜 봤다(메모리에서만, 약 1MB).
   모델 판정이 필요한 칸은 없다. 가장 가까운 본보기는 사진 반입(`scripts/photo_quiz_import.py`)이다.
2. **/4·/5의 조립(`v4.assemble`)과 결과 검사(`v3.check_result`)는 못 쓴다.** 포인트 판정·검토 원장을 요구한다. v6는 자기 조립과 자기 검사를 둔다.
3. **선행이 뒤쪽 쪽에 있는 줄**이 은행 검사에 걸린다(표본 10줄). spec R5대로 v6 검사에서는 그 규칙을 뺀다.
4. **선지**: v6 선지 45묶음 중 42가 지금 자산 검사를 통과한다. 걸린 셋은 「이름: 값」 꼴 나열이다.
5. **검토 의견**은 문서가 아니라 생성 결과 기록에서 학생 화면으로 간다(`review_notes.py`).
6. **개념 지도 없음 표시**(`concept_map`)는 #294에 있다. 이 브랜치는 #294 위에 쌓았다.

## 변경 파일
1. 계약 `studyez_contracts/roots/`
   - 새 `generation_v6.py`: 문항 검사(시험의 check), 등급·순서·짚은 쪽, `assemble`, `validate_result`.
   - `map_tree.py`: `PIPELINE5`·`FORMAT5`. `automation.py`: `map-tree/5` 갈래(지도·포인트 검사를 거치지 않는다).
2. 지시문 `content/prompts/learning-links/v6/`: author·fill·choices·review·marked, PROVENANCE.
3. 러너 `runner/`
   - 새 `root_v6.py`: 단계 실행·재개·기록. 호출은 지금처럼 `studyez_llm.codex`.
   - `connection_generation.py`: `map-tree/5` 갈래(앞 단계 준비 → `root_v6` → 게시 → 선지·순서 자산 올리기).
   - `status_phases.py`: v6 단계 이름과 남은 시간 표본.
4. 서버 `server/app/`: `routes/root_generation.py`(허용값·보고), `routes/prequiz_jobs.py`(일감 묶기), `root_learning/review_notes.py`(v6 의견 종류).
5. 웹 `web/src/bank/RootGenerationPanel.tsx`: 선택지와 보고.
6. 검사: `tests/contracts/test_generation_v6.py`, `tests/runner/test_root_v6.py`(가짜 모델로 끝까지), `server/tests`(요청·접수·보고·검토 의견).
7. 문서: `runner/CLAUDE.md`·`server/CLAUDE.md`·`docs/map.md` 한 문단씩, `docs/pipeline.md`에 v6 줄.

## 순서
1. 계약(등급·순서·조립·검사) + 검사 → 피부근염 시험 결과로 로컬 조립.
2. 러너 단계 실행 + 가짜 모델 검사 → 피부근염 로컬 실제 실행 1편(게시 없음).
3. 서버·웹 + 검사 → 로컬 서버에서 풀이 화면 확인.
4. PR(Draft) → 병합(=배포)은 승인 뒤 → 러너 설치본 교체는 도는 일감이 없을 때, 따로 승인.
5. 운영 첫 편은 「내 계정에서만」.

## 복원
- 새 길은 `map-tree/5` 요청에만 열린다. 문제가 있으면 요청을 지금 길로 하면 되고, 코드는 PR revert로 되돌린다.
- v6 판이 공개된 뒤에 되돌리면 그 판은 남는다(문서 모양은 기존 검증을 통과한다). 등급 재계산만 안 된다.

## 정할 것
1. **선행이 뒤쪽에 있어도 둔다**(v6 검사에서 그 규칙을 뺀다)로 가도 되는지. 다른 길은 그 줄을 버리는 것이다.
2. **채우기·선지·검토가 실패하면 그 단계 없이 계속**(spec R2)으로 가도 되는지. 원안은 「재시도 2회 뒤 오류」였다.
3. **근거 자산은 이번에 안 만든다**로 가도 되는지.
4. **#294(지도 분리)를 먼저 병합**해도 되는지. 이 일은 그 위에 쌓여 있다.
