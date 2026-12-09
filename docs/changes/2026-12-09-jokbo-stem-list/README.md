# 족보 문항 본문의 가·나·다 보기를 한 줄씩 (2026-12-09)

## Intent

사용자(12-09, 터스키기 매독 문항 화면과 함께): 「족보가 들여쓰기가 너무 아쉬워」

족보 PDF에서 읽은 본문은 줄바꿈이 빠져 「…고르시오. 가. … 나. … 다. …」가 한 문단으로 이어진다.
보기가 여덟 개쯤 되면 어디서 한 보기가 끝나는지 찾기 어렵다.

## 변경

- `web/src/jokbo/stemList.ts`(새): 본문에서 보기 표지를 찾아 물음과 보기로 나눈다. 데이터는 그대로, 화면만.
  - 표지 꼴: `가.` `가)` `(가)` / `ㄱ.` / `a.`. 본문 처음이나 공백 바로 뒤에서만, 첫 표지부터 차례대로 둘 이상 이어질 때만.
  - 줄 끝에서 끊긴 「…연구이 다. 다. 대부분」은 뒤의 `다.`를 표지로.
  - A 그룹 가·나·다 + B 그룹 a·b·c 짝짓기 문항은 「B 그룹:」을 앞 보기 끝에서 떼어 둘째 묶음 위에.
- `web/src/jokbo/JokboStem.tsx`(새): 물음 문단 + 보기 목록. 보기는 표지 뒤로 들여 감긴다(선지와 같은 꼴).
- `web/src/jokbo/JokboBody.tsx`: 본문 한 줄을 `JokboStem`으로. 풀이 카드·끝 화면·오답노트가 같이 바뀐다.
- `web/src/jokbo/jokbo.css`: `.jokbo-stem-list`.

서버·DB·변환기 변경 없음. 공통 지문(`sharedPrompt`)과 Main-Quiz의 족보 슬라이드(`BankJokboSlides`)는 그대로다.

## 실제 데이터로 센 것

의학연구 1·생식성장발달 1 족보 풀이 원천의 본문 796개 중 17개가 나뉜다(가·나·다 15, (가) 1, 회귀 결과 각주 a·b 1).
나뉜 17개를 모두 눈으로 보았다. 나머지 779개는 전과 같다.

## Test

- `node --test web/tests/jokbo-stem-list.test.cjs` — 나누기 규칙 9개(말끝 「다.」·한 개뿐·`e.g.`는 안 나눔 포함).
- 고정물 `web/tests/jokbo-stem-list.html` — 실제 카드 모양, 데스크톱·모바일 폭 확인.
- `npm run typecheck`, `node --test tests/bridge/*.cjs web/tests/wait-for-api.test.mjs`.
