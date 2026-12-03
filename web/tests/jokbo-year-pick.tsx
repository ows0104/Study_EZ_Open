/** 족보 강의별 진입 화면: 같은 교수 기출도 연도별로 고른다(2026-12-03). 고른 연도는 강의별로 기억. */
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
  lecture: { eventId: "E1", runId: null, number: "1", title: "시험 강의", date: "2026-12-03", currentProfessors: ["가교수"], professorSource: "notes" },
  sections: [
    { kind: "same", professors: ["가교수"], years: ["2025", "2021"], itemIds: ["A25", "A25b", "A21"] },
    { kind: "other", professors: ["나교수"], years: ["2023"], itemIds: ["B23"] },
  ],
  items: [item("A25", 2025), item("A25b", 2025), item("A21", 2021), item("B23", 2023)],
};
window.fetch = (async (input: RequestInfo | URL) => {
  const path = String(input).replace(/^https?:\/\/[^/]+/, "");
  const json = (value: unknown) => new Response(JSON.stringify(value), { status: 200, headers: { "Content-Type": "application/json" } });
  if (path.startsWith("/api/jokbo/marks")) return json({ marks: [] });
  if (path === "/api/jokbo/events/E1") return json({ eventId: "E1", audience: "all", items: 4, sameItems: 3, otherItems: 1, unknownItems: 0, doc });
  return json({});
}) as typeof fetch;

const row = (label: string) => document.querySelector<HTMLElement>(`.jokbo-years[aria-label="${label}"]`);
const inRow = (label: string, text: string) => [...(row(label)?.querySelectorAll<HTMLButtonElement>("button") ?? [])].find(b => b.textContent?.startsWith(text));
const button = (label: string) => [...document.querySelectorAll<HTMLButtonElement>(".jokbo-start button")].find(b => b.textContent?.startsWith(label));
const count = () => document.querySelector(".jokbo-start-actions .mq-card-count:last-child")?.textContent;
const stem = () => document.querySelector(".jokbo-solve")?.textContent ?? "";

try {
  try { localStorage.clear(); } catch { /* storage may be blocked */ }
  const { JokboPage } = await import("../src/jokbo/JokboPage");
  const mount = () => {
    const root = createRoot(document.getElementById("root")!);
    root.render(<MemoryRouter initialEntries={["/jokbo/E1"]}><Routes><Route path="/jokbo/:eventId" element={<JokboPage />} /></Routes></MemoryRouter>);
    return root;
  };
  let root = mount();
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(button("같은 교수만")?.getAttribute("aria-checked") === "true", "starts on same professor");
  check(row("같은 교수 연도"), "same-professor year row is shown");
  check(inRow("같은 교수 연도", "2025")?.getAttribute("aria-pressed") === "true" && inRow("같은 교수 연도", "2021")?.getAttribute("aria-pressed") === "true", "all same years on by default");
  check(count() === "3", "default count is all same-professor items");
  inRow("같은 교수 연도", "2025")!.click();
  await tick();
  check(count() === "1", "turning 2025 off leaves only 2021");
  check(inRow("같은 교수 연도", "전체")?.getAttribute("aria-pressed") === "false", "전체 is off when a year is off");
  button("다른 교수까지")!.click();
  await tick();
  check(row("다른 교수 연도") && count() === "2", "other professors add on top of the picked same years");

  root.unmount();
  root = mount();
  for (let i = 0; i < 20 && !document.querySelector(".mq-start-button"); i++) await tick();
  check(inRow("같은 교수 연도", "2025")?.getAttribute("aria-pressed") === "false" && count() === "2", "picked same years are remembered per lecture");
  button("같은 교수만")!.click();
  await tick();
  document.querySelector<HTMLButtonElement>(".jokbo-start-actions .mq-start-button:last-child")!.click();
  await tick();
  check(stem().includes("문제 A21"), "solving starts with the picked year");
  results.push("ALL PASSED");
  document.getElementById("results")!.textContent = results.join("\n");
} catch (error) {
  results.push(`FAIL ${(error as Error).message}`);
  document.getElementById("results")!.textContent = results.join("\n");
}
