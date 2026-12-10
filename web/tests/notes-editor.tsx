/**
 * 자유 노트 편집기 고정물(2026-12-10-notes-multi-select): 서버 없이 메모리 노트 하나.
 * 예전에 md 표를 붙여 행마다 글 블록으로 들어간 노트 모양을 그대로 둔다(기존 메모가 그대로 보이는지·다시 표로 묶이는지 확인).
 * `window.__note()`로 지금 블록을 읽는다.
 */
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import "../src/styles/base.css";
import "../src/notes/notes.css";
import { NoteEditor, mk, type EditNote } from "../src/notes/NoteEditor";

const OLD_ROWS = [
  "|       | Pearson Chi-Square     | Cochran-Armitage trend test |",
  "| ----- | ----------------------- | --------------------------- |",
  "| 귀무가설  | 두 변수가 서로 독립이다.        | 선형적 경향이 없다.                |",
  "| 검정 목적 | 연관성 자체                 | 선형적 증가·감소 경향              |",
  "| 결과 해석 | 세 집단의 유병률이 모두 동일하지는 않다. | 통계적으로 유의한 선형적 경향이 있다.      |",
];

const first: EditNote = {
  id: "note1",
  title: "통계 정리",
  tags: ["의학연구"],
  updatedAt: "2026-12-10T09:00:00+09:00",
  blocks: [
    mk("h2", "카이제곱 검정"),
    mk("bullet", "<b>독립성</b> 검정: 관찰 빈도와 기대 빈도 비교"),
    mk("bullet", "자유도 = (행−1)(열−1)", { indent: 1 }),
    mk("todo", "기대 빈도 5 미만이면 Fisher", { checked: true }),
    ...OLD_ROWS.map((row) => mk("text", row)),
    mk("text", "→ 순서가 있는 세 집단이면 추세 검정"),
    mk("callout", '<span style="color: #c13f37;">시험에 자주 나옴</span>'),
  ],
};

declare global { interface Window { __note: () => EditNote } }

function App() {
  const [note, setNote] = useState(first);
  window.__note = () => note;
  return (
    <div className="notes-layout" style={{ height: "100%" }}>
      <div className="notes-main">
        <NoteEditor note={note} update={(fn) => setNote((n) => ({ ...fn(n), updatedAt: new Date().toISOString() }))} userId="u1" />
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
