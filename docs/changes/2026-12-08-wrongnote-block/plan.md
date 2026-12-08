# 오답노트: 블럭 드롭다운, 고른 블럭만 읽기 — 구현 계획

## 변경 범위·대상 파일·순서
1. `server/app/routes/jokbo.py` `jokbo_wrong_notes`에 `event: list[str] = Query([])`(R1).
2. `server/app/routes/root_learning.py` `wrong_note_list`에 `lecture: list[str] = Query([])`(R2).
3. 서버 검사: `server/tests/test_jokbo_note.py`·`test_root_wrong_notes.py`에 거르기 검사.
4. `web/src/bank/BlockPicker.tsx`·`block-picker.css`(새): 강의 목록의 `BlockPicker`·블럭 목록 계산을 옮긴다. `StudyOverview.tsx`·`overview.css`는 그것을 쓴다(동작 같음).
5. `web/src/wrongnotes/useNoteBlock.ts`(새): 시간표 → 블럭·범위(R3–R5, R7).
6. `web/src/jokbo/WrongNotePage.tsx`: 제목 옆 드롭다운, 범위 주소로 두 목록(R6).
7. `web/src/wrongnotes/JokboNotes.tsx`·`QuizNotes.tsx`: 제목 줄에 드롭다운, 풀기·별표 주소(R8·R9).
8. `web/src/jokbo/JokboMix.tsx`: 오답 풀기·별표 모아풀기가 `e=` 칸만(R8·R9).
9. `web/src/notices/GuidePage.tsx` 오답노트 줄, `web/tests/wrong-notes.tsx` 고정물.

## 검사
- 서버 `-m tests root_wrong_notes`, `jokbo_note`, `route_contract`, `root_star`.
- 웹 `npm run typecheck`, `npm run build`, 고정물 `web/tests/wrong-notes.html`(블럭 요청·전환 포함).
