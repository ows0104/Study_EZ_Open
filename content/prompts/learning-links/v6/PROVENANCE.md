# v6 지시문 (map-tree/6, root-generation/6)

사용자가 2026-12-01 하루 동안 문장 단위로 검토한 다섯 칸(미션·철학·형식·규칙·계약) 지시문이다.
출처는 브랜치 claude/main-quiz-v6-trial의 `docs/changes/2026-12-01-main-quiz-v6-trial/`이고 문장을 바꾸지 않고 옮겼다.

| 파일 | 쓰는 단계 | 시험판의 이름 |
|---|---|---|
| author.md | 최초 출제 | prompt.md |
| fill.md | 채우기. `$philosophy`·`$format`·`$rules`·`$fields`는 author.md에서 그대로 옮겨 채운다 | fill-prompt.md |
| choices.md | 객관식 선지(오답만) | choices-prompt.md |
| review.md | 의학 검토(표시만, 선지의 오답만 뺀다) | review-prompt.md |
| marked.md | 족집게형 교수의 강의에만 철학 칸 끝에 붙는 문단 | marked-prompt.md |
| repair.md | 형식 검사에 걸린 문항만 고치기 | check.py의 REPAIR |
| questions.schema.json | 출제·채우기가 읽는 출력 모양 | 같은 이름 |

문장을 고칠 때는 사용자에게 먼저 묻는다(규칙은 토의로 하나씩 넣고 뺀다).

## 옮긴 뒤 고친 것

| 날짜 | 파일 | 고친 것 | 까닭 |
|---|---|---|---|
| 2026-12-01 | author.md | 철학 칸의 나쁜 예를 빈칸이 아닌 모양으로(「…심장 이상반응은? → QT 연장」) | 아홉 편 842문항에서 빈칸 형식이 0개. 빈칸의 실물이 나쁜 예 하나뿐이었다 |
| 2026-12-01 | author.md | 형식 표의 빈칸 줄: 쓰임 「문장의 핵심 개념의 의미 있는 덩어리 전체를 {정답}으로 가린다」와 좋은 예 둘 | 사용자가 쓰임 문장과 예시 둘을 골랐다 |
| 2026-12-01 | author.md | 규칙: 「여러 해의 족보가 같은 연결을 냈으면 한 문항으로 묻고, exam에 그 문항들을 모두 적는다.」 | 소아의 신체 발달 성장 곡선에서 같은 연결이 해마다 따로 나와 등급이 쪼개졌다 |
읽는 코드는 `runner/root_v6.py`다.
