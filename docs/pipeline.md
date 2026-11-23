# 현재 파이프라인 도식

Main Quiz는 강의 원본에서 CLI로 출제하는 뿌리 학습(root generation), Pre는 quizgen 예습 카드다.
2026-11-23 origin/master 기준이다.

- **Main Quiz**: 관리자가 강의 패널의 「Main Quiz 만들기」를 누르면 시작된다.
  - 요청은 언제나 `map-tree/3` 앞 단계 → `root-generation/4` 생성이다.
  - 강의에 등록된 올해 필기(S1)·족보(S2, 있으면) PDF를 러너가 Codex CLI로 출제한다.
  - ChatGPT 웹 답을 거치지 않는다. 버튼 하나와 「내 계정에만 공개」 체크박스 하나뿐이다(`docs/changes/2026-11-11-main-quiz-one-button/`).
- **Pre**: 예습 링크를 저장하면 서버가 `pre` 작업을 자동으로 접수한다. 자동 접수는 하루 상한 `JOB_AUTO_DAILY_CAP`(12)을 쓴다.
  - Main Quiz는 자동 접수하지 않는다. 버튼 요청만 받는다.
- **이전 Quiz Bank**: ChatGPT 웹 답 → bank 정리·검증 경로다. 지금은 새로 요청하는 길이 없고, 옛 판의 이어 하기·복구만 남아 있다(5절).
- **quizgen Main 생성**: 2026-10-06부터 중단했다. 카드·덱·학습 기록은 보관한다.

아래는 운영 러너를 통한 흐름이다. 직접 CLI로 생성하면 서버의 작업 큐를 건너뛴다.
Spotter의 사진 자료 관리는 별도 흐름이다.

## 1. 전체 흐름: 서버가 접수하고 로컬 PC가 생성한다

```mermaid
flowchart TD
    P["Pre: 작년 필기 연결 + 예습 대화 링크 저장"] --> Q
    B["Main Quiz: 관리자 「Main Quiz 만들기」<br/>등록된 S1 올해 필기 · S2 족보"] --> Q
    Q["서버 작업 큐<br/>pre / bank(root generation)"] --> R["로컬 runner agent<br/>작업 수신 · 진행 보고"]
    R --> G["quizgen<br/>Pre 카드 생성"]
    R --> K["앞 단계 + root 생성기<br/>Main Quiz 출제 · 검토"]
    G --> D["덱 빌드 → 업로드 게이트"]
    K --> U["결과 PUT → 서버 재검증 → 게시"]
    D --> F["R2: PDF · 이미지 · Anki 파일"]
    D --> S["서버 DB: 문항 · 검토 결과 · 작업 상태"]
    U --> F
    U --> S
    F --> W["웹: 자료 열람 · 문제 풀이"]
    S --> W
    W --> L["서버 DB: 학생 학습 기록"]
```

- **로컬 PC**: 자료 탐색, PDF 처리, GPT 호출, 산출물 생성을 한다. PC가 자거나 러너가 꺼지면 생성이 멈춘다.
- **서버**: 작업 큐, 권한 확인, 원본 고정, 결과 재검증, 문항·학습 기록 저장, 파일 접근 URL 발급을 맡는다.
  - 서버는 생성기를 import하지 않는다.
- **R2**: 파일을 저장한다. 러너는 서버가 발급한 서명 URL로 파일을 직접 주고받는다.
- **웹**: 관리자 요청·검토와 학생 풀이를 맡는다.

GPT 호출은 `studyez_llm/codex.py`를 공통으로 쓴다. 기본 모델은 `gpt-6.1-sol`이고, 설정은
[GPT 실행 설정](quizgen.md#gpt-실행-설정)에 있다. Main Quiz는 강의별로 `runs/model-overrides.json`에
지정하면 그 일감만 다른 모델(`claude-…`는 Claude Code CLI)로 돈다([runner 안내](../runner/CLAUDE.md)).

## 2. Pre-Quiz: 카드 생성·검증·배급

```mermaid
flowchart TD
    P["Pre 입력<br/>작년 필기 PDF · 예습 대화"] --> PP["자료 준비 → 예습 설명본 · 교수 확인<br/>→ 출력 계약 · 프롬프트 조립<br/>→ 반드시 알아야 할 항목"]
    PP --> A["검토 문서 작성 · 승인본 확정"]
    A --> C["GPT 카드 생성"]
    C --> V["코드로 구조·규칙 검사<br/>→ 정답 누출 수선"]
    V --> T["독립 GPT 재현 검사<br/>정답 없이 풀고 원래 카드와 비교"]
    T --> X["불일치 카드 수선 · 수정 카드 재검사<br/>설정된 횟수 내 반복"]
    X --> N["정답 누출 재확인"]
    N --> O["덱 빌드<br/>Anki · 웹 문항 · 이미지 · 메타데이터"]
    O --> H{"업로드 게이트"}
    H -->|"통과"| U["R2 파일 + 서버 문항 등록"]
    H -->|"불일치 / 생성 중 / 사용자 보류"| HOLD["덱 업로드 보류<br/>강의록은 별도 업로드 가능"]
    U --> S["학생: 웹 자기채점 / Anki 사용<br/>웹 복습 간격은 SRS로 관리"]
```

독립 재현 검사는 출제 세션의 정답·맥락을 넘겨받지 않는다.

기본 실행은 검토 문서를 만든 뒤 승인본을 자동으로 확정한다. 사람이 먼저 검토하려면
`--stop-at-review`로 멈추고 수정한 뒤 재개한다. Pre는 재현 검사를 생략하는 옵션도 있지만,
도식은 기본 실행을 나타낸다.

덱 파일이 만들어졌다고 모든 카드가 무결하거나 공개된 것은 아니다.
- 카드 결함 표시는 검토 대상으로 남을 수 있다.
- 업로드 게이트는 선택한 실행 시도·파일·메타데이터·보류 표시가 서로 맞는지 확인한다.

## 3. Main Quiz: 요청 → 앞 단계 → 생성 → 게시

```mermaid
flowchart TD
    subgraph FRONT["앞 단계 root_front — 세 줄 동시"]
        F1["개념 지도"]
        F2["포인트 → 대조 → 보완 ≤1 → 재대조"]
        F3["독립 문제은행<br/>CLI 첫 출제 · 문항별 중요도 근거"]
    end
    A["관리자: 「Main Quiz 만들기」<br/>inputMode source · authoring cli · pipeline map-tree/3"] --> S1["서버: 원본 고정<br/>S1·S2 sha256 · R2 사본 · packet"]
    S1 --> J["bank 작업 큐<br/>root generation ID"]
    J --> D["러너: 서명 사본 내려받기 · 지문 확인"]
    D --> F1 & F2 & F3
    F1 & F2 & F3 --> P["파생 packet"]
    P --> G["root-generation/4 생성기<br/>4절"]
    G --> U["PUT 결과 → 서버 재검증<br/>불변 RootContent 게시"]
    U --> E["게시 뒤: 근거 지면 → 선지 root-mcq/2 → 순서 판정"]
    E --> W["학생 풀이 · 학습 기록"]
```

- **요청**: 버튼이 보내는 본문은 고정이다. `inputMode:'source', authoring:'cli', parallelAuthoring:false, pipeline:'map-tree/3'`이다.
  - 체크박스는 `privatePilot`(요청한 관리자에게만 공개) 하나뿐이다.
  - 이미 공개된 판이 있으면 새 요청을 거절한다.
  - 실패·중지된 판은 「이어서 만들기」로 원래 요청을 그대로 다시 보낸다. 이유를 적어야 한다.
- **앞 단계**(`runner/root_front.py`): 세 줄을 나란히 돌린다.
  - 하나가 실패해도 나머지는 끝까지 돈다. 재개 때 끝난 줄은 다시 부르지 않는다.
  - 포인트 대조는 새 세션이 누락·과분할·중복·범위·출처를 보고, 모든 쪽을 한 번씩 판정한다. 지적이 있으면 그것만 1회 보완하고 다시 대조한다.
    - 재대조에 남은 지적은 고치지 않고 `openPoints`로 결과까지 간다.
  - 포인트는 중요도를 갖지 않는 누락 점검표다. 중요도 근거는 문제은행 문항이 적고, tier는 코드가 계산한다.
  - 포인트가 확정되면 생성기의 `normalize`를 미리 부른다(early-call/1).
- **생성**: 파생 packet으로 `runner/root_native_json.py`가 생성기를 하위 프로세스로 띄운다. 단계마다 ledger에 기록한다.
- **게시**: `PUT /api/admin/root-generation/{id}/result`가 결과를 다시 검증한 뒤 게시한다.
  - 구조가 깨지거나 검수가 누락되면 게시하지 않는다.
  - 원본·활성 판·공개 범위가 바뀌었거나 취소·중지된 경우에도 게시를 막는다.
- **게시 뒤 보강**(`runner/connection_generation.py`): 근거 지면(`root_evidence`) → 선지(`root_mcq`, `root-mcq/2`) → 순서 맞추기 판정(`root_order`) 순서로 붙인다.
  - 어느 것이 실패해도 게시 결과는 그대로다.

## 4. root-generation/4 생성기 내부

```mermaid
flowchart TD
    subgraph JUDGE["판정 — 동시"]
        J1["커버 확인<br/>목표별 문항 유무"]
        J2["지도 확인"]
        J3["전제 판정 presuppose/1<br/>발문이 깐 연결 중 빠진 존재 목표"]
        J4["역방향 판정 discriminate/1<br/>헷갈릴 후보 있는 목표만"]
    end
    I["접수: 독립 문제은행 · 문항별 근거"] --> N["normalize<br/>지도 · 포인트 → 학습 목표 brief<br/>지도 트리로 구조 목표 · 존재 목표<br/>구조 오류는 brief-fix 1회<br/>지도 관계 결함 10% 초과면 정지"]
    N --> J1 & J2 & J3 & J4
    J1 & J2 & J3 & J4 --> SUP["목표 밖 문항 → 포인트 보충<br/>전제 → 존재 목표 · 역방향 → 역방향 목표"]
    SUP --> ADD["빈 목표에만 추가 출제 ≤2회<br/>같은 답 중복은 쓰지 않음"]
    ADD --> REV["묶음 검토 · 고치기<br/>묶음 동시 최대 6 · 문항당 고치기 ≤2"]
    REV --> LATE["못 붙은 문항 보충 한 번 더"]
    LATE --> CTX["임상 충돌 정리<br/>기록마다 판정 · 보완 1회"]
    CTX --> CIT["인용 정렬<br/>검토가 적은 근거 쪽으로 · 모델 호출 없음"]
    CIT --> ASM["조립<br/>배치 · 선행 연결 · tier 계산"]
    ASM --> MED["의학 검토 1회"]
    MED --> OUT["결과 manifest"]
```

- **정본**: 단계 순서는 [connection_generate_v4.py](../quizbank/connection_generate_v4.py) `run`, 단계 계약은 [generation_v4.py](../studyez_contracts/roots/generation_v4.py), 지시문은 [learning-links/v4](../content/prompts/learning-links/v4)다.
  - 규칙 전문과 각 결정의 날짜·근거는 [quizbank 안내](../quizbank/CLAUDE.md)에 있다.
- **지도를 보는 곳**: 처음 문제은행과 전제 판정은 개념 지도를 보지 않는다. 지도는 normalize가 읽어 학습 목표로 바꾼다.
  - 존재 목표(A에서 B를 떠올리기)는 두 길로 생긴다.
    - normalize가 지도 트리와 의존 관계로 만든다([v4/normalize.md](../content/prompts/learning-links/v4/normalize.md)).
    - 전제 판정이 문항 발문이 깐 연결 중 아무도 묻지 않는 것을 보충한다.
  - 문항을 쓰는 추가 출제는 자기 목표의 cue·원소·관계 문장만 받고, 지도 트리 전체는 받지 않는다.
- **배치**: 문항은 검토가 적은 지도 관계(whole 우선)로 목표에 붙는다. 커버 판정은 누락 점검·추가 출제·`readiness`에만 쓴다.
- **판정의 범위**: 판정은 그 목표·문항·충돌 기록에만 미친다. 강의 전체를 멈추는 것은 단계 실패와 「과제 0개」뿐이다.
- **재시도**: 중단·실패한 호출은 자동 반복하지 않는다. 예외는 두 가지다.
  - 네트워크 끊김: 같은 입력으로 1회(transport-retry/1)
  - 원본 대조: 정해진 경우에 새 세션으로 1회(review-retry/1)
- **재개**: 사람이 이유를 적은 `--resume`으로만 이어 간다. 수정·추가 상한은 재개·재요청으로 초기화하지 않는다.
- **이미 공개된 판의 보강**: 재출제 대신 presuppose-only/1이나 채우기(`fill`)를 쓴다. 기록은 `runs/fill-goals.json`에 둔다.

## 5. 이전 Quiz Bank 경로 (legacy)

「Main Quiz 만들기」가 CLI 원본 출제로 고정되기(2026-11-11) 전에는 ChatGPT 웹 답을 받아 정리하는 경로를 썼다.

```mermaid
flowchart TD
    I["올해 필기 PDF · 족보 조각<br/>웹 출제 프롬프트 bankPrompt.md"] --> E["Chrome 확장: ChatGPT에 자료 첨부"]
    E --> H["사람: 전송 · 답 확인 → 서버에 저장"]
    H --> Q["bank 작업 큐 → 로컬 runner"]
    Q --> O["정리: 원문 답 → bank.json<br/>프롬프트 1.80 순수 JSON은 모델 없이 변환"]
    O --> V["구조 검사 · 외부지식 검토 표시"]
    V --> U["Bank 문항 · 근거 이미지 업로드<br/>검증 통과 시 공개"]
```

- 지금 화면은 이 경로로 새 요청을 보내지 않는다. 서버 API는 `authoring:'web'`을 아직 받는다.
- 옛 웹 출제 판의 「응답 전달 복구」, 이어 하기, 기존 문항·학습 기록은 그대로 동작한다.
- 화면 쪽은 [작업 지도](map.md)에서 `(legacy)`로 표시된 행이다.
- 실습·CBL·PBL 자동 제외(`auto_review_excluded`)는 이 경로의 자동 접수 규칙이다. 코드는 남아 있지만, 지금 `bank` 자동 접수를 부르는 곳은 없다(`ensure_auto_job`의 호출부는 예습 링크 저장 하나).

## 6. 수정할 때 볼 코드

| 바꾸려는 부분 | 시작점 |
|---|---|
| 작업 접수·실행·재시도 | [서버 큐](../server/app/jobs/queue.py), [로컬 에이전트](../runner/agent.py) |
| Main Quiz 요청 화면·API | [RootGenerationPanel.tsx](../web/src/bank/RootGenerationPanel.tsx), [root_generation.py](../server/app/routes/root_generation.py) |
| Main Quiz 앞 단계 | [root_front.py](../runner/root_front.py), [map_tree.py](../studyez_contracts/roots/map_tree.py), [지시문](../content/prompts/learning-links/map-tree) |
| Main Quiz 생성 단계 | [connection_generate_v4.py](../quizbank/connection_generate_v4.py), [root_native_json.py](../runner/root_native_json.py), [generation_v4.py](../studyez_contracts/roots/generation_v4.py) |
| Main Quiz 실행·게시·게시 뒤 보강 | [connection_generation.py](../runner/connection_generation.py), [root_evidence.py](../runner/root_evidence.py), [root_mcq.py](../runner/root_mcq.py), [root_order.py](../runner/root_order.py) |
| Main Quiz 학습 계획·학습률 | [planning.py](../server/app/root_learning/planning.py), [score.py](../server/app/root_learning/score.py) |
| Pre 생성 순서 | [quizgen/prequiz/run.py](../quizgen/prequiz/run.py) |
| GPT 실행 공통 설정 | [studyez_llm/codex.py](../studyez_llm/codex.py) |
| 덱 업로드 조건·배급 | [gate.py](../runner/gate.py), [publish.py](../runner/publish.py) |
| (legacy) Bank 출제 입력·정리·업로드 | [bankPrompt.md](../content/prompts/bank/bankPrompt.md), [Bank API](../server/app/routes/bank.py), [quizbank/run.py](../quizbank/run.py), [runner/bank.py](../runner/bank.py) |
| 학생 복습(Pre)·(legacy) Bank 다음 문제 | [SRS](../server/app/srs.py), [Study Engine](../server/app/study_engine/) |

세부 데이터 계약은 [산출물 계약](artifact-contract.md), 실행 기록과 선택한 시도는
[runs 구조](runs-layout.md), 컴포넌트 책임은 [현재 구조](architecture.md)를 따른다.
