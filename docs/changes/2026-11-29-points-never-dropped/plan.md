# 구현 계획 (승인 전) — importance-first/1

[spec.md](spec.md)의 R1~R11을 네 PR로 나눈다. 브랜치 `claude/points-never-dropped`, worktree `../Study_EZ_points-kept`.
PR은 Draft로 열고 push는 모은다. master 병합은 API·웹 배포이므로 PR마다 사용자 승인을 받는다.
러너 설치본 갱신과 운영 요청은 러너 담당 세션 하나가 한다. 운영 판을 바꾸는 4단계는 별도 승인이다.

순서의 이유: 1단계가 피해(중요 문항 탈락)를 멈추고, 2단계가 비용을 줄인다. 1단계는 지시문을 건드리지 않아 가장 빨리 나갈 수 있다.

## 0. 시작 전 확인 (코드 변경 없음)

- **자리 규칙의 형식 제약.** 지금 문서 형식은 문항을 목표에 걸 때 「지도 관계」를 거친다(`assessment_raw` → `_compile` → `mappings`의 `tested_relation_ids`).
  범위 점검 배치(B)가 2차 범위 43개를 놓친 것도 이 때문이다: 답한 구성요소가 있어도 범위 점검이 관계를 적지 않았거나, 그 관계가 지도 검사에서 supported가 아니면 걸리지 않는다.
  R7의 2~4번은 관계 없이 거는 길이므로, 문서·검증·서버가 관계 없는 배치를 받아들이는지 먼저 읽는다. 43개가 어느 조건에서 막혔는지도 센다.
- **서버의 결과 검증.** 서버가 게시 때 `validate_result`를 다시 돌리면 API가 러너보다 먼저 새 규칙을 알아야 한다. 배포 순서를 정한다.
- **선지 단계 구조.** 러너의 선지 작성(`mcq/`, `root_mcq`)이 게시 뒤 어떻게 시작되는지, 객관식 모드 작업(HungryPotato01)이 어디를 바꾸는 중인지 읽고 그 세션과 조정한다.
- **등급 계산의 입력.** 잠정 등급에 필요한 것(근거, 필기 프로필, 전제 목록)이 추가 출제 앞에서 모두 있는지 확인한다.

**멈춤 조건:** 관계 없는 배치가 문서 형식을 바꿔야만 되면(학습 기록·서버 스키마에 닿으면) 사용자와 다시 정한다.

### 0단계 결과 (2026-11-30) — 멈춤 조건에 걸렸다

- 학습 문서 검증(`studyez_contracts/roots/validate.py:124-131`)은 과제마다 「그 목표의 지도 관계 중 하나 이상을 묻는다」는 연결(mapping)을 요구한다.
  옛 형식 컴파일(`source_assessment.py`)은 지도 검사가 supported라고 한 관계만 물을 수 있게 한다. 서버는 이 연결로 「이미 본 관계」를 센다(`routes/root_learning.py:1138`).
- 그래서 관계 없이 거는 길(spec R7의 3·4번)은 지금 형식에 그대로는 들어가지 않는다.
- 형식 안에서 되는 것(`place_sim.py`, 66편, 판정이 모두 ok인데 자리 없던 Important 이상 205개):
  검토·범위 점검 근거가 가리키는 목표에 supported 관계가 있어 걸 수 있는 것 152개(74%),
  후보 목표는 있으나 그 목표의 관계가 지도 검사를 통과하지 못한 것 49개, 후보 목표가 없는 것 4개.
- 숨은 관문이 하나 더 있다: **지도 검사가 관계를 supported로 보지 않으면 그 관계 위의 문항은 과제가 못 된다.**
- 피부근염은 11-26 재현 세 번의 결과(`C:\sez\al\dm*`)로 줄기 연결 비율을 쟀다(measure.md 7절). RA는 `C:\sez\if\ra`에서 현재 master로 재생 중.

## 1. PR-A: 조립은 빼지 않는다 (R7, R10 일부, R11의 규칙 키)

지시문 변경 없음. 새로 출제하는 판에만 적용된다.

- `studyez_contracts/roots/recall_units.py`: 모양 판정을 정답 판정에 덮어쓰지 않는다(새 규칙에서만. note는 잇는다).
- `studyez_contracts/roots/generation_v4.py`
  - `_compile`·`make_document`: 판정으로 건너뛰지 않는다. 정답 지적 문항은 자리는 주되 커버에는 세지 않는다.
  - 자리 순서 1~4(R7)와 문항별 기록. 4번의 문항 전용 목표는 조립 뒤 정해진 계산.
  - `flagged`·`unserved`·`emptyPoints` 계산, I1·I3 검사.
  - `pipelineRule` 키로 새 규칙을 고르고 키 없는 결과는 지금대로 검증.
- `quizbank/connection_generate_v4.py`: 늦은 보충 호출을 새 규칙에서 건너뛴다(R8). 그 밖의 단계는 그대로.
- 서버 `server/app/root_learning/review_notes.py`: 정답 흠만 학생용 `reviewOpinion`으로. 웹 `RootSolve.tsx`: 해설 아래 「검토 의견」.
- 관리자 `routes/root_generation.py::build_report`, `RootGenerationPanel.tsx`: 흠 문항·과제 아닌 문항·빈 포인트 목록.
- 검사: `tests/contracts`(모양 지적·정답 지적·자리 없음·선행 탈락·중복 각각, 옛 결과 그대로 통과), 격리된 로컬 DB로 `server/tests`, `web/tests`, 답 화면 미리보기.
- 저장된 결과 66편에 새 조립만 다시 돌려 센다: 과제가 아닌 Important 이상 0, 자리 순서별 개수.

→ **병합 승인 요청.** 병합 뒤 러너 재설치.

## 2. PR-B: 중요도 먼저 (R1~R6, R8, R10 나머지)

- 잠정 등급(R1): `studyez_contracts/bank/importance.py`의 계산을 추가 출제 앞과 뒤에서 부르는 얇은 함수. 줄기 올림 포함.
- 범위 점검(R2): `missing_components`가 「안 물음」만 돌려준다. 「일부」는 범위 점검의 `reason`이 아니라 판정 칸으로 구분해야 하므로
  `v4/coverage.md`의 `location` 값에 `partial` 하나를 더한다(지금은 `missing`에 섞여 있다).
- 존재·역방향(R3): `presuppose.records`·`discriminate.records`가 잠정 등급을 받아 목표를 만들지 정한다.
- 추가 출제(R4): `v4/add.md`에 「빈 칸마다 먼저 근거를 찾고, 근거가 있는 칸에 쓴다. 쓰지 않은 칸은 skipped에 사유와 함께 적는다」와 출력 칸 `skipped`.
  금지 문장은 더하지 않는다. 코드가 잠정 Optional을 `skippedGaps`로 옮긴다. `ADD_LIMIT` 1.
- 검토(R5): `v4/item-review.md` 출력에 `fix_kind`(`stem`/`layout`/`split`/`none`) 한 칸. 모양 규칙 본문은 그대로.
- 수정(R6): 대상 고르기(`batch_body`), 종류별 성공 조건 검사와 되돌림(`fix_round`), 재검토는 정답이 바뀐 문항만. `FIX_LIMIT` 1.
  `v4/fix.md`에 종류별로 무엇을 바꾸는지 한 단락.
- 기록(R10): `provisionalTiers`·`skippedGaps`·`authoredShare`.
- 나누기(R6-2): 새 단계 `v4-split`과 지시문 `v4/split.md`, 출력 형식, 묶음 확인(`check_split`), 새 ID 배정, 근거·포인트 물려주기,
  선행 옮기기, 나눈 문항의 검토 1회. 결과 검증이 「새 ID는 추가 출제나 나누기에서만 생긴다」를 받아들이게 한다.
- 중복 선행 옮기기(R6-3): 추가 출제 뒤 범위 재판정이 낸 중복 묶음으로 딸린 문항의 선행을 바꾼다(검토 앞).
- 검사: `tests/contracts`·`tests/quizbank`. 저장된 수정 858건에 R6 조건을 걸어 해로운 3건이 걸리는지.
- **재생**: 261123_05·261124_02를 러너 `_generate`부터(짧은 경로 사본). spec 「받아들이는 기준」 전부와 단계별 시간·문항 수를 measure.md에 덧붙인다.

→ **재생 결과를 보고 병합 승인 요청.** 지시문이 바뀌므로 출제 결과 몇 문항을 함께 보인다.

## 3. PR-C: 선지 작성을 파이프라인 안으로 (R9)

0단계의 조정이 끝난 뒤에 쓴다. 지금 아는 것만 적는다.

- 수정이 끝난 뒤 Important 이상 문항의 선지 작성을 임상 맥락·의학 검토와 나란히 시작, 끝나야 게시.
- Optional 선지는 게시 뒤 한가할 때. 실패한 문항은 주관식으로 게시하고 목록에.
- 진행 표시(#283)의 단계 목록 갱신.

→ **별도 PR. 병합 승인 요청.**

## 4. PR-D와 운영 적용: 공개판 다시 조립 (R11)

> **하지 않는다(사용자 2026-11-30: 「이미 지나간 문제는 안 고쳐도 돼. 다시 안 볼 듯」).** 감염과 면역 공개판은 그대로 둔다. 아래는 기록으로만 남긴다.

- `quizbank/connection_replace.py`에 저장된 판정만으로 R7을 적용하는 모드, 서버 재시작 요청 칸, 러너 분기.
- 검사: 공개판 사본 2편을 로컬 DB에 올려 다시 조립 → 옛 과제 전부 승계, 등급 불변, 새 과제 수가 1단계 숫자와 일치.
- 운영: 먼저 261124_02·261123_05 두 편. 라이브에서 DM-Q033·RA-Q080이 과제이고 사용자 기록이 그대로인지 확인한 뒤 나머지를 묶음으로.
- 되돌리기: `root_control.revision`을 앞 판으로.
- 제자리 수정을 거친 판(11-24·25·26)의 저장 결과가 검증을 통과하는지 먼저 센다. 통과하지 못하면 그 판들의 방법을 따로 정한다.

→ **적용 범위와 시점은 사용자 승인.** 과제가 늘어 학습률이 내려가 보이는 것은 공지와 함께.

## 건드리는 파일

| 영역 | 파일 |
|---|---|
| 계약 | `studyez_contracts/roots/generation_v4.py`·`recall_units.py`·`presuppose.py`·`discriminate.py`·`generation_v3.py`(상한), `studyez_contracts/bank/importance.py` |
| 생성기 | `quizbank/connection_generate_v4.py`·`connection_replace.py`·`connection_batches.py` |
| 지시문 | `content/prompts/learning-links/v4/add.md`·`item-review.md`·`fix.md`·`coverage.md` (PROVENANCE 갱신) |
| 러너 | `runner/connection_generation.py`, 선지 단계 |
| 서버 | `server/app/root_learning/review_notes.py`, `server/app/routes/root_generation.py`·`root_learning.py` |
| 웹 | `web/src/bank/RootSolve.tsx`·`RootGenerationPanel.tsx`, `web/src/types/rootLearning.ts` |
| 문서 | README 「한 장 그림」, `docs/pipeline.md` (도는 모양이 바뀐다) |
| DB | 스키마 변경 없음(0단계에서 확인) |

## 아직 모르는 것

- 관계 없는 배치가 지금 문서 형식에 들어가는지(0단계).
- 추가 출제 지시문이 「근거 먼저」를 얼마나 지키는지(2단계 재생).
- 줄어드는 시간. 재생 2편으로 잰다.
- 선지 단계를 옮기는 일의 크기(0단계).
