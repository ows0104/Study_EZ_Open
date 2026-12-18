// UI-only fixture; production requests never leave this page. 학번·사람·토큰은 전부 가짜다.
//
//   cohorts.html                 플랫폼 관리자, 학번 둘 — 학번 탭(열기·이름·러너 토큰·이 학번 보기)과 계정 탭(운영자 세우기)
//   cohorts.html?as=operator     둘째 학번의 운영자 — 자기 학번 한 줄, 자동 Main-Quiz 스위치만
//   cohorts.html?single          학번이 하나뿐 — 학번 고르기가 안 그려지고 관리 화면이 예전 모양이다
//   cohorts.html?page=picker     학번 고르기(설정 화면의 것)와 승인 대기 화면의 것
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AdminPage } from "../src/admin/AdminPage";
import { CohortPicker } from "../src/settings/CohortPicker";
import "../src/styles/base.css";

const options = new URLSearchParams(location.search);
const operator = options.get("as") === "operator";
const single = options.has("single");

type Row = { id: string; label: string; autoMainQuiz: boolean; runnerToken: "environment" | "issued" | "none"; runnerSeenAt: string | null };
const cohorts: Row[] = [
  { id: "first", label: "가짜 1학번", autoMainQuiz: true, runnerToken: "environment", runnerSeenAt: new Date(Date.now() - 40_000).toISOString() },
  ...(single ? [] : [{ id: "b2", label: "가짜 2학번", autoMainQuiz: false, runnerToken: "none" as const, runnerSeenAt: null }]),
];
let mine = operator ? "b2" : "first";
const people = [
  { id: "boss", email: "boss@example.com", isAdmin: true, cohort: "first", isApproved: true, role: "member" },
  { id: "a1", email: "student-a@example.com", isAdmin: false, cohort: "first", isApproved: true, role: "member" },
  { id: "op", email: "operator@example.com", isAdmin: false, cohort: "b2", isApproved: true, role: "admin" },
  { id: "b1", email: "student-b@example.com", isAdmin: false, cohort: "b2", isApproved: true, role: "member" },
  { id: "b3", email: "waiting-b@example.com", isAdmin: false, cohort: "b2", isApproved: false, role: "member" },
  { id: "n1", email: "no-cohort@example.com", isAdmin: false, cohort: null as string | null, isApproved: false, role: "member" },
];

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const asked: string[] = [];
(window as unknown as { asked: string[] }).asked = asked;
window.fetch = async (input, init) => {
  const url = new URL(String(input), location.origin);
  const method = init?.method ?? "GET";
  const body = init?.body ? JSON.parse(String(init.body)) : {};
  asked.push(`${method} ${url.pathname}`);
  const path = url.pathname;
  const label = (id: string) => cohorts.find((row) => row.id === id)!;
  if (path === "/api/me")
    return json({ id: operator ? "op" : "boss", email: operator ? "operator@example.com" : "boss@example.com", name: "가짜 이름",
      isAdmin: !operator, canManage: true, isApproved: true, cohort: { id: mine, label: label(mine).label }, multiCohort: cohorts.length > 1 });
  if (path === "/api/cohorts") return json(cohorts.map(({ id, label }) => ({ id, label })));
  if (path === "/api/me/cohort") { mine = body.cohort; return json({ cohort: { id: mine, label: label(mine).label } }); }
  if (path === "/api/admin/users")
    return json(people.filter((p) => p.cohort === mine || (!operator && p.cohort === null)).map((p) => ({
      id: p.id, email: p.email, name: p.isApproved ? "" : "가짜 신청자", isAdmin: p.isAdmin, isOperator: p.role === "admin" && p.cohort === mine,
      cohort: p.cohort, isApproved: p.isApproved, createdAt: new Date(Date.now() - 86_400_000).toISOString() })));
  const operatorOf = path.match(/^\/api\/admin\/users\/([^/]+)\/operator$/);
  if (operatorOf) { people.find((p) => p.id === operatorOf[1])!.role = body.isOperator ? "admin" : "member"; return json({ ok: true }); }
  const approvalOf = path.match(/^\/api\/admin\/users\/([^/]+)\/approval$/);
  if (approvalOf) {
    const person = people.find((p) => p.id === approvalOf[1])!;
    person.isApproved = body.isApproved;
    person.cohort ??= mine;
    return json({ ok: true });
  }
  if (path === "/api/admin/cohorts" && method === "GET")
    return json(cohorts.filter((row) => !operator || row.id === mine).map((row) => ({
      ...row, mine: row.id === mine, people: people.filter((p) => p.cohort === row.id).length,
      operators: people.filter((p) => p.cohort === row.id && p.role === "admin").map((p) => p.email) })));
  if (path === "/api/admin/cohorts" && method === "POST") {
    if (cohorts.some((row) => row.id === body.id)) return json({ detail: `학번 '${body.id}'은 이미 있습니다.` }, 400);
    cohorts.push({ id: body.id, label: body.label || body.id, autoMainQuiz: false, runnerToken: "none", runnerSeenAt: null });
    return json({ id: body.id, label: body.label });
  }
  const one = path.match(/^\/api\/admin\/cohorts\/([^/]+)(\/[a-z-]+)?$/);
  if (one) {
    const row = label(one[1]);
    if (one[2] === "/auto-main-quiz") row.autoMainQuiz = body.on;
    else if (one[2] === "/runner-token") { row.runnerToken = "issued"; return json({ id: row.id, token: "fixture-token-not-real-0000", replaced: false }); }
    else row.label = body.label;
    return json({ id: row.id, label: row.label, autoMainQuiz: row.autoMainQuiz });
  }
  if (path === "/api/admin/usage") return json({ now: new Date().toISOString(), window: { key: "block", label: "가짜 기간", from: null, to: null },
    windows: [{ key: "block", label: "가짜 기간" }], opensSince: null, users: [], activityCatalog: [], activityGroups: [] });
  return json({ detail: `fixture: ${path} 없음` }, 404);
};

const page = options.get("page") === "picker" ? (
  <div className="settings">
    <h1>설정 화면의 학번 고르기</h1>
    <CohortPicker current={{ id: mine, label: cohorts.find((row) => row.id === mine)!.label }} heading="학번" />
    <h1>승인 대기 화면의 학번 고르기</h1>
    <div className="gate"><CohortPicker current={null} /></div>
  </div>
) : (
  <MemoryRouter initialEntries={[options.get("tab") === "users" ? "/admin/users" : "/admin/cohorts"]}>
    <Routes><Route path="/admin/*" element={<AdminPage />} /></Routes>
  </MemoryRouter>
);
createRoot(document.getElementById("root")!).render(page);
