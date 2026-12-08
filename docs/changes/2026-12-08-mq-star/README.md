# 복습 퀴즈(Main-Quiz) 별표 — 오답노트에서 보기

## 의도

사용자(2026-12-08): 「족보에서 별표 기능 있잖아. 이거 복습퀴즈에도 넣어줘. 오답노트에서 볼 수 있게」.
계획(오답노트 개편 #368 위에서, #368 다음 병합)을 알리고 「네, 진행해」로 승인받았다.

오답노트 개편(#368, `2026-12-08-wrong-notes-redesign`)이 「퀴즈 별표는 별도 작업」으로 비워 둔 자리를 채운다.
그 화면은 응답의 `stars`·`starred`만 읽도록 만들어져 있었다(전에는 항상 false).

## 범위

1. 저장: `root_event(kind='star')` 한 줄씩(`{question_id, starred, seq}`), 문항마다 마지막 기록이 현재 값. **표 추가 없음 — 운영 DB 준비 불필요.**
   이전 판의 별표는 링크된 같은 지문에만 잇는다(오답노트 빼기와 같은 `carried_questions`, `mine.stars`).
2. API: `PUT /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/star` `{requestId, starred}` → `{starred}`.
   같은 요청 ID 재전송은 같은 결과, 다른 내용은 409, 없는 문항은 404. 풀이 과제(`GET …/sessions/{id}`의 `task`)와 미리 받기(`…/prepare`의 `frames[].task`)에 `starred`.
3. 풀이 화면(`RootSolve`): 아래 막대의 답 보기·평가 단추 바로 왼쪽에 「☆ 별표」, 단축키 `review.star` 기본 `Q`·`Shift+Q`(족보와 같다, 한글 `ㅂ`도 자판 자리로).
   답 전·후 모두. 메모 입력 중에는 글자. 옛 서버(`starred` 없음)·내 문제에는 단추가 없다. 저장 실패면 되돌리고 알린다.
4. 오답노트 퀴즈 탭: `stars: true`. **별표 문항은 오답이 아니어도 싣는다**(항목의 `wrong: false`).
   - 그런 카드는 「틀림 N」과 X가 없다. 별표를 떼면 이번 화면에는 남고 다음에 들어오면 없다.
   - 오답에서 X로 뺐어도 별표가 남아 있으면 별표 문항으로 보인다.
   - 「퀴즈로 풀기」(오답 풀기)는 오답만 낸다 — 별표로만 담긴 문항은 수에도 회차에도 안 들어간다(`wrong_notes.entries`의 `starred`는 목록에서만 준다).
   - 카드 머리줄의 별표가 단추가 됐다(족보 카드와 같은 `StarButton`).
5. 이용현황에는 세지 않는다(`docs/development/usage-actions.md`).

하지 않는 것: 퀴즈 별표 모아풀기(족보의 「별표 모아풀기」에 해당), 오답노트 퀴즈 카드에서 키보드로 별표, 별표 단축키 기본값 변경(설정 개편 `claude/settings-hub`이 맡는다).
족보와 다른 점: 족보는 별표와 오답노트가 따로 논다(별표 문항은 별표 모아풀기로). 퀴즈는 사용자 말대로 오답노트에서 보인다.

## 겹침

#368(HungryPotato01, `claude/wrong-notes-redesign`)과 `wrong_notes.py`·`routes/root_learning.py`·`QuizNotes.tsx`·`types/rootLearning.ts`·`GuidePage.tsx`가 겹친다.
그래서 이 브랜치는 #368 브랜치 위에서 시작했고 #368이 먼저 병합되어야 한다. 설정 개편과는 `shortcuts/catalog.ts` 한 줄(`review.star`)이 겹친다.

## 검사

- server(임시 SQLite, `PYTHONPATH=..`): 새 `test_root_star`(별표 붙이기·떼기·재전송·409·404, 과제·미리 받기의 `starred`, 안 푼 별표 문항이 오답노트에 `wrong` 거짓으로,
  오답 풀기에는 없음, 오답+별표, X로 뺀 오답도 별표면 보임, 떼면 사라짐) 통과. `python -m tests root` 63/65 —
  실패 둘(`root_map_tree`, `root_map_tree_v3`)은 이 PC에 pymupdf(`fitz`)가 없어 import에서 멈춘 것으로 이 변경과 무관.
  `route_contract`·`cohort_isolation`·`usage` 통과. 기존 `test_root_wrong_notes`는 `stars` 기대값만 true로.
- web: `npm run typecheck`·`npm run build`, `node --test tests/shortcuts.test.cjs` 12 통과.
- 브라우저 고정물(가짜 API): 새 `web/tests/root-star.html` ALL PASSED(단추 자리, Q·ㅂ·Shift+Q, 저장, 문항을 오가도 방금 값, 답 뒤 단추,
  메모 입력 중 Q 무시, 실패 되돌림, 옛 서버·내 문제 단추 없음, 375px에서 답 화면 막대가 폭 안). `web/tests/wrong-notes.html` ALL PASSED
  (별표로만 담긴 카드: 띠·켜진 별표·X·틀림 없음, 퀴즈로 풀기 수는 오답만, 카드 별표 단추 저장·별표만 수, 별표만 거르기).
- 확인 못 한 것: 실제 서버에 붙인 화면(로컬 고정물로만 봄).

## 배포

표 추가 없음. #368 병합 뒤 이 PR을 병합하면 API → Pages 자동 배포. 롤백은 PR revert(남은 `star` 줄은 옛 코드가 읽지 않는다).
