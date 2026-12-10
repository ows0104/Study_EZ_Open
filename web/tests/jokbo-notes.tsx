/** 족보 내 메모·별표(2026-12-03-jokbo-memo-star): `로 별표(2026-12-08 Q에서 바꿈)(별표 단추는 독의 다음·답 보기 왼쪽), 답을 본 뒤 메모 상자, 시작 화면 「별표만」, 별표 모아풀기(?starred=1). */
import React from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import "../src/styles/base.css";
import type { JokboDoc, JokboItem, JokboItemNote } from "../src/types/jokbo";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => {
  if (!value) throw new Error(message);
  results.push(`PASS ${message}`);
  show();
};
const tick = (ms = 40) => new Promise(resolve => setTimeout(resolve, ms));
const until = async (test: () => unknown) => { for (let i = 0; i < 50 && !test(); i++) await tick(); };
const press = async (key: string, code?: string) => {
  (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent("keydown", {
    key, code: code ?? (key === "q" ? "KeyQ" : key === "`" ? "Backquote" : key === "Enter" ? "Enter" : `Digit${key}`), bubbles: true, cancelable: true }));
  await tick();
};
const $ = <T extends Element>(selector: string) => document.querySelector<T>(selector);
const count = () => $(".pq-count")?.textContent ?? "";
const starOn = () => $(".jokbo-solve .jokbo-star")?.getAttribute("aria-pressed") === "true";

const item = (id: string, n: number): JokboItem => ({
  id, setId: "S", year: 2025, yearLabel: "2025", number: n, stem: `문제 ${id}`,
  choices: ["가", "나", "다"], answers: [2], answerMode: "one_of", selectCount: 1, answerStatus: "key",
  allCorrect: false, verification: "verified", explanation: null,
});
const docOf = (eventId: string, ids: string[]): JokboDoc => ({
  schema: "jokbo-solve/1",
  lecture: { eventId, runId: null, number: eventId.slice(1), title: `강의 ${eventId}`, date: "2026-12-03", currentProfessors: ["가교수"], professorSource: "notes" },
  sections: [{ kind: "same", professors: ["가교수"], years: ["2025"], itemIds: ids }],
  items: ids.map((id, i) => item(id, i + 1)),
});
const docs: Record<string, JokboDoc> = { E1: docOf("E1", ["A1", "A2", "A3"]), E2: docOf("E2", ["B1", "B2"]) };

// 가짜 서버: 메모·별표를 기억한다.
const notes = new Map<string, JokboItemNote>();
const calls: { method: string; path: string; body: unknown }[] = [];
const writes = (tail: string) => calls.filter(c => c.method === "PUT" && c.path.endsWith(tail))
  .map(c => `${c.path.split("/").at(-2)}=${JSON.stringify(Object.values(c.body as object)[Object.keys(c.body as object).length - 1])}`);
window.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = new URL(String(input), location.origin);
  const path = url.pathname;
  const method = init.method ?? "GET";
  const body = init.body ? JSON.parse(String(init.body)) : null;
  calls.push({ method, path: path + url.search, body });
  const json = (value: unknown) => new Response(JSON.stringify(value), { status: 200, headers: { "Content-Type": "application/json" } });
  if (path === "/api/jokbo/notes") {
    let list = [...notes.values()];
    if (url.searchParams.get("eventId")) list = list.filter(n => n.eventId === url.searchParams.get("eventId"));
    if (url.searchParams.get("starred")) list = list.filter(n => n.starred);
    return json({ notes: list });
  }
  const write = path.match(/^\/api\/jokbo\/events\/([^/]+)\/items\/([^/]+)\/(star|memo)$/);
  if (write && method === "PUT") {
    const [, eventId, itemId, kind] = write;
    const row = notes.get(itemId) ?? { itemId, eventId, memo: "", starred: false };
    if (kind === "star") row.starred = body.starred; else row.memo = String(body.text).trim();
    if (row.memo || row.starred) notes.set(itemId, row); else notes.delete(itemId);
    return json(row);
  }
  if (path.startsWith("/api/jokbo/marks")) return json({ marks: [] });
  if (path === "/api/jokbo/run") return json({ run: null, updatedAt: null });
  if (path.endsWith("/answer")) return json({ before: { band: null, markedAt: null, lastResult: null, answeredAt: null } });
  const event = path.match(/^\/api\/jokbo\/events\/([^/]+)$/);
  if (event && docs[event[1]]) { const doc = docs[event[1]]; return json({ eventId: event[1], audience: "all", items: doc.items.length, sameItems: doc.items.length, otherItems: 0, unknownItems: 0, doc }); }
  return json({});
}) as typeof fetch;

let root: Root | null = null;
async function open(path: string) {
  root?.unmount();
  const { JokboPage } = await import("../src/jokbo/JokboPage");
  const { JokboMixPage } = await import("../src/jokbo/JokboMix");
  root = createRoot(document.getElementById("root")!);
  root.render(<MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/jokbo/:eventId" element={<JokboPage />} />
    <Route path="/study/jokbo-mix" element={<JokboMixPage />} />
  </Routes></MemoryRouter>);
  await until(() => $(".mq-start-button") || $(".notice"));
  await tick(120);
}
const startButton = () => [...document.querySelectorAll<HTMLButtonElement>(".mq-start-button")].find(b => b.textContent?.includes("시작"))!;

try {
  // `#look`은 설정 고정물에서 바꿔 둔 족보 카드 차례를 그대로 보려는 것이라 저장값을 지우지 않는다.
  if (location.hash !== "#look") try { localStorage.clear(); } catch { /* storage may be blocked */ }

  // ── 강의 하나 족보
  await open("/jokbo/E1");
  check(!$(".jokbo-star-start"), "no 별표만 button while nothing is starred");
  startButton().click(); await tick();
  check(count() === "족보 1 / 3" && $(".jokbo-solve .jokbo-star") && !starOn(), "the solve card shows an unpressed star");
  check($(".jokbo-dock .jokbo-star + .jokbo-reveal") && !$(".jokbo-meta .jokbo-star"), "the star sits in the dock, just left of 답 보기");
  check($(".jokbo-dock .jokbo-star kbd")?.textContent === "`", "the star button shows the ` shortcut");
  check(!$(".mq-memo"), "no memo box before the answer is shown");

  await press("`");
  check(starOn() && writes("/star").join() === "A1=true", "` stars the question before answering");
  check(count() === "족보 1 / 3" && !$(".jokbo-rate"), "` does not pick a choice or reveal the answer");
  await press("`");
  check(!starOn() && writes("/star").join() === "A1=true,A1=false", "` again removes the star");
  await press("Process", "Backquote");
  check(starOn(), "the same key during Korean input also stars");
  await press("q");
  check(starOn(), "Q no longer toggles the star");
  (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent("keydown", { key: "~", code: "Backquote", shiftKey: true, bubbles: true, cancelable: true }));
  await tick();
  check(!starOn(), "Shift+` toggles the star too");
  await press("`", "");
  check(starOn(), "` works even when only the character is reported");

  await press("2");
  check($(".jokbo-rate") && $(".mq-memo"), "after the answer the memo box appears");
  check($(".jokbo-dock .jokbo-star + .jokbo-put"), "on the answer screen the star sits just left of 오답노트에 담기");
  await press("`");
  check(!starOn(), "` works on the answer screen too");
  await press("`");
  check(starOn(), "and stars it again");

  // 메모는 M으로도 연다(2026-12-09-quiz-memo). 쓰는 동안 M은 글자다.
  const mKey = new KeyboardEvent("keydown", { key: "m", code: "KeyM", bubbles: true, cancelable: true });
  document.body.dispatchEvent(mKey); await tick();
  check(mKey.defaultPrevented && document.activeElement === $(".mq-memo textarea") && $(".mq-memo.is-editing"), "M opens the memo editor on the answer screen");
  $(".mq-memo textarea")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true })); await tick();
  check($(".mq-memo.is-empty button kbd")?.textContent === "M", "Esc closes it; the centered 메모 쓰기 button shows M");

  ($(".mq-memo button") as HTMLButtonElement).click(); await tick();
  const area = $<HTMLTextAreaElement>(".mq-memo textarea")!;
  check(document.activeElement === area, "메모 쓰기 opens a focused textarea");
  const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
  setter.call(area, "선지 3이 헷갈림 `1`"); area.dispatchEvent(new Event("input", { bubbles: true })); await tick();
  const before = writes("/star").length;
  area.dispatchEvent(new KeyboardEvent("keydown", { key: "`", code: "Backquote", bubbles: true, cancelable: true }));
  area.dispatchEvent(new KeyboardEvent("keydown", { key: "1", code: "Digit1", bubbles: true, cancelable: true })); await tick();
  check(writes("/star").length === before && count() === "족보 1 / 3" && starOn(), "typing ` or 1 in the memo neither stars nor rates");
  area.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", ctrlKey: true, bubbles: true, cancelable: true }));
  await until(() => $(".mq-memo-text"));
  check($(".mq-memo-text")?.textContent === "선지 3이 헷갈림 1" && notes.get("A1")?.memo === "선지 3이 헷갈림 `1`", "Ctrl+Enter saves the memo");

  // ── 카드 묶음의 차례·보임(설정 「순서」의 족보 퀴즈, 2026-12-09-quiz-memo). 기본은 문제 > 정답·해설 > 메모.
  if (location.hash !== "#look") {
    const { saveSolveOrder, showSolveBlock, resetSolveOrder } = await import("../src/bank/solveOrder");
    const blocks = () => [...document.querySelectorAll(".jokbo-card > .jokbo-block")].map(b => b.className.replace("jokbo-block is-", "")).join(">");
    const stem = $(".jokbo-stem")!;
    check(blocks() === "question>answer>memo" && parseFloat(getComputedStyle($(".jokbo-answer")!).borderTopWidth) > 0, "default card order: question > answer > memo, dashed line above the answer");
    saveSolveOrder(["memo", "answer", "question"], "jokbo"); await tick();
    check(blocks() === "memo>answer>question" && $(".jokbo-stem") === stem, "the saved order re-arranges the card without re-creating the question");
    check(getComputedStyle($(".mq-memo")!).marginTop === "0px" && parseFloat(getComputedStyle($(".jokbo-block.is-question")!).borderTopWidth) > 0,
      "a memo placed first has no top gap; the question below other blocks gets the dashed line");
    saveSolveOrder(["answer", "question", "memo"], "jokbo"); await tick();
    check(blocks() === "answer>question>memo" && getComputedStyle($(".jokbo-answer")!).borderTopWidth === "0px", "an answer placed first has no dashed line above it");
    showSolveBlock("memo", false, "jokbo"); await tick();
    const hiddenM = new KeyboardEvent("keydown", { key: "m", code: "KeyM", bubbles: true, cancelable: true });
    document.body.dispatchEvent(hiddenM); await tick();
    check(blocks() === "answer>question" && !$(".mq-memo") && !$(".mq-memo textarea"), "hiding the memo removes the box and M opens nothing");
    showSolveBlock("answer", false, "jokbo"); showSolveBlock("question", false, "jokbo"); await tick();
    check(blocks() === "answer>question", "question and answer cannot be hidden");
    resetSolveOrder(); await tick();
    check(blocks() === "question>answer>memo" && $(".mq-memo-text")?.textContent === "선지 3이 헷갈림 1", "reset restores the default order with the memo shown");
  }

  // `#look`: 여기서 멈춘다(별표·메모가 붙은 답 화면을 눈으로 볼 때).
  if (location.hash === "#look") throw new Error("stopped to look (#look)");
  await press("Enter");
  check(count() === "족보 2 / 3" && !starOn() && !$(".mq-memo"), "the next question starts unstarred with no memo box");
  await press("z");
  check(count() === "족보 1 / 3" && starOn() && $(".mq-memo-text")?.textContent === "선지 3이 헷갈림 1", "Z back shows the star and memo again");

  // ── 다시 열면 서버 값으로, 시작 화면에 「별표만」
  notes.set("A3", { itemId: "A3", eventId: "E1", memo: "", starred: true });
  await open("/jokbo/E1");
  await until(() => $(".jokbo-star-start"));
  check($(".jokbo-star-start .mq-card-count")?.textContent === "2", "the start screen offers 별표만 with the starred count");
  ($(".jokbo-star-start") as HTMLButtonElement).click(); await tick();
  check(count() === "족보 1 / 2" && $(".jokbo-stem")?.textContent === "문제 A1" && starOn(), "별표만 solves only the starred questions");
  await press("2");
  check($(".mq-memo-text")?.textContent === "선지 3이 헷갈림 1", "the saved memo shows after answering again");
  await press("Enter"); await press("2"); await press("Enter");
  check($(".jokbo-done") && !calls.some(c => c.path.endsWith("/rounds")), "a 별표만 run is not counted as a round");

  // ── 별표 모아풀기
  notes.set("B2", { itemId: "B2", eventId: "E2", memo: "둘째 강의", starred: true });
  notes.set("B1", { itemId: "B1", eventId: "E2", memo: "별표 없는 메모", starred: false });
  await open("/study/jokbo-mix?starred=1");
  await until(() => startButton() && !startButton().disabled);
  check($("h1")?.textContent === "별표 모아풀기 · 2개 강의", "별표 모아풀기 opens the lectures that have starred questions");
  check(startButton().querySelector(".mq-card-count")?.textContent === "3" && !$(".mq-mix-tiers"), "it counts starred questions only and hides the professor scope");
  startButton().click(); await tick();
  const seen: string[] = [];
  for (let i = 0; i < 3; i++) { seen.push($(".jokbo-stem")!.textContent!); check(starOn(), `starred question ${i + 1} shows its star`); await press("2"); await press("Enter"); }
  check(seen.slice().sort().join() === "문제 A1,문제 A3,문제 B2", "the run holds exactly the starred questions across lectures");
  check($(".jokbo-done") && !calls.some(c => c.path.endsWith("/rounds")), "별표 모아풀기 is not counted as a round");

  // 강의 목록에서 체크한 강의의 별표만(2026-12-10-star-mix-checked): `e=`로 넘긴 칸의 별표 문항만 낸다.
  await open("/study/jokbo-mix?starred=1&e=E2");
  await until(() => startButton() && !startButton().disabled);
  check($("h1")?.textContent === "별표 모아풀기 · 1개 강의" && startButton().querySelector(".mq-card-count")?.textContent === "1",
    "with e= it holds only the starred questions of the checked lectures");
  startButton().click(); await tick();
  check($(".jokbo-stem")?.textContent === "문제 B2", "the only question is the checked lecture's starred one");

  notes.clear();
  await open("/study/jokbo-mix?starred=1");
  check($(".notice")?.textContent?.includes("별표한 문제가 없습니다"), "with no stars it says so");

  results.push("ALL PASSED");
  show();
} catch (error) {
  results.push(`FAIL ${(error as Error).message}`);
  show();
}
