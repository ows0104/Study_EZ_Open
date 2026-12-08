# 별표 기본 단축키 Q → `

## 의도

사용자(2026-12-08): 「별표 단축키 일괄적으로 `로 바꿔줘」(다른 세션이 대시보드에 남긴 요청, 같은 날 이 세션에서 「Yes, change it」으로 확인).
12-03 족보 별표를 `에서 Q로 바꾼 것(2026-12-03 jokbo-star-q)을 되돌리고, 복습 퀴즈 별표(2026-12-08-mq-star)도 같이 맞춘다.

## 범위

- `web/src/shortcuts/catalog.ts`: `review.star`·`jokbo.star` 기본 키 `['`', 'Shift+`']`(전에는 `['Q', 'Shift+Q']`).
  자판 자리(Backquote)로 읽으므로 한글 입력 중에도 같다. 서버의 키 모양 검사(`_SHORTCUT_KEY`)는 이미 `` ` ``를 받는다.
- 단축키를 바꿔 둔 사람의 설정은 그대로다(바꾼 행동만 서버에 저장된다).
- 별표 단추의 키 표시는 단축키 설정을 따르므로 자동으로 `` ` ``. 이용방법 두 곳의 <kbd>Q</kbd> → <kbd>`</kbd>.
- 다른 기본 키와 겹치지 않는다(`` ` ``를 쓰는 기본 행동 없음).

## 검사

- `node --test web/tests/shortcuts.test.cjs web/tests/settings-menu.test.cjs`: 새 기본값·한글 입력·Shift·Q 미사용.
- 브라우저 고정물(가짜 API): `web/tests/root-star.html` 17개, `web/tests/jokbo-notes.html` 33개 모두 통과(2026-12-08).
  창이 가려진 미리보기라 requestAnimationFrame을 setTimeout으로 바꿔 돌렸다.
- 웹 타입·빌드.
