import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { studyDayKey } from "../src/calendar/entries";
import type { TimetableEvent } from "../src/types/lectures";
import "../src/styles/base.css";
import "../src/styles/calendar.css";
import "../src/styles/responsive.css";

// 「오늘」 화면 고정물(2026-12-06-today-home): 계정·API·학습 기록 없이 가짜 응답으로 그린다.
// ?case=mid(기본, 블럭 중간) · new(새 블럭 첫날: 열린 문제·예습 퀴즈 없음) · done(다 끝냄) · fail(카드 수 실패). ?mobile은 좁은 폭.
// ?shell은 앱 껍데기째(좌측 메뉴·경로·시작 화면)로 띄운다. 개발 서버를 VITE_LOCAL_TEST_TOKEN을 넣어 띄웠을 때만 로그인 없이 열린다.
const params = new URLSearchParams(location.search);
const scene = params.get("case") ?? "mid";
const DAY = 86_400_000;
const day = (offset: number) => studyDayKey(Date.now() + offset * DAY);

type Row = { offset: number; start: string; title: string; detail: string; professor: string; category?: TimetableEvent["category"];
  main?: boolean; fresh?: number; due?: number; prequiz?: [number, number]; conversation?: boolean; jokbo?: boolean;
  /** 학습률(%)과 같은 교수 족보 3문제 중 푼 수(2026-12-08-today-planner). */ rate?: number; jokboSeen?: number };
const rows: Row[] = scene === "new" ? [
  { offset: 0, start: "09:00", title: "의학연구 1 1", detail: "서론: 연구방법론 총론", professor: "신애선" },
  { offset: 0, start: "10:00", title: "의학연구 1 2", detail: "연구설계-1: 사례군연구, 단면연구", professor: "이동욱" },
  { offset: 1, start: "09:00", title: "의학연구 1 3", detail: "연구설계-2: 환자대조군 연구", professor: "이동욱" },
  { offset: 5, start: "09:00", title: "의학연구 1 시험", detail: "", professor: "", category: "exam" },
] : [
  { offset: -2, start: "09:00", title: "의학연구 1 1", detail: "연구설계-1: 사례군연구, 단면연구", professor: "이동욱", main: true, due: scene === "done" ? 0 : 21, jokbo: true, rate: 62, jokboSeen: scene === "done" ? 3 : 0 },
  { offset: -2, start: "10:00", title: "의학연구 1 2", detail: "연구설계-2: 환자대조군 연구", professor: "이동욱", main: true, fresh: scene === "done" ? 0 : 22, due: scene === "done" ? 0 : 14, jokbo: true, rate: 48, jokboSeen: 3 },  // 지난 수업의 새 카드: 밀린 복습
  { offset: -1, start: "09:00", title: "의학연구 1 3", detail: "연구설계-3: 코호트연구", professor: "박수경", main: true, due: 0, jokbo: true, rate: scene === "done" ? 55 : 18, jokboSeen: scene === "done" ? 3 : 1 },
  { offset: 0, start: "09:00", title: "의학연구 1 4", detail: "통계강의-3: 카이제곱 및 피셔정확성검정, McNemar", professor: "민경복", main: true, fresh: scene === "done" ? 0 : 34, due: 0 },
  { offset: 0, start: "10:00", title: "의학연구 1 5", detail: "통계강의-4: 로짓회귀분석 및 반복측정 자료분석", professor: "한서경", main: true, fresh: scene === "done" ? 0 : 28, due: scene === "done" ? 0 : 5 },
  { offset: 0, start: "11:00", title: "의학연구 1 6", detail: "연구윤리 사례학습", professor: "박영수" },
  { offset: 0, start: "13:00", title: "의학연구 1 실습 1", detail: "연구계획서 작성법", professor: "이동욱", category: "practice" },
  { offset: 1, start: "09:00", title: "의학연구 1 7", detail: "통계강의-5: 생존분석", professor: "한서경", prequiz: [20, 20], conversation: true },
  { offset: 1, start: "10:00", title: "의학연구 1 8", detail: "통계강의-6: 연구대상수 산출", professor: "이동욱", prequiz: scene === "done" ? [20, 20] : [8, 20], conversation: true },
  { offset: 1, start: "13:00", title: "의학연구 1 실습 2", detail: "개별 연구계획서 작성", professor: "이동욱", category: "practice", prequiz: [0, 10] },
  { offset: 2, start: "09:00", title: "의학연구 1 시험", detail: "", professor: "", category: "exam" },
];
const catalog: unknown[] = [];
const jokbo: string[] = [];
const jokboSeen = new Map<string, number>();
const events: TimetableEvent[] = rows.map((row, i) => {
  const id = `e${i}`;
  const lecture = row.category === "exam" ? null : { subject: "의학연구 1", runId: `r${i}`, title: row.detail, professors: [row.professor],
    grabbed: { pre: false, main: false }, studyLoaded: true, previewSource: null, cardProgress: null, mastery: null,
    prequizProgress: row.prequiz ? { answered: row.prequiz[0], total: row.prequiz[1] } : null,
    marks: { notesPrev: false, preview: Boolean(row.conversation), prequiz: Boolean(row.prequiz), notesCurrent: false, quiz: false, mainQuiz: Boolean(row.main) } };
  if (row.main) catalog.push({ subject: "의학연구 1", runId: `r${i}`, revision: "fixture", title: row.detail, policyReady: true, plan: null, sessionId: null,
    summary: row.rate === undefined ? null : { score: row.rate }, questionProgress: { total: 80, unseen: row.fresh ?? 0, recognized: 10, retrieving: 30, retained: 6, reviewDue: row.due ?? 0, newToday: row.fresh ?? 0 } });
  if (row.jokbo) { jokbo.push(id); jokboSeen.set(id, row.jokboSeen ?? 0); }
  return { id, date: day(row.offset), startTime: row.start, endTime: "", title: row.title, details: row.detail, professor: row.professor,
    category: row.category ?? "lecture", course: "의학연구 1", slot: i, lectures: lecture ? [lecture] : [], jokboRounds: 0 };
});
if (scene === "mid") localStorage.setItem("jokbo-run:mix", JSON.stringify({ v: 1, eventIds: jokbo, items: Array.from({ length: 30 }, (_, i) => `e0~${i}`),
  results: Array.from({ length: 11 }, (_, i) => ({ id: `e0~${i}`, verdict: "correct", picked: [0], band: null })), shown: false, full: true, at: Date.now() }));
else localStorage.removeItem("jokbo-run:mix");

let shortcutBindings: unknown = {};
window.fetch = async function (input: RequestInfo | URL, init?: RequestInit) {
  const url = new URL(String(input instanceof Request ? input.url : input), location.origin);
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  if (url.pathname === "/api/me") return json({ id: "today-fixture", email: "student@example.com", isAdmin: false, canManage: false, isApproved: true });
  if (url.pathname === "/api/timetable") return json({ events });
  if (url.pathname === "/api/root-learning") return scene === "fail" ? json({ detail: "fixture" }, 500) : json({ lectures: catalog });
  if (url.pathname === "/api/me/study-hidden") return json({ keys: [] });
  // 단축키(설정의 자판): 이 화면 동안만 기억한다.
  if (url.pathname === "/api/me/shortcuts") {
    const req = input instanceof Request ? input : null;
    const body = init?.body ?? (req ? await req.text() : null);
    if ((init?.method ?? req?.method) === "PUT" && body) shortcutBindings = JSON.parse(String(body)).bindings ?? {};
    return json({ bindings: shortcutBindings });
  }
  if (url.pathname === "/api/notices") return json([]);
  if (url.pathname === "/api/jokbo/summaries") return json({ summaries: jokbo.map(eventId => ({ eventId, audience: "all", items: 10, sameItems: 3, otherItems: 7, unknownItems: 0, sameSeen: jokboSeen.get(eventId) ?? 0 })) });
  // 강의 패널(2026-12-06-panel-names-guide): 캘린더에서 칸을 눌렀을 때 받는 것들.
  const lectureAt = (subject: string, runId: string) => events.find(e => e.lectures.some(l => l.subject === subject && l.runId === runId));
  const parts = url.pathname.split("/").map(decodeURIComponent);
  if (parts[2] === "lectures" && parts.length === 5) {
    const event = lectureAt(parts[3], parts[4]);
    const row = event ? rows[events.indexOf(event)] : null;
    if (!event || !row) return json({ detail: "fixture" }, 404);
    return json({ subject: parts[3], runId: parts[4], title: row.detail, course: event.course, date: event.date, professors: [row.professor],
      files: [{ id: "prev", kind: "notes_prev", filename: `[251204_0${events.indexOf(event)}]${row.detail}(${row.professor})_필기자v2.pdf`, sizeBytes: 1000 },
        ...(row.main ? [{ id: "cur", kind: "notes_current", filename: `[261204_0${events.indexOf(event)}]${row.detail}(${row.professor})_필기자v1.pdf`, sizeBytes: 1000 },
          { id: "deck", kind: "main_apkg", filename: "main.apkg", sizeBytes: 1000 }] : []),
        ...(row.prequiz ? [{ id: "predeck", kind: "pre_apkg", filename: "pre.apkg", sizeBytes: 1000 }] : [])],
      preview: row.conversation || row.main ? { provider: "chatgpt", shareUrl: "https://chatgpt.com/share/fixture" } : null,
      myPreview: null, myReview: null, previewSource: null, mastery: null, noteReads: row.main ? 1 : 0, myMemo: "",
      prequiz: row.prequiz ? { itemCount: row.prequiz[1], answered: row.prequiz[0] } : row.main ? { itemCount: 20, answered: 20 } : null });
  }
  if (url.pathname === "/api/timetable/study-progress") return json({ lectures: [] });
  if (parts[2] === "main-quiz" && parts[6] === "entry") {
    const overview = catalog.find(c => (c as { runId: string }).runId === parts[5]);
    return overview ? json({ mode: "structured", overview: { ...(overview as object), summary: { score: 42 }, conceptMap: true } }) : json({ detail: "fixture" }, 404);
  }
  if (parts[2] === "jokbo" && parts[3] === "events" && parts[5] === "summary")
    return jokbo.includes(parts[4]) ? json({ eventId: parts[4], audience: "all", items: 24, sameItems: 10, otherItems: 12, unknownItems: 2 }) : json({ detail: "fixture" }, 404);
  if (url.pathname.endsWith("-prompt")) return json({ prompt: "" });
  return json({ detail: "fixture" }, 404);
};

if (params.has("shell")) {
  // 앱은 주소창을 읽는다. 사이트 주소(`/`)로 들어온 것처럼 맞춘 뒤 껍데기를 올린다.
  history.replaceState(null, "", params.get("shell") || "/");
  const { default: App } = await import("../src/App");
  createRoot(document.getElementById("root")!).render(<App />);
} else {
  const { TodayPage } = await import("../src/today/TodayPage");
  /** 단추가 가는 주소를 화면에 적어 검사가 읽는다. */
  function Where() {
    const { pathname, search } = useLocation();
    return <p id="where" role="status">{pathname}{search}</p>;
  }
  createRoot(document.getElementById("root")!).render(<MemoryRouter initialEntries={["/today"]}><main style={{ padding: "28px 36px" }}>
    <div style={params.has("mobile") ? { width: 358, maxWidth: "100%", margin: "0 auto" } : undefined}>
      <Routes><Route path="/today" element={<TodayPage />} /><Route path="*" element={<Where />} /></Routes>
    </div>
  </main></MemoryRouter>);
}
