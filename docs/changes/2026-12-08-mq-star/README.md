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
6. 별표 모아풀기(사용자 12-08 후속 「오답노트 수정이 끝났대. 모아풀기 넣으면 될듯」, #368 병합 뒤):
   - 오답노트 퀴즈 탭 제목 줄에 「★ 별표 모아풀기 N」(족보 탭과 같은 자리). 거르기와 상관없이 별표 문항이 있는 강의 전부 → `/study/mix?l=…&starred=1`.
   - 시작 화면(`RootBatch`)은 오답 풀기와 같은 모양: 제목 「별표 모아풀기」, 수는 별표 과제, 복습 주기·미열람 스위치와 저장한 중요도 없음
     (중요도·선행 문항·순서·주관식/객관식은 고른다), 마치면 「오답노트로」.
   - 서버: `POST …/mix-sessions`의 `starred`(별표 문항의 과제 전부, 복습 주기와 상관없이, `wrong`과 같이면 둘 다인 것), 회차 조건 `{starred: true}`로
     보통 모아풀기·오답 풀기와 따로 잇는다. `GET …/mix`의 `starred`(중요도마다 별표 과제 수). 묶음 순서(복습 대상 → 미열람 → 주기 이전)는 보통 모아풀기와 같다.
   - 여기서 한 평가는 보통 풀이와 같이 기록된다. 별표는 풀어도 그대로다. 회독·이용현황은 없다(복습 퀴즈에는 회독이 없다).

하지 않는 것: 오답노트 퀴즈 카드에서 키보드로 별표, 별표 단축키 기본값 변경(설정 개편 `claude/settings-hub`이 맡는다).
족보와 다른 점: 족보는 별표와 오답노트가 따로 논다(별표 문항은 별표 모아풀기로). 퀴즈는 사용자 말대로 오답노트에서 보인다.

## 겹침

#368(HungryPotato01, `claude/wrong-notes-redesign`)과 `wrong_notes.py`·`routes/root_learning.py`·`QuizNotes.tsx`·`types/rootLearning.ts`·`GuidePage.tsx`가 겹친다.
그래서 이 브랜치는 #368 브랜치 위에서 시작했고, #368 병합(12-08) 뒤 master로 rebase했다(#368 마지막의 공용 토글 개편과 `QuizNotes.tsx`·고정물 충돌을 손으로 풂). 설정 개편과는 `shortcuts/catalog.ts` 한 줄(`review.star`)이 겹친다.

## 검사

- server(임시 SQLite, `PYTHONPATH=..`): 새 `test_root_star`(별표 붙이기·떼기·재전송·409·404, 과제·미리 받기의 `starred`, 안 푼 별표 문항이 오답노트에 `wrong` 거짓으로,
  오답 풀기에는 없음, 오답+별표, X로 뺀 오답도 별표면 보임, 떼면 사라짐) 통과. `python -m tests root` 63/65 —
  실패 둘(`root_map_tree`, `root_map_tree_v3`)은 이 PC에 pymupdf(`fitz`)가 없어 import에서 멈춘 것으로 이 변경과 무관.
  `route_contract`·`cohort_isolation`·`usage`·`root_mix` 통과. 기존 `test_root_wrong_notes`는 `stars` 기대값만 true로.
  별표 모아풀기(같은 `test_root_star`): 별표 없으면 409, `…/mix`의 별표 수, 별표 문항만(Good으로 푼 주기 전 문항·안 푼 문항 포함), 같은 조건은 잇기,
  중요도 거르기, `wrong`+`starred`는 둘 다인 문항만, 평가 뒤에도 별표 유지 — rebase 뒤 다시 돌려 통과.
- web: `npm run typecheck`·`npm run build`, `node --test tests/shortcuts.test.cjs tests/toggles.test.cjs` 14 통과.
- 브라우저 고정물(가짜 API): 새 `web/tests/root-star.html` ALL PASSED(단추 자리, Q·ㅂ·Shift+Q, 저장, 문항을 오가도 방금 값, 답 뒤 단추,
  메모 입력 중 Q 무시, 실패 되돌림, 옛 서버·내 문제 단추 없음, 375px에서 답 화면 막대가 폭 안). `web/tests/wrong-notes.html` ALL PASSED
  (별표로만 담긴 카드: 띠·켜진 별표·X·틀림 없음, 퀴즈로 풀기 수는 오답만, 「별표 모아풀기」 주소·수, 카드 별표 단추 저장·별표만 수, 별표만 거르기).
  새 `web/tests/root-star-mix.html` ALL PASSED(`?starred=1` 제목·수·스위치·시작 요청 몸, 보통 모아풀기는 그대로).
- 확인 못 한 것: 실제 서버에 붙인 화면(로컬 고정물로만 봄).

## 배포

표 추가 없음. 이 PR을 병합하면 API → Pages 자동 배포. 롤백은 PR revert(남은 `star` 줄은 옛 코드가 읽지 않는다).
