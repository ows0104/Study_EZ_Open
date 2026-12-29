// UI-only fixture; production requests never leave this page. 사람·이름은 전부 가짜다(docs/changes/2026-12-17-signup-name).
//
//   signup-name.html               승인 대기 화면 — 이름·학번을 아직 안 적은 사람(칸이 열린다)
//   signup-name.html?named         승인 대기 화면 — 이름만 적은 사람
//   signup-name.html?named&picked  승인 대기 화면 — 가입 폼에서 둘 다 적은 사람(적힌 값만 보인다)
//   signup-name.html?page=ask      승인됐지만 이름·학번이 빈 사람 — 적기 전에는 못 쓴다
//   …&nocohorts                    학번 목록을 못 받는 경우(가입·학번 고르기가 막힌다)
//   signup-name.html?page=login    로그인·가입 화면. VITE_SUPABASE_URL·VITE_SUPABASE_ANON_KEY에 가짜 값을 넣고 띄운다(가입 요청은 window.signups에 남는다)
//   signup-name.html?page=newpass  재설정 링크로 들어온 사람의 새 비밀번호 화면
//   …&two                          학번이 둘
//   signup-name.html?page=users    관리 → 계정 탭의 이름 칸
import { useState } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AdminPage } from "../src/admin/AdminPage";
import { LoginPage, NewPassword, PendingApproval, ProfileRequired } from "../src/auth";
import "../src/styles/base.css";

const options = new URLSearchParams(location.search);
let name = options.has("named") ? "홍길동" : "";
const prefs: Record<string, string> = {};
const people = [
  { id: "boss", email: "boss@example.com", name: "관리자", isAdmin: true, isApproved: true },
  { id: "a1", email: "student-a@example.com", name: "", isAdmin: false, isApproved: true },
  { id: "w1", email: "qwer1234@example.com", name: "김가짜", isAdmin: false, isApproved: false },
  { id: "w2", email: "zxcv9876@example.com", name: "", isAdmin: false, isApproved: false },
  { id: "w3", email: "asdf5555@example.com", name: "박가짜", isAdmin: false, isApproved: false, cohort: null },
];

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const asked: string[] = [];
const signups: unknown[] = [];
(window as unknown as { signups: unknown[] }).signups = signups;
(window as unknown as { asked: string[] }).asked = asked;
window.fetch = async (input, init) => {
  const url = new URL(String(input), location.origin);
  const method = init?.method ?? "GET";
  const body = init?.body ? JSON.parse(String(init.body)) : {};
  const path = url.pathname;
  asked.push(`${method} ${path}`);
  if (path.endsWith("/auth/v1/signup")) {
    signups.push(body);
    return json({ id: "new", email: body.email, user_metadata: body.data, identities: body.email === "taken@example.com" ? [] : [{ id: "new" }] });
  }
  if (path === "/api/me")
    return json({ id: "boss", email: "boss@example.com", name, isAdmin: true, canManage: true, isApproved: true,
      cohort: { id: "first", label: "가짜 1학번" }, multiCohort: false });
  if (path === "/api/me/name") {
    const next = String(body.name ?? "").trim().replace(/\s+/g, " ");
    if (!next) return json({ detail: "이름을 적어 주세요." }, 422);
    name = next;
    return json({ name });
  }
  if (path === "/api/me/preferences") {
    if (method !== "GET") Object.assign(prefs, body.values ?? {});
    return json({ values: prefs });
  }
  if (path === "/api/cohorts" && options.has("nocohorts")) return json({ detail: "fixture: 학번 목록 실패" }, 503);
  if (path === "/api/me/cohort") return json({ cohort: { id: body.cohort, label: "고른 학번" } });
  if (path === "/api/cohorts") return json([{ id: "first", label: "가짜 1학번" }, ...(options.has("two") ? [{ id: "b2", label: "가짜 2학번" }] : [])]);
  if (path === "/api/admin/users")
    return json(people.map((p) => ({ isOperator: false, cohort: "first", ...p, createdAt: new Date(Date.now() - 86_400_000).toISOString() })));
  if (path === "/api/admin/cohorts") return json([]);
  if (path === "/api/admin/usage") return json({ now: new Date().toISOString(), window: { key: "block", label: "가짜 기간", from: null, to: null },
    windows: [{ key: "block", label: "가짜 기간" }], opensSince: null, users: [], activityCatalog: [], activityGroups: [] });
  return json({ detail: `fixture: ${path} 없음` }, 404);
};

const picked = options.has("picked") ? { id: "first", label: "가짜 1학번" } : null;

function Pending() {
  const [current, setCurrent] = useState(name);
  return <PendingApproval email="newbie@example.com" name={current} cohort={picked} onNamed={setCurrent} onSignOut={() => {}} />;
}

function Ask() {
  const [current, setCurrent] = useState(name);
  return <ProfileRequired email="old@example.com" name={current} cohort={picked} onNamed={setCurrent} onSignOut={() => {}} />;
}

const page = options.get("page");
createRoot(document.getElementById("root")!).render(
  <MemoryRouter initialEntries={["/admin/users"]}>
    {page === "login" ? <LoginPage /> : page === "newpass" ? <NewPassword onDone={() => {}} /> : page === "ask" ? <Ask /> : page === "users"
      ? <main className="app-main"><Routes><Route path="/admin/*" element={<AdminPage />} /></Routes></main>
      : <Pending />}
  </MemoryRouter>,
);
