# quizbank 작업 안내

사용자가 명시적으로 선택한 병렬 CLI Main Quiz는 `connection_parallel.py`가 같은 불변 원본으로 문제은행·개념도·포인트를 각각 독립 실행한다. 원본 전용 정규화에는 지도·포인트만 전달하고, 후속 통합에서 문제은행과 결합한다. 최초 문항 내용을 통합 단계에서 조용히 다시 쓰지 않으며 이후 실제 지적만 기존 최대3회 안에서 보완한다. 중단/실패 호출은 자동 반복하지 않는다. 원본 그림 목록은 `connection_figures.py`가 만들며 직접 추출이 적합하지 않으면 원본 영역 렌더를 사용한다. 검수와 학습에는 동일 PNG bytes를 사용한다. 이 명시적 경로는 기존 웹 후처리의 fallback이 아니다.

프롬프트 1.80의 순수 JSON은 `studyez_contracts.bank.authored_json`에서 구조 검증 후 모델 없이 BANK로 변환한다. 원본 정답/선지/출처/충돌/근거/순서를 보존하며 `authored-evidence.json`을 만든다. 기존 MD는 기존 정리 경로를 유지한다. root generation은 같은 결정적 BANK의 문항을 보존하고 학습 구조·실제 그림·임상 충돌 분리만 수행한 뒤 기존 독립 검수를 진행한다. JSON 변환을 내용 검수로 간주하거나 기존 수정 상한을 초기화하지 않는다.

관리자가 만든 ChatGPT 답을 서버에서 쓸 문제은행으로 정리한다.
사용자가 명시적으로 요청한 Concept map·포인트 자동출제는 `connection_generate.py`의 별도 경로다.
입력·원본 지문과 실행 ledger를 고정하고 정규화→출제→원본 대조/독립 정답 검수→최대 3회 수정→roots/1을 만든다.
중단된 모델 호출·깨진/없는 ledger는 자동 반복하지 않는다. 기존 웹 후처리의 fallback으로 사용하지 않는다.
계약은 `studyez_contracts/roots/automation.py`, 합성 검사는 `test_connection_generate.py`다.
신규 생성은 `source-assessment/2`와 `connection_generate_v2.py`를 사용한다. 필수 요소별 실제 답 위치·그림·중요도·선행 검토로 전체 방향을 채택하며, 지도 오류와 문항 오류를 같은 최대3회 안에서 수정한다.
선택 제안·자료 한계·긍정적 확인은 자동 수정 사유가 아니다. 임상 충돌과 과거 판정을 분리하고 분리되지 않은 독립 검수는 blocked로 보존한다. 그림은 `connection_visuals.py`의 실제 원본 crop이며 검수/화면과 동일 bytes를 사용한다.
맥락 검사(clinical-context/2, 2026-11-09 사용자 「오염만 막기」)는 conflict의 종류를 적는다. contamination(과거 판정·검수자·차수·중요도·저작 이력)만 정답 검수를 막고, incomplete(충돌 사실 누락·출처 오류)는 정답 검수를 진행한 채 다음 보완 사유가 된다. 종류가 없는 옛 기록은 옛 규칙으로 읽는다.
`--resume <이유>`(stage-resume/1, 같은 날 「중간 성공한 부분까지는 저장되게 해서 안된 부분부터」)는 사람이 명시한 재개다. 입력이 같고 현재 수용 검사가 같은 결과를 내는 완료 단계는 모델 없이 그대로 쓰고, 나머지만 `.resume-<k>/`에 보관한 뒤 다시 돌린다. 회차 번호가 고정이라 회차를 늘리거나 상한을 초기화하지 않는다. 다른 복구 기록이 있는 실행은 거절한다. 완료된 실행은 `--rerun <단계>`로 다시 돌릴 완료 단계를 지정할 때만 열고, 기존 결과는 `.resume-<k>/`로 옮긴다.
연결 목표(role branch/root)의 중요도는 importance-basis/1 계산값을 쓴다. 원본 대조는 이어진 포인트 근거와 연결 내용이 원본에 맞는지만 판정하고, 전이 승인 여부로 unknown·conflict를 내지 않는다(2026-11-09 사용자 「계산값 쓰고 내용만 검토」).
root-generation/3(`connection_generate_v3.py`, 2026-11-10 사용자 설계, `docs/changes/2026-11-10-root-generation-3/`)은 packet의 `generationPolicy`로만 열리는 별도 판이다. 독립 문제은행을 받아 커버 확인 → 지도 확인 → 목표 밖 문항의 포인트 보충 → 빈 목표만 추가(≤2) → 묶음 문항 검토·지적 문항만 고치기(문항당 ≤2, 나빠지면 그 고치기가 가져온 충돌·그림까지 되돌림) → 임상 정리(충돌 기록마다 판정, 일치가 아니면 인용 문항 보완 한 번 뒤 그 기록만 다시, 그래도 아니면 그 사실만 의학 검토에 안 보냄) → 조립 → 의학 검토 한 번 순으로 돈다. 판정 값은 강의를 멈추지 않고 그 목표·문항·충돌 기록에만 미친다(`docs/changes/2026-11-10-gen3-item-scope/`). 멈추는 것은 단계 실패와 「과제 0개」뿐이고, 목표별 이유는 `readiness.json`에 있다. 단계 입력은 `studyez_contracts.roots.generation_v3`의 입력 함수가 만든 칸만, 프롬프트는 `content/prompts/learning-links/v3/`(판정 규칙은 /2 문단을 그대로 옮김)를 쓴다. 같은 내용 문항의 판정은 다시 묻지 않는다. /2 실행·재개·검증은 바꾸지 않는다. 검사: `tests/quizbank/test_root_generation_v3.py`.
root-generation/5(`connection_generate_v5.py`, 2026-11-30 사용자 「최초출제를 어느정도 믿고 나머지를 최소화」, `docs/changes/2026-11-30-main-quiz-v5/`)는 packet의 `generationPolicy`로만 열린다(요청 파이프라인 `map-tree/4`). 최초 은행에 범위 판정·지도 확인·문항 검토·맥락 판정을 한 번씩만 하고 /4 조립(`serve`)으로 낸다. 추가·수정·보충·나누기·재판정이 없다. 문항은 접수 형식 오류·사람이 뺀 것·진짜 중복으로만 빠진다. 지도 관계 결함은 경고이고 실행을 멈추지 않는다. ledger 정책 스위치를 두지 않는다 — 동작을 바꾸면 판 이름을 올린다. 공개 문서의 `generation_policy`는 `root-generation/4`다(문서 모양이 같다). 단계 이름은 `v5-<종류>`, 결과 검사는 `generation_v5.validate_result`(/4 증명에 /5 이름), 검사는 `tests/quizbank/test_root_generation_v5.py`. 족보 대조·채우기·전제·역방향은 같은 작업의 뒤 단계(plan.md)다.
/3·/4의 새 실행은 묶음 검토·고치기를 같은 시작 사본에서 동시에(최대 6, `STUDYEZ_ROOT_WORKERS`; 2026-11-11까지 3) 돌리고 묶음 순서로 합친다(`connection_batches.py`, `docs/changes/2026-11-11-root-batch-parallel/`). 묶음 사이에 충돌 기록·선행 연결이 걸치면 그 실행은 순차로 돌고 `batchPhases`에 이유를 남긴다. 동시 묶음의 새 충돌 ID는 묶음 접두어(`CF-B<n>-`)로 시작하고 다른 묶음 충돌의 사실은 다시 쓰지 않는다. `batchMode`가 없는 이전 ledger는 순차 그대로다. 검사: `tests/quizbank/test_root_batch_parallel.py`.
early-call/1(`Stages.start_early`, 2026-11-11 사용자 「겹치기까지 같이」, `docs/changes/2026-11-11-pipeline-overlap/`): 입력이 이미 정해진 단계를 차례 전에 부른다. 답은 `.early/<단계>.json`에 입력 지문과 함께 두고, 차례가 왔을 때 그때 만든 입력의 지문이 같을 때만 모델 호출 대신 쓴다. 단계 이름·입력·ledger 단계 기록·결과는 차례에 부른 것과 같다.
- 대상: 앞 단계가 부르는 `normalize`(runner/CLAUDE.md), 접수 문항 40개로 찬 묶음의 `v4-review-<b>-0`(추가 회차와 나란히, 새 실행만), 커버 재확인이 필요할 때의 `v4-context-0`.
- 지문이 다르면 쓰지 않고 그 호출의 자리를 `.native/<단계>.early`로 옮긴 뒤 정상 호출한다(헛호출 1번, 수정·추가 회차 불변).
- 미리 부른 호출이 실패했으면 그 단계가 차례에 같은 오류로 실패한다. 스스로 다시 부르지 않는다.
- ledger `earlyCalls`에 남고 결과 manifest에는 들지 않는다. 검사: `tests/quizbank/test_pipeline_overlap.py`, `tests/runner/test_front_overlap.py`.
/4의 새 실행(ledger `reviewEvidence`, review-evidence/1)은 문항 검토가 정답 근거 필기 쪽(`evidence`)을 함께 적는다. 모든 고치기가 끝난 뒤 의학 검토 전에, S1 인용이 그 쪽과 다르면 코드가 인용만 그 쪽으로 바꾸고 `citationAlignments`에 남긴다(모델 호출·고치기 상한 소비 없음). 계약은 기록과 정확히 같은 인용 교체만 허용한다. 게시 뒤 근거 보강은 이 쪽을 다시 고르지 않는다(`docs/changes/2026-11-11-evidence-from-citations/`). 검사: `tests/quizbank/test_review_evidence.py`.
/4의 새 실행(ledger `placement`, review-relations/1)은 문항 검토가 그 문항이 회상시키는 지도 관계(`relations`, whole/partial)를 함께 적고, 문항은 그 관계를 가진 목표에 배치된다(whole 우선 → 답한 component 수 → 지도 순서). 목표 커버 판정은 누락 점검·빈 목표 추가·`readiness`에만 쓴다. 회상 단위가 있는 목표는 답한 단위에만 붙이고 답한 단위만 확인됨으로 센다. 표시가 없는 결과는 `PLACEMENTS`의 이전 규칙으로 검증한다(`docs/changes/2026-11-11-place-by-review/`). 검사: `tests/contracts/test_review_placement.py`, `tests/quizbank/test_place_by_review.py`.
/4의 새 실행(ledger `goalDuplicates`, goal-duplicates/1, `docs/changes/2026-11-12-goal-dedupe/`)은 같은 답을 같은 방향으로 묻는 문항을 목표 전체에서 찾는다.
- 추가 출제 입력의 목표마다 `asked`(그 목표를 이미 묻는 문항과 빠진 component의 판정)를 준다. 같은 답을 다시 쓰지 않고, 쓸 문항이 없으면 빈 출력으로 끝낸다. 빈 출력이면 그 회차의 재확인과 남은 추가 회차를 건너뛴다.
- 추가 출제 뒤 커버 재확인은 새 문항과 그 목표의 기존 근거 문항을 함께 읽는다. 기존 문항의 근거는 처음 판정 그대로 두고, 새 문항의 근거와 중복 묶음만 받는다.
- 중복 묶음은 component를 온전히 답하지 못한 문항끼리도 남긴다. 남길 문항은 `merged_duplicates` 그대로다.
- 커버 지시문은 component에 섞인 해석상 주의(일반화 한계·예외 단서)를 판정에 넣지 않는다. 주의만 빠졌다는 이유로 목표가 계속 missing이면 추가 출제가 같은 문항을 다시 쓴다(261111_02 D077: 같은 문항 3개).
- 표시가 없는 ledger는 입력과 묶음 규칙이 이전 그대로다. 결과 manifest와 서버 검증은 바뀌지 않았다. 검사: `tests/quizbank/test_goal_duplicates.py`.
/4의 새 실행(ledger `presuppositions`, presuppose/1, `docs/changes/2026-11-15-tree-edge-goals/`, 사용자 「B→C를 안다고 A→B를 아는 게 아니다」)은 발문이 전제로 준 상위 연결을 판정한다.
- `v4-presuppose-<k>`(40문항씩)가 첫 커버 확인·지도 확인과 나란히 돈다. 문항마다 발문이 사실로 준 연결(A→B)과, 그 연결을 답으로 묻는 문항(`recalled_by`)을 적는다.
- 아무도 묻지 않는 연결은 출처 `presupposition`의 포인트가 되고, `v4-supplement-normalize-presuppose`가 존재 목표로 정규화한다. 이 단계만 새 내용 관계(association, `RQP…`)를 더할 수 있다. 부모-자식 소속은 지도 관계가 아니라서다. 그 뒤 `v4-coverage-presuppose`·`v4-map-check-presuppose`를 거쳐 빈 목표 추가(기존 ≤2 회차)가 문항을 쓴다.
- 조립(`make_document`)은 판정 기록에서 선행 연결을 결정적으로 만든다. 존재 목표 → 전제를 가진 문항의 목표이고, 관계 종류는 `prerequisite`, ID는 `PRE-…`다. 순환·개념 공유·과제 없는 목표는 건너뛴다.
- manifest `presuppositions`(선택 키)에 남는다. 표시가 없는 ledger는 이전 그대로다. 측정은 `python -m quizbank.presuppose_report <생성 폴더>`, 검사는 `tests/quizbank/test_presuppose.py`.
- 이미 공개된 판은 presuppose-only/1(`connection_presuppose.py`, `--presuppose-of`, 요청 `presupposeOnly`)로 보강한다. 사용자 「옛날꺼는 보강만」에 따른 것이다.
  - 공개 실행을 이어받아 전제 판정 → 존재 목표 → 그 문항만 추가·검토·고치기 → 새 문항만 의학 검토(`medical-presuppose`) → 선행 연결 순서로 돈다.
  - 기존 문항·과제·검토·의학 판정은 그대로다. 새 문항은 임상 충돌 기록을 더하지 않는다.
  - 결과 계약은 presupposeOnly 기록이 있을 때만 의학 검토를 「이전 검토 + 새 문항 검토」로 증명한다.
  - 검사: `tests/quizbank/test_connection_presuppose.py`.
  - 채우기 모드(`fill`, `docs/changes/2026-11-17-fill-recovery/`, 사용자 「얹기로 하자」·「11-16 네 편 복구해줘」): 이미 판정을 거친 판(처음부터 presuppose/1로 출제)은 다시 판정하지 않는다. 운영자 기록(`--fill`)이 적은 목표의 빈 원소에만 문항을 쓰고(`goals`), 지적과 함께 적은 공개 문항만 고치기 단계가 다시 쓴다(`rewrite` — 그 문항의 기록만 새로 시작). 기록이 없으면 그런 판은 지금처럼 거절한다. 자동으로 목표를 고르지 않는다.
/4의 새 실행(ledger `discriminations`, discriminate/1, `docs/changes/2026-11-16-reverse-discriminating/`, 사용자 「역방향도 넣자」)은 거꾸로 물어야 하는 목표에 역방향 목표를 만든다.
- `v4-discriminate-<k>`(목표 30개씩)가 전제 판정과 나란히 돈다. 판정 단위는 **그 강의의 학습 목표**다 — 지도 구조로 거르지 않는다(첫 판은 「균→범주→원소」로 박아 둬서 미생물 모양만 찾았다. 사용자 「역방향을 사실 정말 다양한 게 있을 수 있잖아」).
- 목표마다 `reversible`·역방향 단서(`cue`)·회상할 답(`answer`)·헷갈릴 다른 후보(`competitors`)·이미 거꾸로 묻는 문항(`asked_by`)·정방향 문항(`forward_by`)을 적는다. **`competitors`가 비면 거꾸로 묻지 않는다** — 문항 수를 지키는 자리가 구조가 아니라 이 판정이다(사용자 「문제가 너무 많아질까봐」).
- 치료제·검사 소견도 범위 안이다(사용자 「치료·검사도 넣기」).
- 아무도 거꾸로 묻지 않는 목표는 출처 `discrimination` 포인트 → `v4-supplement-normalize-discriminate` → 역방향 목표(관계 `RQD…`). component는 답 하나이고 소속은 강제하지 않는다.
- **역방향 목표의 빈자리는 범위 점검이 아니라 `discriminate.gaps`(그 목표로 쓴 문항이 있는가)로 정한다.** 정방향 문항이 같은 내용을 이미 답해서 범위 점검은 covered로 본다. 새 목표에 add 전 범위 점검을 부르지 않고 `blank_rows`를 쓴다.
- 발문이 답 쪽을 흘리지 않는 규칙은 add·검토·고치기 프롬프트가 지키고, 어긴 문항은 막지 않고 `report`의 `answerInStem`으로 센다. 학습 순서는 정방향 목표 → 역방향 목표(`REV-` 간선).
- 보강(presuppose-only/1)도 같은 실행에서 존재 목표와 역방향 목표를 함께 만든다. 검사: `tests/quizbank/test_discriminate.py`.
/4의 새 실행(ledger `answerLevel`, answer-level/1, `docs/changes/2026-11-26-answer-holds-the-link/`, 사용자 「가장 중요한 부분을 답으로써 물어보지 않고」)은 가장 무거운 연결이 답 자리에 오게 한다. 새 단계는 없다.
- 전제 판정이 발문이 사실로 준 **판단·다음 할 일**도 상위 연결로 적는다(증례의 자료는 전제가 아니고, 그 자료에서 나오는 결론은 전제다). 지시문만 바뀐다.
- 문항 검토가 문항마다 `off_level_exam_years`를 적는다: 그 문항이 근거로 든 족보(`current_exam`) 가운데, 족보 정답 선지가 말한 판단보다 잘게 바꿔 물은 연도다. 입력에 `exam_level`이 있을 때만이다.
- 조립이 등급표 `importance-basis/3`을 계산한다. 그 연도의 족보 줄은 점수에서 빠지고(근거는 적힌 대로 남는다), 다른 문항이 발문에 준 연결을 답으로 묻는 문항은 그 문항들의 최고 등급까지 오른다(규칙 `carries`, `v4.carried_by`: 전제 줄의 `recalled_by`와 존재 목표를 통째로 답하는 문항). `exam_exclusion`은 그대로 Optional이다.
- 접수는 선행 문항이 없다는 이유만으로 통합(integration) 문항을 빼지 않는다(첫 은행은 선행을 쓰지 않는다). 보충 정규화 입력에 포인트를 만든 문항(`origin_questions`)이 들어간다.
- manifest `answerLevel`(선택 키)이 없는 판은 이전 계산 그대로다. 보강·재배치·중복 재판정은 이어받는 판의 표시를 따른다. 검사: `tests/contracts/test_answer_level.py`.
/4 고치기는 같은 question_id로 다른 물음을 쓰지 않는다(`docs/changes/2026-11-23-fix-same-question/`). ID에 학습 기록이 이어지기 때문이다. 같은 물음 안의 셋(정답 교체·같은 범주 목록의 빠진 원소·줄이거나 나누기)만 답을 바꾸고, 검토는 다른 물음을 note의 「별도 문항: …」으로 남긴다. 지시문 규칙이며 코드는 막지 않는다. 검사: `tests/quizbank/test_fix_same_question.py`.
기존 /1 요청·완료 결과·동일 입력의 상한은 재요청/프로토콜 변경으로 초기화하지 않는다. 상세 계약·회귀 검사는 `docs/changes/2026-11-05-root-pipeline-guards/`에 있다.
초기 원본 지도에 기계적으로 확인된 참조/선행 오류가 있으면 첫 문항 정리에 오류를 함께 전달한다. 초기 원문은 보존하고 질문을 본 교정 지도는 derived다. 검수 전 선행 상태는 허용하되 최종 채택에는 실제 검수 근거를 요구한다.
새 실행 정책(2026-11-09 사용자 설계 결정, `docs/changes/2026-11-09-main-quiz-runner-pipeline/`)은 새 ledger가 `runPolicies`로 적는다.
- initial-correction-separate/1(「따로 세기」): 이 초기 교정은 보완 회차로 세지 않는다. 보완 3회는 언제나 보완에 쓴다.
- review-retry/1(「새 세션 1회 자동」): 두 경우에 그 원본 대조 단계만 새 세션으로 한 번 다시 돈다.
  - 같은 세션 되돌려주기 뒤에도 아무것도 판정하지 않은 경우
  - 마지막 회차 원본 대조가 임상 정리를 unknown으로 남긴 경우(맥락 검사 경로)
- 버린 단계는 `.retry-<단계>/`에 보관하고 지우지 않는다. 보완 횟수는 그대로다. 다시 포기하면 멈춘다.
- 이 재실행은 「중단/실패 호출은 자동 반복하지 않는다」의 예외다. 의심을 줄이려는 추가 검수가 아니다.
- 둘째 예외 transport-retry/1(2026-11-11 사용자 「오류가 나서 끊기고」, `docs/changes/2026-11-11-pipeline-resilience/`): /3·/4 단계 호출을 네트워크가 끊어 답이 오지 않았으면(`codex.network_failure`) 연결을 기다려 같은 입력으로 한 번 다시 부른다(`Stages._call`).
  - 단계당 한 번. 시간 초과·콘텐츠 거절·사용량 한도·검사 실패·둘째 끊김은 멈춘다. 추가·수정 회차와 판정 기록은 움직이지 않는다.
  - 끊긴 호출의 진단은 `.native/<단계>.net/`, ledger `transportRetries`에 남는다. 결과 manifest에는 들지 않는다.
- 정책이 없는 옛 ledger는 이어 해도 옛 규칙(초기 교정이 3회 중 1회를 먼저 소비)을 따른다.
- 수동 복구 도구(`runner/root_*_recovery` 등)는 정책이 있는 ledger를 거절한다(`require_legacy_ledger`).
`connection_recovery_v2`는 모델 호출이 완료됐으나 초기 수용 검사에서 실패한 source-only normalize의 input/raw/usage/원본/실패 ledger를 명시적 승인 범위에서만 재검증한다. 모델·DB를 호출하거나 내용·상한을 바꾸지 않고 이전 실패와 실행 지문을 보존한다. 중단 호출·후속 단계·누락/변조·반복 복구는 거절한다.
최초 문항 생성 프롬프트는 `../content/prompts/bank/bankPrompt.md`다.
2026-10-16 저녁 사용자 지시로 러너는 `--web-postprocess`를 사용한다. 아래 기존 전체 생성 경로와
구분하며, 웹 문항·해설을 보존하고 최초 원본·정답 검수 후 지적을 기록·게시한다. 별도 보기 풀·해설
작성과 자동 내용 수정 반복은 하지 않는다. 독립 포인트는 이미 완료된 동일 원본의 캐시만 재사용한다.
캐시가 없으면 웹 문항 색인을 쓰되 원본 전체 대조에서 목록 밖 누락을 확인한다. 색인을 독립 추출로
표시하지 않는다. 학습 구조는 기존 문항을 바꾸지 않고 앱에 필요한 연결만 수행한다.
웹 후처리에서는 정답 단위가 하나이고 answer와 정확히 일치하는 list만 basic으로 정규화한다.
문제·정답·출처·원본 파일은 보존하며 `format-normalization.json`에 형식 변경을 기록한다.
다른 형식 오류나 내용 지적을 이 규칙으로 통과시키지 않는다.
그 안의 「문항 품질 원칙」은 `generate.item_quality_guidance()`로 CLI 원본 검토·수정·
보강에 함께 전달한다. 공통 출제 원칙은 이 절에서 수정하며 CLI 지침에 별도 사본을 만들지 않는다.
CLI 프롬프트는 단계별 할 일·자료·판단 순서·검토·출력 계약을 먼저 전달한 뒤 이 공통 원칙을 붙인다.
정리기는 내용 보존·변환만, 독립 의학 검토는 정답의 정확성만 맡으므로 출제 원칙을 별도로 주입하지 않는다.

프롬프트 1.42 이상은 문항 우선 구조다. 웹은 원본 전체로 문항·선지·정답·출처 충돌만 작성한다.
CLI는 새 원본 전용 작업 폴더에서 독립 포인트를 추출한 뒤 실제 문항·원본·필요 회상 방향을
대조·보완한다. 목록 밖 누락과 목록 자체의 과분할·범위 오류도 검토한다. 내용 검수가 끝난 뒤
`question_first.py`가 별도 CLI에 개념도·회상 계획·선행 연결을 맡긴다. 연결은 문항 내용을
바꿀 수 없으며 모든 ID·최종 은행을 검증한다. 내용 지적이 남아도 최종 검수 뒤 학습 구조를 연결하고, 지적을 보존해 게시한다.
학습 가능한 구조 검증과 내용 검수 판정은 별도이며, 구조가 깨진 기술 실패는 게시할 수 없다.
사용자 후속 지시(2026-10-18): 신규 출제·검수는 정본 1.77의 첫 학습 순서 기준을 적용한다.
실제 선행 회상과 슬라이드 흐름으로 배열하며 개요 인용의 최솟값·회상 방향 이름으로 대신하지 않는다.
원본 검수는 기초 회상 누락과 순서 문제를 구분해 기록하고, 사후 학습 구조는 모든 문항의
learning_page와 실제 prerequisites를 작성한 뒤 연결된 후속 경로까지 재검토한다.
기존 한 번의 구조 작성 안에서 summary에 판단 근거·불확실성을 남기며 추가 모델 검수 단계를 만들지 않는다.
사후 회상 방향 목록은 연결된 최종 문항의 `retrieval_direction` 고유값으로 계산한다.
CLI 원문은 `learning-structure.raw.json`, 집계 차이와 적용 구조는 `learning-structure.resolution.json`에 보존한다.
문항 검수 단계의 빈 학습 구조는 내부 계약이며 서버의 기본 전체 검증은 계속 이를 거절한다.
1.41 이하의 기존 계획표·완성 은행 입력은 기존 경로로 읽는다. 1.42 재개 포인트는 동일 원본의
`independent-origin.json` 이력이 필요하며 웹 계획표를 독립 추출 결과로 대신 쓰지 않는다.
1.43 이상은 웹의 보기 풀 표도 받지 않는다. 새 초안 정리 뒤 `option_pools.py`가 실제 변형 가치가
있는 객관식에만 선택적으로 풀 후보를 작성한다. 고정 발문·정답·선지는 보존한다. 이후 모든 후보를
기존 해설·원본·정답 검수와 최대 3차례 수정에 함께 포함한다. 재개 시 풀을 다시 작성하지 않는다.
보기 풀 검수는 실제 후보 목록의 ID·내용 hash와 후보별 참·거짓·선택 기준 판정을 대조한다.
사이트의 웹 출제 버튼은 `points` 일감도 요청한다. `quizbank.independent`가 원본만으로 포인트를
미리 저장하며, 이후 `quizbank.run --points-cache-root`가 같은 PDF·족보·강의 범위의 완료 결과를
재사용한다. 출처 지문이 다르거나 비어 있거나 깨진 목록은 재사용하지 않는다.
독립 포인트의 상위 목표·대상 근거 쪽 연결만 어긋나면 원본 전용 CLI로 한 차례 복구한다.
목표·포인트의 내용·ID·순서·제외 기록은 보존하고, 다시 실패하면 멈춘다. 원문과 복구본·사용량을
별도 파일로 남기며, 이 근거 메타데이터 복구로 문항 수정·검수 잔여 횟수를 초기화하지 않는다.
누락·중복·없는 ID·변경된 내용의 기록은 완료로 세지 않는다. 후보별 기록이 없는 과거 풀 검토는
고정 선지를 사용한다. OX 해설 작성은 기존 채점 근거를 보존하며, 근거 없이 O/X만 있을 때 한 번 채운다.

수정 후 검수는 `incremental.py`가 같은 실행 안에서 문항별 판정을 재사용한다. 최초·재개 첫 검수는
전체를 수행하고, 이후 동일 문항·근거·검수 기준의 해설·정답·개별 설계 판정만 보존한다.
문항 전체·보기 풀·선행 참조·출처 충돌·PDF·족보·모델·프롬프트 변경은 관련 재사용을 무효화한다.
출제포인트 변경은 연결된 문항과 근거 쪽이 겹치는 문항의 원본 검수를 다시 수행한다.
작업 요약·과거 경고는 전역 대조에서 읽으며 정답·해설 검수의 재작성 근거로 쓰지 않는다.
원본 전체·모든 포인트·목록 밖 누락·문항 간 중복·충돌·Core 범위는 매번 다시 대조한다.
`tier_checks`는 매번 전체 문항의 실제 인출 단위와 학습목표·기출·강조·임상 중요성 근거 및 독립 심화 여부를 남긴다.
주변 세부사항에 중요도를 전이하지 않으며, Tier 불일치는 수정 대상으로 전달한다. 이 전역 판단은
개별 검수 캐시에 넣지 않는다. 등급 교정은 기존 오류·doubt·미시험 기록 보존과 독립적이다.
wrong·doubt와 후보별 검수 hash는 그대로 보존하고, 누락·깨진 판정은 재사용하지 않는다.
`review-reuse.jsonl`에 입력 hash·실제 재검수/재사용 ID·최초 판정 시각을 남긴다.
재사용은 수정 최대 3회 제한이나 최종 구조·전체 스키마 검증을 바꾸지 않는다.

| 단계 | 코드 | 역할 |
|---|---|---|
| 실행 | `run.py` | 정리·검증·검토·슬라이드 연결 |
| 정리 | `organize.py` | 응답을 `schema.py` 형태로 옮김 |
| 원본 독립 추출 | `question_first.py`·`prompts/points.md` | 원본만으로 목표·필수/확장 방향·근거 추출 |
| 보기 풀 작성 | `option_pools.py` | 가치 있는 후보만 선택적으로 작성 |
| 해설 작성 | `explain.py` | 원본에 근거한 선지·OX 해설과 오류 기록 |
| 검증 | `validate.py` | 구조·문항 계약 검사(과거 처리 경로는 오류 문항 제거) |
| 원본·문항 대조 | `web_audit.py` | 목록 밖 누락·방향 충족·설계·Tier·모든 후보 검토 |
| 외부지식 검토 | `review.py` | 정답 검토 결과를 표시 |
| CLI 수정·보완 | `repair.py` | 검증·원본·정답 지적에 따라 수정하고 재검수 |
| 사후 학습 구조 | `question_first.py`·`prompts/learning-structure.md` | 최종 내용 보존 후 개념도·회상 계획·선행 연결 |
| 근거 이미지 | `slides.py` | 인용한 PDF 쪽을 PNG로 생성 |
| 핵심 근거·족보 지면 | `evidence.py`·`slide_focus.py`·`jokbo_pages.py` | CLI가 최종 문항·정답과 원본을 대조해 기본 한 장을 선택하고 실제 족보 PDF 지면을 연결. 다시 고를 대상이 40개를 넘으면 40개씩 최대 3묶음 동시 |
| Main-Quiz 판 근거 | `root_evidence.py` | 판의 bank_snapshot·고정 원본에 위 함수를 그대로 적용. review-evidence/1 판은 문항 검토의 근거 쪽을 `authored`로 넘겨 그 문항은 다시 고르지 않는다. 정리본 족보는 쪽 머리 `연도 \| 교수 \| N번`으로 색인(모델 없음). 결과 `root-evidence/1` |
| Main-Quiz 선지 보기 | `root_choices.py` | 판의 단답·나열 문항에 덧붙일 오답만 40문항씩 받고(강의 밖 일반 의학 지식 허용), 독립 호출의 의학 검토 한 번(`choices-medical/1`)이 지적한 오답을 뺀 뒤 계약 검사 통과분만 `root-choices/1`에 담는다. 문항·판은 읽기만. 강의 PDF는 보내지 않는다. 좋은 오답이 없으면 건너뛴다. 2026-11-14 choices-merge부터 게시 직후 기본 실행은 `root_mcq.py`가 맡고, 이 모듈은 수동 명령으로만 남는다. 기존 판은 `python -m runner.root_choices --run-id <강의>`로 따로 돌린다(`docs/changes/2026-11-12-recall-choices/`). 묶음 3개·강의 `--workers`개가 함께 돌고, `--all-published --subject <과목>`은 이 PC가 게시한 그 과목 강의 전부(`docs/changes/2026-11-12-dedupe-published/`), `--missing`을 더하면 현재 판에 올린 기록이 없는 강의만 |
| Main-Quiz 선지(주관식 V·객관식 모드 공용) | `root_mcq.py`, `jokbo_pool.py` | 판의 basic·list·cloze·sequence 문항에 오답 풀을 12문항씩, 묶음 8개를 함께 받는다(한 응답이 300초를 넘으면 Codex가 처음부터 다시 받는다, `docs/changes/2026-11-24-main-quiz-speed/`). 출처는 같은 강의·다른 강의·족보(PDF를 코드로 읽음, 모델 호출 없음)·직접 작성. 표기 언어·병기·길이·단정 표현으로 티 나는 오답은 코드가 빼고, 마지막 독립 의학 검토(`mcq-medical/2`)가 선을 넘는 오답을 뺀다. 오답 수는 맞추지 않고 남은 오답이 하나라도 있으면 싣는다. 통과한 오답이 없는 문항만 이유를 주고 한 번 더. 결과 `root-mcq/2`(서버가 풀이마다 4~5개를 고름). 러너가 게시 직후 기본으로 부르고, 기존 판은 `python -m runner.root_mcq --all-published --subject <과목> --missing`(`docs/changes/2026-11-14-choices-merge/`) |
| Main-Quiz 순서 맞추기 판정 | `root_order.py`, `content/prompts/learning-links/order/judge.md` | 판의 나열 문항(단위 3~12개, 「항목: 값」 묶음 제외) 중 순서가 곧 내용인 문항을 Codex 한 번에 판정하고, 올바른 차례(단위 번호 순열)와 근거를 코드가 검사한 줄만 `root-order/1`에 담는다. 키워드 규칙은 쓰지 않는다. 문항·판·선지는 읽기만. 서버는 순서형 문항에 선지 대신 섞은 단계를 붙인다. 러너가 게시 뒤 선지 작성과 나란히 기본으로 부르고, 기존 판은 `python -m runner.root_order --all-published --subject <과목> --missing`(`docs/changes/2026-11-18-ordering-screen/`) |
| 공개 판 중복 재판정 | `connection_dedupe.py` | duplicates-only/1. 「중복만 다시 판정」 요청(`restart`+`replacePublished`+`duplicatesOnly`)에서 러너가 교체할 게시 실행을 `--duplicates-of`로 넘긴다. 이전 영수증을 하드 링크로 이어받아 근거 문항이 둘 이상인 목표만 커버 재판정하고 그 `duplicates` 묶음만 받아 새 판으로 다시 조립한다. 문항·검토·중요도·의학 검토는 그대로(`docs/changes/2026-11-12-dedupe-published/`) |

실행: `python -m quizbank.run --help`.
검사: `python -m pytest tests/quizbank`.
별도 로컬 연결 검토 묶음은 `python -m quizbank.connection_plan --help`를 따른다.
명시적 review/bank/sources만 읽고 새 출력 폴더에 검증·보고서를 만든다. 모델·서버·러너를 호출하지 않으며
기존 은행·검수·학습 상태를 변경하지 않는다. 계약은 `studyez_contracts/learning_links/`, 입력 안내는
`content/prompts/learning-links/README.md`, 검사는 `test_connection_plan.py`·`test_connection_report.py`다.
완료 표시는 로컬 묶음 작성 완료이며 의학 검수·공개·학습 완료가 아니다.
운영 실행·업로드는 `runner/bank.py`가 맡는다.
실제 실행 사본과 공통 프롬프트의 버전·hash는 각 CLI 출력 폴더의 `runtime.json`에 기록한다.
호출한 채팅의 작업 폴더나 Git 커밋만으로 실행 중인 배포 사본이 갱신됐다고 판단하지 않는다.

프롬프트 1.61부터 출제 시 `근거:` JSON으로 핵심·추가 참고·족보를 구분한다. 정리기는 이를
`authored-evidence.json`에 보존하고 문항 스키마·정답·해설에 섞지 않는다. 최종 문항의 발문·정답·출처가
유지되면 그 선택을 사용하며, 기존 문항·내용 수정분·새 보기 풀 후보만 CLI가 추가 대조한다.
인용 순서·키워드로 핵심을 대신하지 않는다.
1.62부터 그림·필기·동의 표현과 발문 조건으로 가능한 짧은 추론을 인정한다. 첨부 원본에서 충분한
근거를 못 찾으면 `evidence_sources.py`가 같은 과목·연도의 필기 폴더에서 찾은 다른 강의까지 CLI가
검색한다. 출제 때의 unresolved는 재사용하지 않는다. 전체 검색 뒤 미선정 원인과 검색 범위를 기록한다.
다른 강의 지면은 원본 run·파일명·SHA256·물리쪽을 가진 `slideFocus` v3로 저장하고, 선택된 이미지들만
해당 문제은행의 `bank_media`에 복사한다. 자기 강의의 쪽 번호 목록에 다른 강의 쪽을 섞지 않는다.
`exam_focus.py`는 강의 근거가 없고 족보로 확인된 문항의 실제 족보 이미지를 대조해 최소 핵심을
선택한다. 강의 PDF에 첨부된 기출도 출처를 구분해 연결한다. `validation.evidenceResolution`은
문항 hash와 족보 핵심/근거 일부 부족/자료 충돌/근거 미확인/판정 어려움을 저장하며 학생 화면에 표시한다.
`validation.slideFocus`는 문항 내용 hash와 지면별 선택 근거를 보존하며, 한 장으로 충분하지 않은
연계 문항만 여러 장을 선택한다. 실제 근거를 못 찾으면 unresolved로 남긴다. `validation.jokboPages`는
첨부한 족보 조각의 연도·문항 번호와 절단기 원본 PDF 쪽을 매칭한다. 문항·정답·검수 등급은 바꾸지 않는다.

출제포인트 수와 문항 수는 일대일로 맞추지 않는다. 원본 대조는 목표의 등장과 방향별 실제 시험을
분리해 기록하고 필수 누락·확장 제안을 구분한다. 수정은 기존 문항 보완을 우선하며, 추가 문항에는
독립 목표·기존 문항 수정으로 해결하기 어려운 이유·필수/확장 판단을 남긴다. 수정 summary에 문항 수
증감과 근거를 적고 실제 추가·수정·삭제 ID는 `changes.json`으로 대조한다. 문항 감소 자체가 통과 기준은 아니다.

스키마·검증의 정본은 `studyez_contracts/bank/`의 의존성 없는 모듈이다.
`schema.py`·`validate.py`는 이를 재공개한다. 관리자 수정과 생성 결과에 같은 검증을 적용한다.

## 유지할 계약

- `validate_dropping`은 문항 ID에 귀속되는 오류만 해당 문항 제거로 처리한다.
- 제거된 문항의 선행 관계를 정리하고 다시 검사한다. 전역 구조 오류는 전체를 막는다.
- 제거 원문·이유는 `validation.dropped`, 제거 전 은행은 `bank.raw.json`에 남긴다.
- 외부지식 검토는 정답을 몰래 바꾸지 않고 표시로 전달한다.
- 프롬프트 1.29 이상은 최초 검수 후 수정·보완과 재검수를 최대 3차례 수행한다(검수 최대 4회).
  wrong·검토 누락·구조 오류·실제 지식 누락은 수정 대상이며, doubt만 남으면 주석으로 완료한다.
  원본·해설 검수의 문항별 doubt도 정답 열람 시 보이는 검토 주석에 함께 보존한다.
  원본 대조나 정답 검토를 생략하면 검수 완료로 처리하지 않는다.
  `bank.before-repair.json`, `repairs.json`, `repair/<차례>/`에 수정 전후와 근거를 남긴다.
  확실한 오류·실제 누락이 남으면 CLI 기록·문항 검토 표시를 보존하고 게시한다.
  validation.pass나 원본·정답 검수 판정을 통과로 바꾸지 않고 publication으로 학습 가능 여부를 구분한다. 웹 대화로 수정 요청을 보내지 않는다.
  상한을 우회하는 반복 재실행이나 의심 0건을 얻기 위한 추가 검수는 하지 않는다.
  JSON 스키마를 읽을 수 있으면 의미 검증 오류가 있어도 원본·정답 검수를 함께 수행해
  한 번의 수정에 전체 지적을 전달한다. 스키마 오류가 있는 입력은 먼저 CLI가 복구한다.
  `--max-repair-rounds`는 복구 시 남은 횟수를 0~3회로 제한한다. 재개 기록에 남은 횟수를 보존한다.
  이 대화의 에이전트가 문항 내용이나 검수 등급을 직접 수정하는 우회 복구는 사용하지 않는다.
- 출처 충돌은 합친 문항과 충돌 기록으로 보존한다.
- 웹 이어쓰기에서 같은 ID의 문항 블록이 정확히 반복되면 한 번만 정리하고 반복 ID·경고를
  남긴다. 완료 표시·Markdown 외곽 표시는 비교에서 제외하되, 문항·정답·근거가 다른 반복은 중단한다.
- 자료 밖 내용은 `EXT`·`external_knowledge`로 표시한다.
- 과거 형식도 읽을 수 있어야 한다. 프롬프트 변경만으로 옛 은행을 무효화하지 않는다.
- 러너·quizgen을 import하지 않는다. 러너가 하위 프로세스로 실행한다.

결정 배경은 [변경 전 기록](../docs/archive/2026-10-06-originals/quizbank/CLAUDE.md)에 있다.

프롬프트 1.63 / JSON 3.2는 중요도 Core·Important·Optional과 문항 advanced boolean을 분리한다.
Core는 실제 학습목표·해당 교수 기출·올해 출제 예고(명시·암시), Important는 교수 일반 강조·필기자 중요 표시·구체적인 임상 중요성, 그 외는 Optional이다.
importance는 tier의 수치 표현(5/4/2)이며 심화만으로 중요도·목표 숙련도를 높이지 않는다.
새 생성·원본 대조·수정은 공유 문항 품질 원칙을 사용한다. 옛 Advanced 등급은 읽기 호환에서
중간 우선순위로만 표시하고 심화로 추정하지 않으며, 원본 재분류가 이를 최종 교정한다.
현재 정본은 1.77이다. 최상위 사용자 표기는 Must-Know이며 기존 저장 값 Essential과 호환한다. 교수의 직접·간접적인 필수 지식 강조·올해 출제 예고를 모두 Must-Know로 인정한다. “이 정도는 알아야겠죠?”, “시험에 내기 좋겠다”, “알고 있는 게 좋을 것 같아요”를 Core·Important로 구분해 낮추지 않는다. CLI basis의 exam_hint·must_know_implied는 Must-Know, note_emphasis는 Important 근거다. 필기자 표시를 교수의 출제 예고로 추정하지 않는다. 임상 적용 가능성만으로 Important를 부여하거나 누락 보완 필요성만으로
Core로 올리지 않는다. Core의 학습목표·기출·출제 예고 회상 충족과 Important·Optional을 포함한 전체
은행의 내용 충족은 구분해 검토한다. 단계별 지침은 이 공통 기준을 완화하지 않는다.
1.72의 공통 원칙은 중요한 기초 연결과 세부 연결의 실제 회상을 구분한다. 원본 추출·전체/증분
검수는 제공된 관계와 시험한 관계, 족보의 연결·왜곡 지점을 기존 target·note에 기록한다.
사후 학습 구조는 실제 기초 문항만 선행 연결하며 내용 보존·수정 상한·기존 은행 호환 계약을 유지한다.
1.73의 2.4는 이를 과목 공통의 출제 철학으로 설명한다. 좋은 문항·정답·필요한 이유·후속 연결의
예시는 설계 기준이며 해당 과목·주제를 실제 출제 범위에 추가하는 지시가 아니다.
1.74는 철학과 네 예시를 「문항 품질 원칙」 맨 앞의 독립 최상위 절로 옮겼다. 목표 선정·설계·
누락 판단·검수가 여기서 출발하며, CLI도 기존 공통 원칙 추출 경로로 같은 절을 전달받는다.
1.75는 `lectureScopes.json`의 제목·올해 원본 접두어가 일치하는 중추신경계 두 강의에서만
원래 회색 본문을 시험 범위에서 제외한다. 필기자의 회색 주석과 구별하며, 제외 내용을
누락 보완·기초 문항으로 되넣지 않는다. 웹과 CLI가 같은 강의별 범위를 사용한다.
