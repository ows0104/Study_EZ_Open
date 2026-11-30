# Main-Quiz 생성 구조 간소화 (root-generation/5) — 구현 계획

구현 승인: 사용자 2026-11-30 「v5 핵심부터 단계로 내자.」 이 계획은 **핵심**(1단계)의 구현 범위다. 보강 1·2는 순서와 자리만 적는다.

## 단계

| | 내용 | spec |
|---|---|---|
| **핵심** | 족보 색인을 받은 최초 출제 → 지도 정리 → 범위 판정 1회 ∥ 지도 확인 1회 ∥ 검토 1회 → 임상 맥락 판정 1회 → 조립 → 의학 검토 → 공개 | R0·R1·R2·R6·R7·R8·R9·R11 |
| 보강 1 | 족보 대조, 족보·교수가 짚은 쪽 채우기, 정답 고치기 | R3·R4·R5·R6-2 |
| 보강 2 | 전제·역방향 판정과 거르기, 줄기 올림, 순서 간선 | R4-2 |

보강은 공개된 /5 판에 새 문항을 더하고 등급을 다시 매긴다. 기존 문항의 글과 ID는 바꾸지 않는다. 공개판 교체라 그때마다 사용자에게 묻는다.

## 조사로 바뀐 점 (spec에 반영함)

1. **조립은 /4의 것을 그대로 쓴다.** 공개 문서 검증(`roots/validate.py`·`learning_links/validate.py`)은 과제마다 관계 대응, 포인트마다 범위 결과가 서로 맞아야 통과한다.
   `v4.assemble`은 목표마다 범위 판정 한 줄, 지도 확인 전체, 맥락 판정을 요구한다. 그래서 핵심에는 **범위 판정 1회**(spec의 「포인트 점검」이 이것이다)와
   **지도 확인 1회**, **임상 맥락 판정 1회**가 남는다. 재판정·맥락 수선은 없다.
2. **공개 문서의 `generation_policy`는 `root-generation/4`로 둔다.** 서버의 과제별 학습 상태·기록 승계·문서 검증이 그 값에 걸려 있고 문서 모양이 같다.
   판 이름 `/5`는 packet과 manifest(`pipelineVersion`)에만 쓴다.
3. **요청은 새 파이프라인 이름 `map-tree/4`로 한다.** 서버는 생성 판을 저장하지 않고 `pipeline` 이름에서 유도한다(`map_tree.derive_packet`).
4. **결과 검사는 /3의 증명 검사(`v3.check_result`)에 /5용 설정을 주어 쓴다.** manifest 키 모양을 /4와 같게 낸다(`addRounds: 0`, `fixes: []`, `placement: review-relations/3` …).
   서버의 「검토 의견」과 관리자 보고가 읽는 칸이 그 키들이다.
5. **실행 틀은 /3·/4 모듈에서 불러 쓴다**(`Stages`, 묶음 실행, 접수, 입력 만들기). spec R11의 「/2~/4 실행 모듈을 import하지 않는다」는 핵심에서 지키지 못한다.
   틀을 공용 모듈로 옮기는 일은 보강 2 뒤의 정리 작업으로 둔다.
6. **단계 이름은 `v5-<종류>`**. 지시문은 `v5/` → `v4/` → `v3/` 순으로 찾는다. 핵심에서 새로 쓰는 지시문은 최초 출제 과제문 하나다. 나머지는 /4 지시문을 그대로 읽는다.
7. **새 모듈 파일이 생기면 진행 중인 /4 실행의 identity가 바뀐다**(`connection_generate.identity`가 `connection_*.py`를 해시한다). 러너 설치본을 바꿀 때 돌고 있는 /4 실행이 없어야 한다.

## 변경 범위·대상 파일·순서

1. **계약** `studyez_contracts/roots/`
   - `map_tree.py`: `PIPELINE4 = 'map-tree/4'`, `FORMAT4`, `GENERATION_POLICY4 = 'root-generation/5'`, `FORMATS`·`WITH_BANK`, `check_outputs`·`check_front`·`derive_packet`의 /4 갈래에 /5를 같은 모양으로.
   - 새 `generation_v5.py`: `POLICY`, 족보 색인(`exam_index(text)` — `EXAM_PAGE`·`EXAM_HEADER`·`REFERENCE_MARK`로 문항 줄을 만든다), `validate_result`(= `v3.check_result` + /5 설정), `OUTPUTS`는 /4 것을 가리킨다.
   - `automation.py`: `validate_result`의 두 갈래(생성 packet, 서버 packet)에 /5.
2. **생성기** `quizbank/`
   - 새 `connection_generate_v5.py`: `run(packet, out, model, invoke, resume=None)`. 접수 → 지도 정리(+구조 교정 1회, 관계 결함은 경고) →
     `judgments`로 범위 판정·지도 확인 → 검토 1회(묶음 40, 고치기 없음) → 인용 쪽 맞춤 → 맥락 판정 1회 → `v4.assemble(placement='serve')` → 의학 검토 → manifest → 검증.
     ledger 정책 스위치는 두지 않는다. 사람이 뺀 문항(`operator-exclusions.json`)과 재개(`--resume`)는 /4와 같은 뜻이다.
   - `connection_generate.py`: `run()`에 /5 갈래(`is_v2_source` 갈래 앞).
3. **러너** `runner/`
   - `root_native_json.py`: `STAGED`에 `v5-`, 지시문 찾기 `v5 → v4 → v3`, 스키마·검사 갈래가 `v5-`를 /4처럼 읽게, `normalize` 지시문 선택과 `validate_all`·`main`의 판 목록에 /5.
   - `root_front.py`: `map-tree/4`를 /4 자산으로 돌리되 은행 작업 폴더에 `exam-items.json`(R0)을 넣고 과제문을 `map-tree/bank-task-v5.md`로. `early_normalize`가 /5 입력을 만들게.
   - `connection_generation.py`: 회차 키·옛 결과 치우기의 판 목록에 /5.
   - `status_phases.py`: `v5-` 단계 이름의 진행 표시.
4. **지시문** `content/prompts/learning-links/`
   - 새 `map-tree/bank-task-v5.md`: /4 과제문에 R2를 더한다(족보 문항마다 그 판단을 답 자리에, 대비 쌍의 반대편, 사슬의 연결마다 한 번씩). 족보 근거는 지금처럼 `question_importance`의 `current_exam` 줄로 적는다
     (`exam_items` 출력 칸은 접수 스키마를 바꿔야 해서 보강 1에서 족보 대조와 함께 넣는다. 핵심의 족보 등급은 이 자기 신고 줄로 매긴 잠정값이다).
   - `v5/PROVENANCE.md`: 어느 지시문을 어디서 읽는지.
5. **서버** `server/app/`
   - `routes/root_generation.py`: `pipeline` 허용값에 `map-tree/4`, `build_report`의 판 갈래에 /5(/4와 같은 칸).
   - `routes/prequiz_jobs.py`: 일감 묶기 허용 목록에 `map-tree/4`.
   - `auto_request`의 기본 파이프라인과 웹의 `NEWEST`는 **이 PR에서 바꾸지 않는다**(D7). 오늘 강의는 요청 스크립트로 `map-tree/4`를 지정한다.
6. **검사**
   - 새 `tests/quizbank/test_root_generation_v5.py`: /4 합성 검사의 `Model`을 본떠 끝까지(조립·`validate_result`) 돈다. 추가·수정·보충 단계가 불리지 않는지, 과제가 아닌 문항이 병합뿐인지.
   - 새 `tests/contracts/test_generation_v5.py`: 족보 색인(머리말·참고 기출·정답지 쪽), `derive_packet`의 /5.
   - `tests/runner/`: `v5-` 단계 이름 → 지시문·스키마, 앞 단계가 `exam-items.json`을 넣는지.
   - `server/tests/`: `map-tree/4` 요청·일감 묶기·보고.
7. **문서**: `quizbank/CLAUDE.md`, `runner/CLAUDE.md`, `server/CLAUDE.md`에 /5 한 문단씩. `docs/map.md` 표 한 줄.

## 검사 명령과 성공 조건

```powershell
python -m pytest tests/contracts tests/quizbank tests/runner -q
```

```powershell
cd server; $env:PYTHONPATH='..'; .\.venv\Scripts\python.exe -m pytest tests -q
```

- 새 검사와 기존 검사가 통과한다. 기존 실패가 있으면 master에서도 실패하는지 따로 확인해 구분한다.
- F821(이름 오류) 검사: `python -m ruff check --select F821 quizbank runner studyez_contracts server/app`.
- **로컬 실제 실행 1편**(게시·서버 호출 없음): 재생 틀(`C:\sez\if\run_dm_b.py`)에 `pipeline: map-tree/4`를 준 사본으로 피부근염(261124_02)을 앞 단계부터 조립·검증까지 돈다.
  오늘 강의는 아직 서버 packet이 없어 로컬로 먼저 돌릴 수 없다. 성공 조건: `validate_result` 통과, 추가·수정 단계 0회, 과제가 아닌 문항 = 병합뿐. 문항 수·시간을 measure.md에 적는다.
- 그 뒤 오늘 강의 7편: spec 「받아들이는 기준」.

## 위험·복원·승인할 범위

- **복원**: 새 판은 `map-tree/4` 요청에만 열린다. 기본 요청·자동 요청·기존 실행은 `map-tree/3`(/4) 그대로다. 문제가 있으면 요청을 `map-tree/3`으로 하면 되고, 코드는 PR revert로 되돌린다.
- **서버 배포**: master 병합이 API·웹을 자동 배포한다. DB 스키마 변경은 없다.
- **러너**: 병합 뒤 새 설치본이 필요하다. 설치본 교체와 러너 켜기는 사용자가 정한다. 교체 때 돌고 있는 /4 실행이 없어야 한다(위 7).
- **따로 묻는 것**: ① 오늘 강의 7편의 `map-tree/4` 요청(학생 공개) ② 새 요청의 기본 판 전환(D7) ③ 보강 판으로 공개판 교체.
- **위험**: 핵심의 족보 등급은 자기 신고 줄에 기댄다(보강 1 전까지). 최초 출제가 빠뜨린 족보 문항은 핵심 판에 없다. 지도 관계에 못 붙는 문항은 /4의 마지막 자리 규칙으로 놓인다 — 범위 판정이 한 번뿐이라 /4보다 그 길을 타는 문항이 늘 수 있다(실제 실행에서 센다).
- **모델 사용**: 로컬 실제 실행 1편은 Codex 사용량을 쓴다(피부근염 /4 재생이 호출 시간 81분이었다).
