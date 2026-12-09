/**
 * 족보 강의별 진입 화면 순서(2026-11-26 「오래된 해부터」): 기본은 최신부터, 버튼으로 오래된 해부터.
 * 범위·순서는 계정 설정(2026-12-09-jokbo-scope-pref): 다른 강의에서도 남고 서버에 보낸다.
 * 같은 교수 문항이 없는 강의는 그 화면에서만 「다른 교수까지」이고 설정을 바꾸지 않는다.
 */
import React from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import "../src/styles/base.css";
import type { JokboDoc, JokboItem } from "../src/types/jokbo";

const results: string[] = [];
const check = (value: unknown, message: string) => {
  if (!value) throw new Error(message);
  results.push(`PASS ${message}`);
  document.getElementById("results")!.textContent = results.join("\n");
};
const tick = () => new Promise(resolve => setTimeout(resolve, 40));

const item = (id: string, year: number): JokboItem => ({
  id, setId: "S", year, yearLabel: String(year), number: 1, stem: `문제 ${id}`,
  choices: ["가", "나", "다"], answers: [2], answerMode: "one_of", selectCount: 1, answerStatus: "key",
  allCorrect: false, verification: "verified", explanation: null,
});
const doc: JokboDoc = {
  schema: "jokbo-solve/1",
  lecture: { eventId: "E1", runId: null, number: "1", title: "시험 강의", date: "2026-11-26", currentProfessors: ["가교수"], professorSource: "notes" },
  sections: [
    { kind: "same", professors: ["가교수"], years: ["2025", "2021"], itemIds: ["A25", "A21"] },
    { kind: "other", professors: ["나교수"], years: ["2023", "2018"], itemIds: ["B23", "B18"] },
  ],
  items: [item("A25", 2025), item("A21", 2021), item("B23", 2023), item("B18", 2018)],
};
const doc2: JokboDoc = { ...doc, lecture: { ...doc.lecture, eventId: "E2", title: "다른 강의" } };
const cbl: JokboDoc = {
  ...doc, lecture: { ...doc.lecture, eventId: "E3", title: "교수 바뀐 강의" },
  sections: [{ kind: "other", professors: ["나교수"], years: ["2023", "2018"], itemIds: ["B23", "B18"] }],
  items: [item("B23", 2023), item("B18", 2018)],
};
const docs: Record<string, JokboDoc> = { E1: doc, E2: doc2, E3: cbl };
const saved: Record<string, string> = {};
window.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
  const path = String(input).replace(/^https?:\/\/[^/]+/, "");
  const json = (value: unknown) => new Response(JSON.stringify(value), { status: 200, headers: { "Content-Type": "application/json" } });
  if (path.startsWith("/api/jokbo/marks")) return json({ marks: [] });
  if (path === "/api/me/preferences") {
    if (init?.method === "PATCH") {
      for (const [key, value] of Object.entries(JSON.parse(String(init.body)).values as Record<string, string | null>)) {
        if (value === null) delete saved[key]; else saved[key] = value;
      }
    }
    return json({ values: { ...saved } });
  }
  const id = path.match(/^\/api\/jokbo\/events\/(E\d)$/)?.[1];
  if (id) return json({ eventId: id, audience: "all", items: docs[id].items.length, sameItems: 0, otherItems: 0, unknownItems: 0, doc: docs[id] });
  return json({});
}) as typeof fetch;

const button = (label: string) => [...document.querySelectorAll<HTMLButtonElement>(".jokbo-start button")].find(b => b.textContent?.startsWith(label));
const stem = () => document.querySelector(".jokbo-solve")?.textContent ?? "";

try {
  try { localStorage.clear(); } catch { /* storage may be blocked */ }
  const { JokboPage } = await import("../src/jokbo/JokboPage");
  const mount = (eventId = "E1") => {
    const host = document.getElementById("root")!;
    const root = createRoot(host);
    root.render(<MemoryRouter initialEntries={[`/jokbo/${eventId}`]}><Routes><Route path="/jokbo/:eventId" element={<JokboPage />} /></Routes></MemoryRouter>);
    return root;
  };
  let root = mount();
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(button("최신 해부터")?.getAttribute("aria-checked") === "true", "default order is newest first");
  button("다른 교수까지")!.click();
  await tick();
  button("오래된 해부터")!.click();
  await tick();
  check(button("오래된 해부터")?.getAttribute("aria-checked") === "true", "oldest-first can be picked");
  check(document.querySelector(".mq-card-count")?.textContent === "4", "order does not change the count");
  document.querySelector<HTMLButtonElement>(".mq-start-button")!.click();
  await tick();
  check(stem().includes("문제 B18") && stem().includes("2018"), "oldest year (other professor) comes first");

  root.unmount();
  root = mount();
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(button("오래된 해부터")?.getAttribute("aria-checked") === "true", "order is remembered on the same lecture");

  // 다른 강의에도 같은 범위·순서. 서버(계정)에 간 값이다.
  for (let i = 0; i < 20 && saved["studyez:jokbo-order"] !== "old"; i++) await tick();
  check(saved["studyez:jokbo-scope"] === "more" && saved["studyez:jokbo-order"] === "old", "scope and order are saved to the account");
  root.unmount();
  root = mount("E2");
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(button("다른 교수까지")?.getAttribute("aria-checked") === "true", "scope carries over to another lecture");
  check(button("오래된 해부터")?.getAttribute("aria-checked") === "true", "order carries over to another lecture");

  // 「같은 교수만」으로 돌리고, 같은 교수 문항이 없는 강의에 들어가도 설정은 그대로.
  button("같은 교수만")!.click();
  await tick();
  for (let i = 0; i < 20 && saved["studyez:jokbo-scope"] !== "same"; i++) await tick();
  root.unmount();
  root = mount("E3");
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(button("다른 교수까지")?.getAttribute("aria-checked") === "true", "a lecture without same-professor items shows 다른 교수까지");
  root.unmount();
  root = mount("E2");
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(button("같은 교수만")?.getAttribute("aria-checked") === "true" && saved["studyez:jokbo-scope"] === "same",
    "visiting that lecture does not change the saved scope");

  results.push("ALL PASSED");
  document.getElementById("results")!.textContent = results.join("\n");
} catch (error) {
  results.push(`FAIL ${(error as Error).message}`);
  document.getElementById("results")!.textContent = results.join("\n");
}
