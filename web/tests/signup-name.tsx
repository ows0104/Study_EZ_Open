// UI-only fixture; production requests never leave this page. 사람·이름은 전부 가짜다(docs/changes/2026-12-17-signup-name).
//
//   signup-name.html               승인 대기 화면 — 이름을 아직 안 적은 사람
//   signup-name.html?named         승인 대기 화면 — 이름을 적은 사람
//   signup-name.html?page=ask      이름 안내 띠(이름 없이 쓰던 사람) — 저장하거나 「나중에」로 닫는다
//   signup-name.html?page=login    로그인·가입 화면. VITE_SUPABASE_URL·VITE_SUPABASE_ANON_KEY에 가짜 값을 넣고 띄운다(가입 요청은 window.signups에 남는다)
//   signup-name.html?page=newpass  재설정 링크로 들어온 사람의 새 비밀번호 화면
//   …&two                          학번이 둘(승인 대기 화면에 학번 고르기가 선다)
//   signup-name.html?page=users    관리 → 계정 탭의 이름 칸
import { useState } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AdminPage } from "../src/admin/AdminPage";
import { LoginPage, NewPassword, PendingApproval } from "../src/auth";
import { NameAsk } from "../src/settings/NameField";
import "../src/styles/base.css";

const options = new URLSearchParams(location.search);
let name = options.has("named") ? "홍길동" : "";
const prefs: Record<string, string> = {};
const people = [
  { id: "boss", email: "boss@example.com", name: "관리자", isAdmin: true, isApproved: true },
  { id: "a1", email: "student-a@example.com", name: "", isAdmin: false, isApproved: true },
  { id: "w1", email: "qwer1234@example.com", name: "김가짜", isAdmin: false, isApproved: false },
  { id: "w2", email: "zxcv9876@example.com", name: "", isAdmin: false, isApproved: false },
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
  if (path === "/api/cohorts") return json([{ id: "first", label: "가짜 1학번" }, ...(options.has("two") ? [{ id: "b2", label: "가짜 2학번" }] : [])]);
  if (path === "/api/admin/users")
    return json(people.map((p) => ({ ...p, isOperator: false, cohort: "first", createdAt: new Date(Date.now() - 86_400_000).toISOString() })));
  if (path === "/api/admin/cohorts") return json([]);
  if (path === "/api/admin/usage") return json({ now: new Date().toISOString(), window: { key: "block", label: "가짜 기간", from: null, to: null },
    windows: [{ key: "block", label: "가짜 기간" }], opensSince: null, users: [], activityCatalog: [], activityGroups: [] });
  return json({ detail: `fixture: ${path} 없음` }, 404);
};

function Pending() {
  const [current, setCurrent] = useState(name);
  return <PendingApproval email="newbie@example.com" name={current} cohort={null} onNamed={setCurrent} onSignOut={() => {}} />;
}

function Ask() {
  const [current, setCurrent] = useState("");
  return <div className="app-column">
    {current === "" ? <NameAsk onSaved={setCurrent} /> : <p id="saved-name">저장됨: {current}</p>}
    <main className="app-main"><p>아래 화면은 그대로 쓴다.</p></main>
  </div>;
}

const page = options.get("page");
createRoot(document.getElementById("root")!).render(
  <MemoryRouter initialEntries={["/admin/users"]}>
    {page === "login" ? <LoginPage /> : page === "newpass" ? <NewPassword onDone={() => {}} /> : page === "ask" ? <Ask /> : page === "users"
      ? <main className="app-main"><Routes><Route path="/admin/*" element={<AdminPage />} /></Routes></main>
      : <Pending />}
  </MemoryRouter>,
);
