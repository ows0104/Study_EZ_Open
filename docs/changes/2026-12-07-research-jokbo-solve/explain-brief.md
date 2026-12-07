# 의학연구 1 풀이용 족보 — 해설 작성 안내 (2026-12-07)

기본 규칙은 [explain-guide.md](../2026-11-13-jokbo-solve/explain-guide.md)(필드·「정답.」 표시·doubt·fixes·assign)와
생식·성장·발달 1 때의 [explain-brief.md](../2026-12-01-repro-jokbo-solve/explain-brief.md)(region 대조·선지 없는 문항·자동 합침)와 같다.
**두 문서를 먼저 읽는다.** 아래는 이 블럭에서 다른 점이다.

- `<J>` = `C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\runs\_materials\의학연구 1\jokbo-solve`
- 명령은 worktree `C:\Users\ows01\Documents\Python Scripts\Study_EZ_Open\.worktrees\research-jokbo-solve`에서,
  파이썬은 `~/anaconda3/python.exe`, `PYTHONIOENCODING=utf-8`. 판 이름은 `--edition research-1`.
- 문항 id 머리는 `mr_`, 세트는 `mr-L<섹션>`.

## 입력

`<J>\packs\<setId>.json` — 생식·성장·발달 1 때와 같은 꼴(`region`·`figures`·`optionsFromStem`·`answerText`·`bookPages`·`merges`·`notes`·`books`).

- 원본 족보: 2026판 `~/SynologyDrive/의학연구 1/족보/2026/의학연구1 족보.pdf`(문항 3~40쪽, **정답·서술형 모범답 41~46쪽**),
  옛 판 `…/족보/2020/2020 의학연구1.pdf`(2016~2019 문항, `book`이 「2020판」인 문항).
- 필기: 올해(2026) 필기는 아직 없다(블럭 첫날). **2025 → 2023 → 2022** 순으로 본다(`notes`). 2016~2019 문항은 그 해 필기(`…/필기/<연도>/`)가 더 맞을 수 있다.
- 참고(권위 없음, 대조용): `~/SynologyDrive/의학연구 1/테니스 언니 족보 해설.pdf`, `…/의연족 - 20, 21.pdf` — 선배가 쓴 해설. 베끼지 말고 판단이 갈릴 때만 본다.

## 출력 (자기 세트 파일만)

`<J>\explain\<setId>.json`, `<J>\fixes\<setId>.json`(+`<J>\fixes\figures\`), `<J>\dup-decisions\<setId>.json`, (묶음 세트만) `<J>\assign\<setId>.json`.
다른 세트·`source\`·`packs\`·`research-1\`·저장소 파일은 고치지 않는다. `build`·`build_source.py`는 돌리지 않는다.

## 이 블럭에서 특히 볼 것

1. **서술형·계산·OX 묶음이 많다.** 선지가 정말 없는 문항은 `choiceNotes`를 빼고 해설 첫 문장을 **「답안지 답: …」**으로 시작한다
   (원본 41~46쪽의 모범답을 그대로 옮긴다. 사이트는 서술형 답을 따로 보여 주지 않는다). 모범답이 없으면 「답안지에 답이 없다.」로 시작하고 풀이를 쓴 뒤 `caution`에 추정임을 적는다.
   계산 문항은 식과 대입한 숫자를 한 줄로 보인다(2×2 표의 a·b·c·d, OR = ad/bc 등).
2. **논문 초록을 주고 연구설계를 고르는 문항**: 초록의 어떤 말(대상 모집 방식·추적·비교군·지표 OR/HR/RR)이 그 설계를 가리키는지 짚는다.
   초록이 길게 붙은 발문은 `region`과 대조해 글자가 깨졌으면 `stemReplace`로 고친다(절단기가 「0.69」 같은 소수를 잘라 다시 붙인 곳에 「 0.」 꼴 이음매가 있다).
3. **발문에서 나눈 선지**(`optionsFromStem`)·옛 판 선지(➀➁…)·4지/5지: 선지 수와 경계를 `region`과 대조한다.
4. **「선지 범위 밖 답」 경고**: 원본에 선지가 있으면 `fixes.choices`로 원본대로 넣어 없앤다. 원본에도 선지가 없는 서술형이면 그대로 둔다(경고가 남아도 된다) — 마지막 보고에 적는다.
5. **그림**: `_q`(문항 전체 원본)가 글만 있는 문항에 붙어 있으면 `fixes.figures: []`로 뗀다(발문·선지가 글자로 온전할 때만). 표·그래프·SPSS 출력이 있어야 풀리는 문항은 그림이 그 표를 담고 있는지 확인하고, 모자라면 잘라 붙인다.
6. **자동 합침**(`merges`): 해마다 같은 문항이 선지 한두 개만 바뀌어 나온다(특히 연구윤리 — 「틀린 것」의 정답 선지가 해마다 다르다). 선지 집합이 정말 같은지 `region`으로 확인하고, 다르면 `variant`나 `distinct`로 가른다.
7. **묶음 세트 소속**(`assign`): 값은 그 세트 `lectures`의 `key`(시간표 칸 run_id, 예: `"261208_05"`). 내용이 어느 강의 것인지 2025 필기로 판단한다.
8. 해설은 한국어 2~5문장, 용어 원어 병기, 군말 없음. 외우는 용도다 — 구분 기준·공식·숫자를 분명히.

## 확인·보고

`python -m runner.jokbo_solve check <setId> --edition research-1` — `missingExplain`·`unknownIds`가 비어야 한다.
마지막 보고(세트별): 문항 수·해설 수, fixes(문항 id와 한 줄 이유), doubt 문항(id·답안지 답·근거상 답·근거), 가른 합침, 남은 경고·문제.
