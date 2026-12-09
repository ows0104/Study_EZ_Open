/** 족보 주관식(2026-12-08-jokbo-subjective): 선지 없는 서술·계산 문항은 「답안지에 답 없음」이 아니라 「주관식」, 답안지 답 글이 있으면 옆에. */
import React from "react";
import { createRoot } from "react-dom/client";
import "../src/styles/base.css";
import "../src/jokbo/jokbo.css";
import { JokboBody } from "../src/jokbo/JokboBody";
import type { JokboItem } from "../src/types/jokbo";

const results: string[] = [];
const check = (value: unknown, message: string) => {
  if (!value) { results.push(`FAIL ${message}`); throw new Error(message); }
  results.push(`PASS ${message}`);
};
const explain = (text: string) => ({ text, basis: { kind: "notes" as const, pages: [7] }, answerCheck: "agree" as const });
const base = (id: string, extra: Partial<JokboItem>): JokboItem => ({
  id, setId: "S", year: 2020, yearLabel: "2020", number: 29, stem: `문제 ${id}`, choices: [], answers: [],
  answerMode: "one_of", selectCount: 1, answerStatus: "missing", allCorrect: false, verification: "pending",
  explanation: explain("답안지 답: 1.3. 교차비 = ad/bc."), ...extra,
});
const cases: [string, JokboItem, string][] = [
  ["withText", base("withText", { answerText: "1/24" }), "verdict-ungraded"],
  ["multiLine", base("multiLine", { answerText: "1) 귀무가설: 관련성이 없다.\n2) 0.683 > 0.05 로 기각 못 함" }), "revealed"],
  ["noText", base("noText", {}), "revealed"],
  ["mcqMissing", base("mcqMissing", { choices: ["가", "나"], explanation: { ...explain("답안지에 답이 없다."), choiceNotes: ["", ""], answerCheck: "no-key", proposedAnswers: [2] } }), "verdict-ungraded"],
  ["mcqKey", base("mcqKey", { choices: ["가", "나"], answers: [2], answerStatus: "key", explanation: { ...explain("해설"), choiceNotes: ["", ""] } }), "revealed"],
];

function App() {
  return <>{cases.map(([id, item, mode]) => (
    <section key={id} data-case={id} style={{ marginBottom: 24 }}>
      <JokboBody item={item} picked={[]} revealed verdict={mode === "verdict-ungraded" ? "ungraded" : null} />
    </section>
  ))}</>;
}

createRoot(document.getElementById("root")!).render(<App />);
setTimeout(() => {
  const verdict = (id: string) => document.querySelector(`[data-case="${id}"] .jokbo-verdict`)?.textContent ?? "";
  try {
    check(verdict("withText") === "주관식답안지 답 1/24", `주관식 + 답안지 답 (${verdict("withText")})`);
    const lines = document.querySelector('[data-case="multiLine"] .jokbo-verdict span');
    check(lines && getComputedStyle(lines).whiteSpace === "pre-line" && (lines as HTMLElement).offsetHeight > 30,
      `여러 줄 답은 줄을 지킨다 (${lines ? (lines as HTMLElement).offsetHeight : "없음"}px)`);
    check(verdict("noText") === "주관식", `답 글 없는 주관식은 「주관식」만 (${verdict("noText")})`);
    check(!document.body.textContent!.includes("답안지에 답 없음") || verdict("mcqMissing").startsWith("답안지에 답 없음"),
      "주관식에는 「답안지에 답 없음」이 안 붙는다");
    check(verdict("mcqMissing") === "답안지에 답 없음추정 2", `선지 있는 답 없음은 그대로 (${verdict("mcqMissing")})`);
    check(verdict("mcqKey") === "정답 2", `선지 있는 문항 그대로 (${verdict("mcqKey")})`);
    results.push("ALL PASS");
  } finally {
    document.getElementById("results")!.textContent = results.join("\n");
  }
}, 300);
