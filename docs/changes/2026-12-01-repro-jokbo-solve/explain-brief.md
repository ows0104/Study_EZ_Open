# 생식·성장·발달 1 풀이용 족보 — 해설 작성 안내 (2026-12-01)

기본 규칙은 감염과 면역 때의 [explain-guide.md](../2026-11-13-jokbo-solve/explain-guide.md)와 같다(필드·「정답.」 표시·doubt·fixes·assign).
아래는 이 블럭에서 다른 점이다. 경로의 `<J>` = `C:\Users\erika\Study_EZ_Open\runs\_materials\생식성장발달 1\jokbo-solve`.
명령은 worktree `C:\Users\erika\Study_EZ_repro-jokbo-solve`에서 `PYTHONIOENCODING=utf-8`로 돌린다.

## 입력

`<J>\packs\<setId>.json` — 세트의 문항, 올해 강의(`lectures`, 키는 시간표 칸 run_id), 필기 경로(`notes`: 2026 → 2025 → 2023 순),
자동 합침 목록(`merges`), 원본 족보 두 판(`books`).

문항마다:
- `region`: **원본 족보에서 그 문항 전체를 잘라 낸 그림.** 반드시 열어 본다(Read). 절단기가 읽은 발문·선지 글자, 선지 경계, 그림을 여기서 확인한다.
  (TBL 묶음 문항 일부는 쪽 전체 그림이다.)
- `figures`: 사이트에 실릴 그림. `_f`·`_p`는 그림만, `_q`는 문항 전체 원본(표·도식이 벡터라 그림만 못 잘라 낸 것)이다.
- `optionsFromStem: true`: 절단기가 선지를 발문에 붙여 두어 자동으로 나눈 문항 — 경계가 원본과 같은지 꼭 본다.
- `answerText`: 답안지 답 원문. `bookPages`: 원본 쪽. 답안지(정답표)는 2026판 56~68쪽에 있다.

## 출력 (이 세트 파일만 쓴다)

- `<J>\explain\<setId>.json` — 모든 문항 id에 해설(합쳐진 사본 id도 빠짐없이).
- `<J>\fixes\<setId>.json` — 원본과 다른 곳만. 그림 새로 자르면 `<J>\fixes\figures\<id>-<n>.png`
  (`python -c "import fitz,sys; d=fitz.open(sys.argv[1]); p=d[int(sys.argv[2])-1]; p.get_pixmap(matrix=fitz.Matrix(2,2),clip=fitz.Rect(*map(float,sys.argv[3].split(',')))).save(sys.argv[4])" <pdf> <쪽> x0,y0,x1,y1 <out.png>`).
- `<J>\dup-decisions\<setId>.json` — 자동 합침이 틀린 쌍 `[{"ids":[a,b],"decision":"distinct"|"variant"|"duplicate","note":"…"}]`.
- (유전양식 세트만) `<J>\assign\rp-L11.json`.

다른 세트·`source\`·`packs\`·`repro-1\`(빌드 산출물)·저장소 파일은 고치지 않는다. `build`는 돌리지 않는다(공용 산출물).

## 이 블럭에서 특히 볼 것

1. **선지 없는 문항**(`choices: []`): 원본에 선지가 있으면 `fixes`의 `choices`로 원본 글자 그대로 넣는다.
   선지가 그림 안에만 있으면(가계도 기호 등) `["그림 1)", "그림 2)", …]`처럼 적고 그 선지가 보이는 그림이 `figures`에 있는지 확인한다(없으면 잘라 붙인다).
   원본에도 선지 일부만 적힌 옛 기억 복원 문항(2016-2 등 「(1) …」)은 원본에 적힌 것만 선지로 두고, 답이 그 안에 없으면 채점 제외로 둔다.
   선지가 정말 없는 서술형(TBL 「유전방식을 해석하시오」, 확률 계산)은 `choiceNotes`를 빼고 **해설 첫 문장을 「답안지 답: …」**으로 시작한다
   (사이트는 서술형 답을 따로 보여 주지 않는다).
2. **선지 경계·글자**: `region`과 대조해 선지 수·경계가 다르면 `choices`로 고친다. 깨진 글자는 `stemReplace`(뜻이 바뀌는 수정 금지).
3. **자동 합침**(`merges`): 같은 발문·선지라도 그림(가계도·사진·그래프)이나 수치가 다르면 다른 문제다 — 두 문항의 `region`을 보고 틀린 합침은 `distinct`로 뗀다.
   정말 같은 문제면 그대로 둔다(기록 불필요). 변형(`variant`)도 같은 기준으로 본다.
4. **정답**: 답안지 답은 바꾸지 않는다(원본 정답표 오독이 원본 PDF로 확인될 때만 `answers` 교정 — 정답표 쪽과 함께 evidence에). 의문은 `doubt` + `caution`.
5. **근거**: 올해 필기(2026)가 있으면 먼저, 없으면 2025, 그다음 2023. 필기 PDF 글자는
   `python -c "import fitz,sys; d=fitz.open(sys.argv[1]); [print('==p',i+1,'\n',p.get_text()) for i,p in enumerate(d)]" <pdf>`로 읽고,
   찾은 쪽을 `basis.pages`에 적는다. 필기에 없으면 `knowledge`.
6. 해설은 한국어, 2~5문장, 용어 원어 병기, 군말 없음. 이 족보는 외우는 용도다 — 무엇을 외워야 하는지(구분 기준·숫자)를 분명히.

## 확인

`python -m runner.jokbo_solve check <setId> --edition repro-1` — `missingExplain`·`unknownIds`·`problems`가 비어야 한다
(유전양식은 `unassigned`도). 선지 범위 밖 답 경고는 `choices` 교정 뒤 사라져야 한다.

## 마지막 보고

세트별: 문항 수·해설 수, fixes(문항 id와 한 줄 이유), doubt 문항(id·답안지 답·근거상 답·근거), 뗀 합침, 남은 문제.
