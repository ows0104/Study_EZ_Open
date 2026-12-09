import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { CalendarPage } from "../src/calendar/CalendarPage";
import { startFirstScreen } from "../src/firstScreen";
import type { TimetableEvent } from "../src/types/lectures";
import "../src/styles/base.css";
import "../src/styles/calendar.css";

const options = new URLSearchParams(location.search);
const requests: string[] = [];
const releases: (() => void)[] = [];
let learningRequests = 0;
Object.assign(window, { calendarTest: { requests, release: () => releases.shift()?.() } });
const events: TimetableEvent[] = ["2026-10-16", "2026-10-19"].map((date, i) => ({
  id: `event-${i}`, title: `시간표 강의 ${i}`, details: `시간표 강의 ${i}`, date,
  startTime: "09:00", endTime: "10:00", professor: "교수", category: "lecture", course: "과목", slot: 1,
  lectures: [{ subject: "subject", runId: `run-${i}`, title: `시간표 강의 ${i}`, professors: [], studyLoaded: false,
    marks: { notesPrev: false, preview: false, prequiz: false, notesCurrent: false, quiz: true, mainQuiz: true },
    grabbed: { pre: false, main: false }, prequizProgress: null, mastery: null, cardProgress: null }],
}));
window.fetch = async (input, init) => {
  const url = new URL(String(input), location.origin);
  requests.push(url.pathname + url.search);
  let result: object;
  if (url.pathname === "/api/me") result = { id: "calendar-test", isAdmin: !options.has("student"), canManage: !options.has("student"), isApproved: true };
  else if (url.pathname === "/api/timetable") {
    if (url.searchParams.get("include_study") === "false") result = { events };
    else {
      learningRequests++;
      if (options.has("learningFail") && learningRequests === 1)
        return new Response(JSON.stringify({ detail: "학습률 조회 실패" }), { status: 500 });
      await new Promise<void>((resolve, reject) => {
        releases.push(resolve);
        init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
      });
      result = { events: events.filter(e => e.date >= url.searchParams.get("start")! && e.date <= url.searchParams.get("end")!)
        .map(e => ({ ...e, lectures: e.lectures.map(l => ({ ...l, studyLoaded: true,
          marks: { ...l.marks, prequiz: true }, prequizProgress: { total: 4, answered: 2 },
          mastery: { score: 50, status: "needs_review", scope: "core", conceptCount: 1,
            masteredConcepts: 0, weakConcepts: 1, assessedDirections: 1, totalDirections: 1, weakest: [] },
        })) })) };
    }
  } else if (url.pathname === "/api/timetable/study-progress") result = { lectures: [] };
  else if (url.pathname === "/api/bundles/decks") result = { decks: [] };
  // 족보(2026-12-09-jokbo-panel-instant): event-0에만 있다. 캘린더가 보이는 주의 요약을 미리 받고,
  // 패널이 따로 묻는 칸 하나의 요약은 답하지 않는다 — 패널은 미리 받은 값만으로 처음부터 그려야 한다.
  else if (url.pathname === "/api/jokbo/summaries") {
    const asked: string[] = JSON.parse(String(init?.body ?? "{}")).eventIds ?? [];
    result = { summaries: asked.filter(id => id === "event-0").map(eventId => ({
      eventId, audience: "all", items: 12, sameItems: 8, otherItems: 4, unknownItems: 0 })) };
  } else if (/^\/api\/jokbo\/events\/[^/]+\/summary$/.test(url.pathname)) return new Promise<Response>(() => {});
  else if (/^\/api\/lectures\/subject\/run-\d$/.test(url.pathname)) result = {
    subject: "subject", runId: url.pathname.slice(-5), uid: "one", date: url.pathname.endsWith("0") ? "2026-10-16" : "2026-10-19", slot: 1, slotEnd: 1,
    startTime: "09:00", title: `시간표 강의 ${url.pathname.slice(-1)}`, professors: [], author: "", version: null, course: "과목",
    // ?made = 예습 퀴즈 덱·복습 퀴즈 공개판이 있다, ?stale = 그 뒤 재료가 바뀌었다(2026-12-08 만들기 단추 색 검사)
    files: options.has("made") ? [{ id: "pre-0", kind: "pre_apkg", label: "Pre-Quiz 덱", filename: "pre.apkg", sizeBytes: 1024 }] : [],
    // ?share = 공통 대화만, ?chat = 공통 대화 + 거기서 이어 물은 내 대화(2026-12-06 예습 대화 줄 검사)
    preview: options.has("share") || options.has("chat") ? { provider: "chatgpt", shareUrl: "https://chatgpt.com/share/common-0" } : null,
    myPreview: options.has("chat") ? { provider: "chatgpt", conversationUrl: "https://chatgpt.com/c/mine-0" } : null,
    myReview: null, prequiz: null, mainquiz: null,
    bank: null, bankSources: [], mastery: null,
  };
  else if (url.pathname.endsWith("/prequiz-job") || url.pathname.endsWith("/deck-job")) result = { job: null, runner: null, materialsChanged: options.has("stale") };
  else if (url.pathname.endsWith("/generation")) result = {
    generation: options.has("made") ? { id: "g0", requestId: "g0", jobId: 1, state: "done", stage: "", message: "", published: true, privatePilot: false,
      pipeline: "map-tree/6", authoring: "cli", input: { conceptMap: "", points: "", scope: "", examDate: null, inputMode: "source" } } : null,
    materialsReady: true, materialsChanged: options.has("stale"),
    // 무엇이 바뀌었나(2026-12-09-remake-changed-materials).
    materialsChanges: options.has("stale") ? [
      { kind: "notes_current", label: "올해 필기", change: "new-file", before: ["연구설계-5(신애선)_임재민v1.pdf"],
        after: ["연구설계-5(신애선)_임재민v2.pdf"], uploadedAt: "2026-12-08T04:11:00+00:00" },
      { kind: "jokbo", label: "족보", change: "reuploaded", before: ["족보 연구대상의 타당성.pdf"],
        after: ["족보 연구대상의 타당성.pdf"], uploadedAt: "2026-12-08T06:23:00+00:00" },
    ] : [],
  };
  else throw new Error(`Unexpected API ${url.pathname}`);
  return new Response(JSON.stringify(result), { headers: { "Content-Type": "application/json" } });
};
// 실제 앱처럼 me와 가벼운 시간표만 미리 띄운다.
startFirstScreen(true);
createRoot(document.getElementById("root")!).render(<StrictMode><MemoryRouter initialEntries={["/?date=2026-10-16"]}>
  <main style={{ padding: 16 }}><CalendarPage /></main>
</MemoryRouter></StrictMode>);
