import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { getMe } from "../src/firstScreen";
import type { TimetableEvent } from "../src/types/lectures";
import "../src/styles/base.css";

const options = new URLSearchParams(location.search);
const deleted = new Set<string>();
let hidden: string[] = JSON.parse(localStorage.getItem("test-hidden") ?? "[]");
const requests: string[] = [];
const progressRequests: { subject: string; runId: string }[][] = [];
const releases: (() => void)[] = [];
// Main-Quiz 요약(/api/root-learning). ?lazy에서는 releaseRoot()까지 붙잡는다 — 운영에서 가장 느린 요청.
// 요청마다 물은 강의 키(`lecture=과목/runId`, 2026-11-24-lecture-list-block-scope)를 남긴다.
const rootRequests: string[][] = [];
const rootReleases: (() => void)[] = [];
Object.assign(window, { studyTest: { requests, progressRequests, release: () => releases.shift()?.(),
  rootRequests, releaseRoot: () => rootReleases.shift()?.() } });
let publicationReady = false;
Object.assign(window, { setPublicationReady: () => { publicationReady = true; } });
const events = (): TimetableEvent[] => ["약력학", "약물대사", "예정 강의"].map((title, i) => ({
  id: String(i), title, date: `2026-10-0${i + 1}`, startTime: "09:00", endTime: "10:00",
  details: title, professor: "", category: "lecture", course: "약리학", slot: i + 1,
  lectures: i === 2 && !options.has("linked") ? [] : [{ title, subject: "약리학", runId: String(i), professors: [],
    grabbed: { pre: false, main: false }, prequizProgress: null,
    marks: { notesPrev: false, preview: false, prequiz: false, notesCurrent: true, quiz: !deleted.has(String(i)) },
    bankTimeline: deleted.has(String(i)) ? null : { builtAt: "2026-10-16T00:00:00Z", deleteVersion: options.has("student") ? undefined : `v${i}` },
    cardProgress: deleted.has(String(i)) ? null : { total: 100, seen: 80, unseen: 20, recognized: 15, retrieving: 40, retained: 25, newRemaining: 23, reviewDue: 12, suspended: 2 },
  }],
}));
// ?lazy: 2026-11-11부터 강의 목록은 Main-Quiz 하나(marks.mainQuiz)로 열린다.
const mainQuizLecture = () => ({ ...events()[0].lectures[0], marks: { ...events()[0].lectures[0].marks, mainQuiz: true } });
const lazyEvents = (): TimetableEvent[] => [
  { ...events()[0], lectures: Array.from({ length: 10 }, (_, i) => ({ ...mainQuizLecture(), runId: String(i), title: `강의 ${i}` })) },
  { ...events()[0], id: "other", date: "2026-09-01", course: "다른 블록",
    lectures: [{ ...mainQuizLecture(), subject: "다른 과목", runId: "other", title: "다른 강의" }] },
  // 족보만 있는 칸(필기 전, 2026-11-18-jokbo-mix): Main-Quiz가 없어도 족보 모아풀기로 고를 수 있다.
  { ...events()[0], id: "j", date: "2026-10-02", title: "족보만", details: "족보만", lectures: [] },
];
window.fetch = async (input, init) => {
  const url = new URL(String(input), location.origin);
  const path = decodeURIComponent(url.pathname);
  let result: object;
  if (path === "/api/me") result = { id: "management-test", isAdmin: !options.has("student"), canManage: !options.has("student"), isApproved: true };
  else if (path === "/api/timetable/quiz-publication") result = { lectures: Array.from({ length: 10 }, (_, i) => ({
    subject: "약리학", runId: String(i), title: `강의 ${i}`, shareUrl: i === 0 ? "https://chatgpt.com/share/test" : "",
    responseSource: i === 0 && options.has("manual") ? "manual" : "link",
    link: { state: i === 0 ? "complete" : "missing", sinceCutoff: i === 0, completedAt: i === 0 ? "2026-10-15T03:00:00Z" : null, questionCount: i === 0 ? 75 : 0, checkedAt: "2026-10-17T00:00:00Z" },
    upload: { sinceCutoff: i === 0, current: i === 0 && publicationReady, builtAt: i === 0 ? "2026-10-16T00:00:00Z" : null },
    job: i === 0 && !publicationReady ? { state: "running", stage: "필수 검수" } : null,
  })) };
  else if (path === "/bank-prompt.json") result = { version: "1.99", template: "Version: 1.99\n{{title}}\n{{sources}}\nSTUDYEZ_BANK_COMPLETE" };
  else if (/^\/api\/lectures\/약리학\/\d+\/files\//.test(path)) result = { url: "/test-source.pdf" };
  else if (/^\/api\/lectures\/약리학\/\d+$/.test(path)) result = { title: "시험 강의", subject: "약리학", runId: path.split("/").at(-1), examDate: "2026-10-20",
    bankSources: [{ id: "S1", assetId: "notes1", kind: "notes_current", filename: "시험 강의.pdf", contentType: "application/pdf" }] };
  else if (path === "/api/timetable") {
    const rows = options.has("lazy") ? lazyEvents() : events();
    result = { events: url.searchParams.get("include_study") === "false"
      ? rows.map(e => ({ ...e, lectures: e.lectures.map(l => ({ ...l, studyLoaded: false, mastery: null,
        cardProgress: null })) })) : rows };
  } else if (path === "/api/jokbo/summaries") {
    const ids: string[] = JSON.parse(String(init?.body ?? "{}")).eventIds ?? [];
    result = { summaries: ids.filter(id => id === "0" || id === "j").map(eventId => ({ eventId, audience: "all", items: 5, sameItems: 3, otherItems: 2, unknownItems: 0 })) };
  } else if (path === "/api/root-learning") {
    const asked = url.searchParams.getAll("lecture");
    rootRequests.push(asked);
    if (options.has("lazy")) await new Promise<void>(resolve => rootReleases.push(resolve));
    if (options.has("rootError")) return new Response(JSON.stringify({ detail: "요약 실패" }), { status: 500 });
    result = { canManage: false, lectures: lazyEvents().flatMap(e => e.lectures)
      .filter(l => !asked.length || asked.includes(`${l.subject}/${l.runId}`)).map(l => ({
      subject: l.subject, runId: l.runId, revision: "r1", title: l.title, policyReady: true, plan: null, sessionId: null,
      summary: { score: 50 },
      questionProgress: { total: 100, unseen: 20, recognized: 15, retrieving: 40, retained: 25, reviewDue: 12, newToday: 7 } })) };
  } else if (path === "/api/timetable/study-progress") {
    const lectures = JSON.parse(String(init?.body)).lectures as { subject: string; runId: string }[];
    progressRequests.push(lectures);
    if (options.has("progressError") && progressRequests.length === 1)
      return new Response(JSON.stringify({ detail: "학습 현황 조회 실패" }), { status: 500 });
    if (options.has("lazy")) await new Promise<void>((resolve, reject) => {
      releases.push(resolve);
      init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
    });
    result = { lectures: lectures.map(key => {
      const l = (options.has("lazy") ? lazyEvents() : events()).flatMap(e => e.lectures)
        .find(l => l.subject === key.subject && l.runId === key.runId);
      return { ...key, ready: l?.marks.quiz ?? false, mastery: l?.mastery, cardProgress: l?.cardProgress };
    }) };
  }
  else if (path === "/api/me/study-hidden") {
    if (init?.method === "PATCH") {
      const payload = JSON.parse(String(init.body));
      if (options.has("hideError")) return new Response(JSON.stringify({ detail: "숨김 저장 실패" }), { status: 500 });
      hidden = payload.hidden ? [...new Set([...hidden, ...payload.keys])] : hidden.filter(k => !payload.keys.includes(k));
      localStorage.setItem("test-hidden", JSON.stringify(hidden));
    }
    result = { keys: hidden };
  } else if (path.endsWith("/bank") && init?.method === "DELETE") {
    const run = path.split("/").at(-2)!;
    requests.push(run);
    if (options.has("fail") && run === "1") return new Response(JSON.stringify({ detail: "생성 작업이 진행 중입니다." }), { status: 409 });
    deleted.add(run); result = { deleted: true, archiveId: requests.length };
  } else throw new Error(`Unexpected API ${path}`);
  return new Response(JSON.stringify(result), { headers: { "Content-Type": "application/json" } });
};
if (options.has("lazy")) history.replaceState(null, "", "/study");
await getMe();
const { BankBatchPage } = await import("../src/bank/BankBatch");
const { readMix, readJokboMix } = await import("../src/bank/mixLinks");
// 「모아풀기」는 Main-Quiz 모아풀기 주소로 간다(2026-11-18). 여기서는 그 주소가 고른 강의를 그대로 싣는지만 본다.
function MixProbe() {
  const { search } = useLocation();
  return <p role="status" aria-label="모아풀기 주소">{JSON.stringify(readMix(new URLSearchParams(search)))}</p>;
}
function JokboMixProbe() {
  const { search } = useLocation();
  return <p role="status" aria-label="족보 모아풀기 주소">{JSON.stringify(readJokboMix(new URLSearchParams(search)))}</p>;
}
createRoot(document.getElementById("root")!).render(<MemoryRouter><main style={{ padding: 16 }}><Routes>
  <Route path="/study/mix" element={<MixProbe />} />
  <Route path="/study/jokbo-mix" element={<JokboMixProbe />} />
  <Route path="*" element={<BankBatchPage />} />
</Routes></main></MemoryRouter>);
