# 자유 노트 「메모 모음」: 퀴즈·족보 메모를 강의별로 모아 보기 (2026-12-10)

## Intent

사용자(12-10):

> 족보/퀴즈 메모에 한 메모가 자유메모 (전체)에서 모아서 볼 수 있는 게시글이 자동으로 생겼으면 좋겠어. 대제목으로 각 단원 (강의록)의 제목을 붙여주고,
> 중제목으로 퀴즈인지 족보 메모인지 적어주고, 메모 내용은 각 항목 아래에 추가한 순서대로 정리해줄 수 있을까?

프로토타입(가짜 데이터 고정물)을 보이고 「둘 다 진행」으로 확인받았다.

## Spec

- 자유 노트(`/notes`) 목록 맨 위에 「메모 모음」 줄이 자동으로 선다. 메모가 하나도 없으면 줄이 없다. 지우기 단추는 없다.
- 열면 강의 제목(대제목) → 「퀴즈 메모」·「족보 메모」(중제목, 메모가 있는 쪽만) → 메모. 강의는 날짜순.
- **저장하는 글이 아니다.** 열 때마다 서버가 두 곳의 메모를 읽어 모은다. 메모를 고치면 따라 바뀌고, 여기에는 쓰는 경로가 없다
  (고치는 곳은 그 문제의 답 화면). 노트 표(`user_note`)에 아무것도 만들지 않는다 — 사람이 고친 글과 메모가 어긋날 일이 없다.
- 메모는 문제에서 보이는 그대로 마크다운으로 그린다(`MemoText`, 2026-12-09-quiz-memo).
- 각 메모 위에 어느 문제의 메모인지 한 줄(해석: 요청에는 없지만 메모만으로는 무엇에 대한 글인지 알 수 없다).
  퀴즈는 앞면 발문의 첫 줄(답 없음, 빈칸은 `____`), 족보는 「연도 번호 · 발문 첫 줄」. 160자에서 자른다.
- **순서**: 퀴즈 메모는 지금 메모를 처음 쓴 때 — 고쳐 써도 자리는 그대로, 지웠다 다시 쓰면 맨 뒤.
  족보 메모는 마지막으로 고친 때다. `jokbo_note`에는 처음 쓴 때가 없고 `updated_at`은 별표를 눌러도 바뀐다.
  처음 쓴 때를 두려면 DB 칸이 필요해 이번에는 하지 않았다(사용자에게 알림).
- **보이는 범위**: 퀴즈는 지금 공개된 판의 메모(풀이 화면과 같다 — 메모는 판별이고 새 판으로 옮기지 않는다), 족보는 볼 수 있는 족보의 지금 있는 문항의 메모(오답노트와 같다).
  내 문제의 메모도 싣고, 지운 내 문제의 메모는 싣지 않는다.
- 퀴즈 판의 강의와 족보의 시간표 칸이 같은 강의면(`lecture.timetable_event_id`) 한 제목 아래에 선다. 제목은 퀴즈 판 문서의 제목, 족보만 있으면 족보 문서의 강의 제목.
- 플로팅 노트 창에는 넣지 않았다.

## 변경

서버(읽기 전용 GET 하나, DB·저장 형식 변경 없음):

- `server/app/routes/memo_collection.py`(새): `GET /api/me/memo-collection` → `{updatedAt, lectures: [{key, title, date, quiz, jokbo}]}`, 메모는 `{id, question, text, at}`.
- `server/app/root_learning/mine.py`: `memo_entries`(지금 메모와 처음 쓴 때·마지막으로 고친 때).
- `server/app/routes/root_learning.py`: `memo_lectures`(강의별 퀴즈 메모). 한 강의의 계산 실패는 그 강의만 뺀다(오답노트와 같다).
- `server/app/routes/jokbo.py`: `memo_events`(칸별 족보 메모).
- `server/app/main.py`: 라우터 등록. `server/tests/test_route_contract.py`: 경로 하나.

웹:

- `web/src/notes/MemoCollection.tsx`(새): 읽기 전용 화면과 `useMemoCollection`. 못 읽으면 줄을 그리지 않는다.
- `web/src/notes/NotesPage.tsx`: 목록 맨 위 줄, 본문 갈래. `notes.css`: `.memo-collection*`.
- `web/src/notices/GuidePage.tsx`: 자유 노트 항목 한 줄.

이용현황: 읽기만 하는 경로라 새 행동을 등록하지 않았다(서버에 남는 기록이 없다).

## Test

- `server/tests/test_memo_collection.py`: 빈 모음, 퀴즈 메모의 순서(고침·지웠다 다시 씀), 족보 메모의 순서, 같은 강의는 한 제목, 날짜순, 지우면 빠짐,
  읽어도 기록이 늘지 않음, 족보가 내려가면 그 메모만 빠짐, 시간표 칸이 안 붙은 강의는 따로, 남의 메모는 안 보임.
- `test_route_contract`·`test_jokbo_note`·`test_root_mine`·`test_root_wrong_notes`·`test_notes`·`test_root_star` 통과.
- `web/tests/memo-collection.html`(브라우저 고정물, 가짜 API): 목록 줄·제목 구조·순서·마크다운·읽기 전용·노트로 돌아가기, `?empty`는 줄 없음.
