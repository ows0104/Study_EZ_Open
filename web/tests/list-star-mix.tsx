/**
 * 강의 목록 막대의 「별표 모아풀기」(docs/changes/2026-12-10-star-mix-checked). 가짜 API로 StudyOverview만 띄운다.
 * 체크가 없으면 별표 전부, 강의를 체크하면 그 강의(시간표 칸)의 별표만 세고 연다. 체크한 강의에 별표가 없으면 단추가 없다.
 * 계정·서버·학습 기록을 쓰지 않는다.
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { StudyOverview } from "../src/bank/StudyOverview";
import { jokboStarredHref } from "../src/bank/mixLinks";
import type { TimetableEvent } from "../src/types/lectures";
import "../src/styles/base.css";
import "../src/styles/calendar.css";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => { if (!value) { results.push(`FAIL ${message}`); show(); throw new Error(message); } results.push(`PASS ${message}`); show(); };
const tick = (ms = 40) => new Promise(resolve => setTimeout(resolve, ms));
const until = async (test: () => unknown) => { for (let i = 0; i < 150 && !test(); i++) await tick(); };
const $ = (s: string) => document.querySelector<HTMLElement>(s);

const titles = ["연구윤리 강의", "연구윤리 사례학습 1", "연구윤리 사례학습 2", "카이제곱 검정"];
const catalog = titles.map((title, i) => ({ subject: "의학연구", runId: String(i), revision: "fixture", title, policyReady: true, plan: null, sessionId: null,
  summary: { total: 20, learned: 0, recalled: 0, unseen: 20, unready: 0, importantUnseen: 0, newToday: 0, recallChange: 0, recallLearningChange: 0, recallTimeChange: 0, targets: [], score: 0 },
  questionProgress: { total: 60 + i, unseen: 60 + i, recognized: 0, retrieving: 0, retained: 0, reviewDue: 0 } }));
window.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = String(input instanceof Request ? input.url : input);
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  if (url.includes("/api/root-learning")) return json({ lectures: catalog, canManage: false });
  if (url.includes("/api/me/preferences")) return json({ values: {} });
  // 족보는 앞의 세 칸에만 있다. 넷째 강의는 복습 퀴즈만.
  if (url.includes("/api/jokbo/summaries")) return json({ summaries: (JSON.parse(String(init.body)).eventIds as string[]).filter(id => id !== "3")
    .map(eventId => ({ eventId, audience: "all", items: 10, sameItems: 10, otherItems: 0, unknownItems: 0 })) });
  return json({ detail: "fixture" }, 404);
}) as typeof fetch;

const events: TimetableEvent[] = titles.map((title, i) => ({
  id: String(i), date: `2026-12-0${i + 1}`, startTime: "09:00", endTime: "10:00", title: `의학연구 ${i + 14}`, details: title, professor: "박영수",
  category: "lecture", course: "의학연구", slot: i,
  lectures: [{ title, subject: "의학연구", runId: String(i), professors: ["박영수"], grabbed: { pre: false, main: false }, prequizProgress: null, previewSource: null,
    marks: { notesPrev: false, preview: false, prequiz: false, notesCurrent: false, quiz: false, mainQuiz: true }, cardProgress: null,
    mastery: { status: "needs_review", score: 0, scope: "main-quiz", targetCount: 10, fullTargets: 0, ratedTargets: 0 } }],
} as TimetableEvent));

// 별표: 첫 강의 3문항, 셋째 강의 1문항, 이 블럭에 없는 다른 강의(칸 9) 1문항. 둘째·넷째 강의에는 없다.
const stars = ["0", "0", "0", "2", "9"];
let started: string[] | null = null;

async function main() {
  createRoot(document.getElementById("root")!).render(<MemoryRouter><main style={{ padding: "28px 36px" }}>
    <StudyOverview events={events} onStart={() => { }} jokboStarred={{ eventIds: stars, onStart: ids => { started = ids; } }} />
  </main></MemoryRouter>);
  const star = () => $(".pick-bar .is-starred");
  const count = () => star()?.querySelector(".pick-count")?.textContent;
  const pick = (title: string) => $(`.list-row [role="checkbox"][aria-label="${title} 선택"]`)!.click();
  const begin = () => { started = null; star()!.click(); return started as string[] | null; };

  await until(() => star() && document.querySelectorAll(titles.map(t => `[role="checkbox"][aria-label="${t} 선택"]`).join()).length === 4);
  check(count() === "5" && !$(".pick-clear"), "체크 없음: 별표 전부(5)");
  check(begin()?.length === 0 && jokboStarredHref([]) === "/study/jokbo-mix?starred=1", "체크 없음: 강의를 가리지 않고 연다");

  pick(titles[1]);
  await until(() => $(".pick-clear"));
  check($(".pick-bar")?.textContent?.includes("1개 강의") && !star(), "별표 없는 강의만 체크: 별표 모아풀기 단추 없음");

  pick(titles[3]);
  await tick();
  check($(".pick-bar")?.textContent?.includes("2개 강의") && !star(), "별표 없는 강의 둘 체크: 단추 없음");

  pick(titles[0]);
  await until(star);
  check(count() === "3", "별표 3개인 강의를 더 체크: 3");
  const one = begin();
  check(one?.join() === "0" && jokboStarredHref(one!) === "/study/jokbo-mix?starred=1&e=0", "그 강의의 별표만 연다(e=0)");

  pick(titles[2]);
  await until(() => count() === "4");
  const two = begin();
  check(two?.join() === "0,2" && jokboStarredHref(two!) === "/study/jokbo-mix?starred=1&e=0&e=2", "별표 강의 둘 체크: 4, 그 둘만(e=0&e=2). 다른 블럭 별표는 빠진다");

  $(".pick-clear")!.click();
  await until(() => count() === "5");
  check(count() === "5" && begin()?.length === 0, "선택 해제: 다시 전부(5)");
  results.push("ALL PASSED"); show();
}
void main().catch(error => { results.push(`ERROR ${(error as Error).message}`); show(); });
