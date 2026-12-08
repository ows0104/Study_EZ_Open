/**
 * 복습 퀴즈 별표 모아풀기 시작 화면(docs/changes/2026-12-08-mq-star). 가짜 API로 RootBatchPage만 띄운다.
 * `?starred=1`: 제목 「별표 모아풀기」, 수는 서버의 별표 과제 수, 복습 주기·미열람 스위치 없음,
 * 시작하면 회차 요청에 starred만(wrong·unseen 없이) 간다. 같은 강의의 보통 모아풀기는 그대로다.
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import "../src/styles/base.css";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => { if (!value) throw new Error(message); results.push(`PASS ${message}`); show(); };
const tick = (ms = 40) => new Promise(resolve => setTimeout(resolve, ms));
const until = async (test: () => unknown) => { for (let i = 0; i < 150 && !test(); i++) await tick(); };
const $ = (s: string) => document.querySelector<HTMLElement>(s);
const $$ = (s: string) => [...document.querySelectorAll<HTMLElement>(s)];

const tiers = (e: number, c: number, i: number, o: number) => ({ Essential: e, Core: c, Important: i, Optional: o });
const counts = { Essential: { unseen: 4, due: 3, later: 2 }, Core: { unseen: 4, due: 3, later: 2 }, Important: { unseen: 1, due: 1, later: 1 }, Optional: { unseen: 0, due: 0, later: 0 } };
const calls: { method: string; path: string; body: any }[] = [];
window.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const path = decodeURIComponent(new URL(String(input), location.origin).pathname);
  const method = init.method ?? "GET";
  const body = init.body ? JSON.parse(String(init.body)) : null;
  calls.push({ method, path, body });
  const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } });
  if (path === "/api/me/preferences") return json({ values: {} });
  if (path.endsWith("/mix") && method === "GET") return json({ revision: "r1", title: path.includes("261103_02") ? "지혈과 혈전" : "항응고제", counts,
    wrong: tiers(1, 0, 0, 0), starred: path.includes("261103_02") ? tiers(1, 1, 0, 0) : tiers(0, 0, 1, 0), focus: ["Core"], open: [], closed: [] });
  if (path.endsWith("/mix-sessions")) return json({ detail: "고른 조건에 맞는 문항이 없습니다." }, 409);   // 요청 몸만 본다
  return json({});
}) as typeof fetch;

async function main() {
  const { RootBatchPage } = await import("../src/bank/RootBatch");
  const root = createRoot(document.getElementById("root")!);
  const open = (search: string) => root.render(<MemoryRouter key={search} initialEntries={[`/study/mix?${search}`]}><div className="app-shell"><div className="app-column"><main className="app-main">
    <Routes><Route path="/study/mix" element={<RootBatchPage />} /><Route path="*" element={<p>다른 화면</p>} /></Routes></main></div></div></MemoryRouter>);

  open("l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261103_02&l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261105_01&starred=1");
  await until(() => $(".mq-start-button .mq-card-count")?.textContent === "3");
  check($("h1")?.textContent === "별표 모아풀기 · 2개 강의", "제목 「별표 모아풀기」");
  check($(".mq-start-button .mq-card-count")?.textContent === "3", "수는 별표 과제(2 + 1), 저장한 중요도(Core만)가 아니라 전부");
  const toggles = $$(".mq-mix-checks button.toggle").map(b => b.textContent);
  check(!toggles.some(t => t?.includes("복습 주기")) && !toggles.some(t => t?.includes("미열람")) && toggles.some(t => t?.includes("선행")),
    "복습 주기·미열람 스위치 없음, 선행 문항 포함은 있음");
  check(!$$("a").some(a => a.textContent?.includes("강의 다시 선택")), "강의 다시 선택 없음");
  $(".mq-start-button")!.click();
  await until(() => calls.some(c => c.path.endsWith("/mix-sessions")));
  const sent = calls.filter(c => c.path.endsWith("/mix-sessions")).map(c => c.body);
  check(sent.length >= 1 && sent.every(b => b.starred === true && !b.wrong && b.unseen === false && b.ignoreSchedule === false),
    "시작 요청: starred만(wrong 없음, 주기·미열람 끔)");

  // 같은 강의의 보통 모아풀기는 그대로(저장한 중요도 Core의 복습 대상 3).
  calls.length = 0;
  open("l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261103_02");
  await until(() => $("h1")?.textContent?.startsWith("모아풀기") && $(".mq-start-button .mq-card-count")?.textContent !== "…");
  check($("h1")?.textContent === "모아풀기 · 1개 강의" && $$(".mq-mix-checks button.toggle").some(b => b.textContent?.includes("미열람")), "보통 모아풀기는 그대로");
  results.push("ALL PASSED"); show();
}
main().catch(error => { results.push(`FAIL ${(error as Error).message}`); show(); });
