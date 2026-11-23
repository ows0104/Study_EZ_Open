# pipeline.md·README 흐름을 현행 Main Quiz로

## 문제와 사용자 효과
`docs/pipeline.md` 3번 도식과 README 「현재 흐름」이 옛 Quiz Bank 경로를 현행처럼 그리고 있었다.
그 경로는 ChatGPT 웹 답 → bank 큐 → 정리·검증이다.
이 문서를 읽고 파이프라인을 설명하면 레거시가 섞인다(2026-11-23 세션에서 실제로 그렇게 됐다).
사용자 요청은 「pipeline.md 현행으로 고쳐줘」였다.

## 범위와 성공 기준
- 문서만 바꾼다. 코드·프롬프트·운영 데이터는 바꾸지 않는다.
- pipeline.md
  - Main Quiz를 현행 경로로 그린다: 버튼 → `map-tree/3` 앞 단계(지도·포인트·독립 문제은행 동시) → `root-generation/4` → 게시 → 게시 뒤 보강.
  - 생성기 내부 단계를 새 절로 둔다.
  - 옛 Quiz Bank는 legacy 절로 내린다.
  - 자동 접수 설명을 현행에 맞춘다: `pre`만 자동, 상한 12.
- README 「현재 흐름」을 같은 내용으로 맞춘다.
- 검사
  - 두 문서의 상대 링크가 모두 실제 파일을 가리킨다.
  - 바꾼 mermaid 도식 4개가 mermaid 11.4.1에서 오류 없이 그려진다.

## 근거·미정 사항
2026-11-23 origin/master 3e26a3d7의 코드에서 확인했다.

| 확인한 내용 | 근거 |
|---|---|
| 요청 본문 고정 | `web/src/bank/RootGenerationPanel.tsx`의 `NEWEST='map-tree/3'` |
| 앞 단계 세 줄 동시 | `runner/root_front.py` `Front.run` |
| 생성 단계 순서 | `quizbank/connection_generate_v4.py` `run` |
| 게시 뒤 근거 → 선지 → 순서 | `runner/connection_generation.py` |
| 자동 접수는 예습 링크 저장 하나 | `ensure_auto_job` 호출부(`server/app/routes/admin.py`) |
| 자동 상한 12 | `JOB_AUTO_DAILY_CAP = 12` |

단계별 규칙 전문은 `quizbank/CLAUDE.md`·`runner/CLAUDE.md`가 정본이고, 이 문서는 그것을 요약한다.
