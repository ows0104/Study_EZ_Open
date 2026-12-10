/* 탭 제목 확인용 고정물(2026-12-10-tab-title): 실제 App(좌측 메뉴·주소 이동 포함)을 가짜 API로 띄운다.
 * 서버·운영 DB를 부르지 않는다. VITE_LOCAL_TEST_TOKEN=local-test-token으로 띄운 뒤 /tests/page-title.html?path=/calendar
 * 화면을 오가며 탭 제목(document.title)을 본다. 새로 고침하면 고정물을 벗어나므로 이 주소로 다시 연다. */
import { createRoot } from "react-dom/client";
import App from "../src/App";
import { applyAccent } from "../src/theme";
import type { TimetableEvent } from "../src/types/lectures";
import data from "./redesign-shell-data.json";
import "../src/styles/base.css";
import "../src/styles/calendar.css";

const events = data as unknown as TimetableEvent[];

window.fetch = async input => {
  const url = new URL(String(input), location.origin);
  let result: unknown = {};
  if (url.pathname === "/api/me") result = { id: "test", email: "student@studyez.kr", isAdmin: false, canManage: false, isApproved: true, cohort: { id: "c1", label: "26학번" }, multiCohort: false };
  else if (url.pathname === "/api/timetable") result = { events };
  else if (url.pathname === "/api/timetable/study-progress") result = { lectures: [] };
  else if (url.pathname === "/api/cohorts" || url.pathname === "/api/notices") result = [];
  else if (url.pathname.startsWith("/api/me/study-hidden")) result = { keys: [] };
  else if (url.pathname === "/api/me/notes") result = { notes: [] };
  else if (url.pathname === "/api/me/memo-collection") result = { lectures: [] };
  else if (url.pathname === "/api/jokbo/summaries") result = { summaries: [] };
  else if (url.pathname === "/api/jokbo/wrong-notes") result = { items: [], missing: 0 };
  else if (url.pathname === "/api/root-learning/wrong-notes") result = { lectures: [], items: [], stars: true };
  else if (url.pathname.endsWith("/deck-job") || url.pathname.endsWith("/prequiz-job")) result = { job: null, runner: null };
  else if (url.pathname.startsWith("/api/lectures/")) {
    const event = events.find(e => e.lectures[0] && url.pathname.endsWith(encodeURIComponent(e.lectures[0].runId)));
    const l = event?.lectures[0];
    if (!event || !l) throw new Error(`Unexpected test API ${url.pathname}`);
    result = {
      subject: l.subject, runId: l.runId, uid: event.id, title: l.title, date: event.date, slot: 1, slotEnd: 1,
      startTime: event.startTime, professors: l.professors, author: "", version: null, course: event.course,
      previewSource: null, files: [], preview: null, myPreview: null, myReview: null, prequiz: null, mainquiz: null,
      mastery: null, bank: null, bankSources: [],
    };
  }
  return new Response(JSON.stringify(result), { headers: { "Content-Type": "application/json" } });
};

applyAccent();
history.replaceState(null, "", new URLSearchParams(location.search).get("path") ?? "/calendar");
createRoot(document.getElementById("root")!).render(<App />);
