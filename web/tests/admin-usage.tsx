// UI-only fixture; production requests never leave this page. 사람·수는 전부 가짜다.
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AdminPage } from "../src/admin/AdminPage";
import "../src/styles/base.css";

const activityGroups = [
  { key: "personal", label: "대화 만들기·링크 저장" }, { key: "links", label: "링크 열기" },
  { key: "quizzes", label: "퀴즈 풀이" }, { key: "records", label: "회독·메모" }, { key: "files", label: "자료 첨부·받기" },
];
const action = (key: string, label: string, group: string, summaryUnit = "강의", detailUnit = "회") =>
  ({ key, label, group, summaryUnit, detailUnit, filePurpose: null });
const activityCatalog = [
  action("root_start", "Main Quiz 시작·재개 저장", "quizzes", "작업", "작업"),
  action("root_rate", "Main Quiz 자기평가 저장 (취소 별도)", "quizzes", "작업", "작업"),
  action("root_undo", "Main Quiz 자기평가 취소", "quizzes", "작업", "작업"),
  action("root_map_view", "개념 지도 열기 (강의·하루에 한 번)", "quizzes", "작업", "작업"),
  action("jokbo_answer", "족보 퀴즈 풀이", "quizzes", "문항", "문항"),
  action("pre_quiz_answer", "예습 퀴즈 풀이", "quizzes", "문항", "문항"),
  action("personal_preview_create", "개인 예습 대화 만들기 시도", "personal"),
  action("shared_preview_open", "공통 예습 링크 열기", "links"),
  action("note_read", "강의록 회독 기록 (지운 것 제외)", "records", "회", "회"),
  action("lecture_memo", "강의 메모 저장 (마지막 저장 기준)", "records", "강의", "개"),
  action("file_download", "자료 직접 받기", "files"),
  action("file_preview_attach", "예습 대화 만들기 — 작년 필기·족보 첨부", "files"),
];
const counts: Record<string, number[]> = {
  // 사람 순서: 관리자, a, b, c, d(안 씀), e(승인 대기)
  root_start: [22, 31, 12, 3, 0, 0], root_rate: [140, 1204, 388, 41, 0, 0], root_undo: [9, 17, 2, 0, 0, 0],
  root_map_view: [6, 11, 0, 1, 0, 0], jokbo_answer: [0, 260, 96, 0, 0, 0], pre_quiz_answer: [12, 88, 0, 24, 0, 0],
  personal_preview_create: [4, 9, 6, 0, 0, 0], shared_preview_open: [2, 14, 11, 7, 0, 0],
  note_read: [0, 5, 0, 0, 0, 0], lecture_memo: [0, 0, 0, 0, 0, 0], file_download: [1, 6, 3, 2, 0, 0],
  file_preview_attach: [4, 9, 6, 0, 0, 0],
};
const now = new Date();
const ago = (hours: number) => new Date(now.getTime() - hours * 3_600_000).toISOString();
const people = [
  ["admin@example.com", true, true, ago(0.2)], ["student-a@example.com", false, true, ago(3)],
  ["student-b@example.com", false, true, ago(30)], ["student-c@example.com", false, true, ago(24 * 6)],
  ["student-d@example.com", false, true, null], ["student-e@example.com", false, false, null],
] as const;
const users = people.map(([email, isAdmin, hasAccess, lastAt], index) => ({
  id: `u${index}`, email, isAdmin, hasAccess, joinedAt: ago(24 * 60), lastAt, previews: index,
  activities: Object.fromEntries(activityCatalog.map((a) => [a.key, { count: counts[a.key][index], lastAt }])),
}));
const board = (key: string) => ({
  now: now.toISOString(),
  window: { key, label: key === "week" ? "최근 7일" : key === "prev" ? "지난 블럭 · 가짜 과목 1" : "이번 블럭 · 가짜 과목 2", from: ago(24 * 12), to: null },
  windows: [{ key: "block", label: "이번 블럭 · 가짜 과목 2" }, { key: "prev", label: "지난 블럭 · 가짜 과목 1" }, { key: "week", label: "최근 7일" }],
  opensSince: ago(24 * 80), users, activityCatalog, activityGroups,
});
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
const asked: string[] = [];
(window as unknown as { asked: string[] }).asked = asked;
window.fetch = async (input) => {
  const url = new URL(String(input), location.origin);
  asked.push(url.pathname + url.search);
  if (url.pathname === "/api/admin/users")
    return json(users.map((u) => ({ id: u.id, email: u.email, isAdmin: u.isAdmin, isApproved: u.hasAccess, createdAt: u.joinedAt })));
  if (url.pathname === "/api/admin/usage") {
    await new Promise((done) => setTimeout(done, 600));
    return json(board(url.searchParams.get("window") ?? "block"));
  }
  if (url.pathname.endsWith("/timeline")) {
    const user = users.find((u) => u.id === url.pathname.split("/").at(-2))!;
    const item = (action: string, count: number, runId = "demo_01", notes: string[] = []) =>
      ({ subject: "가짜 과목 2", runId, title: runId === "demo_01" ? "가짜 강의" : "가짜 강의 둘", action, count, notes });
    const sessions = user.lastAt ? [
      { from: ago(1.1), to: ago(0.4), items: [item("root_start", 1), item("root_rate", 38), item("root_undo", 2), item("root_map_view", 1, "demo_02")] },
      { from: ago(5), to: ago(5), items: [item("shared_preview_open", 1), item("file_download", 2, "demo_01", ["notes_current", "jokbo"])] },
      { from: ago(27.5), to: ago(26.2), items: [item("jokbo_answer", 24), item("pre_quiz_answer", 12, "demo_02")] },
      { from: ago(75), to: ago(75), items: [item("personal_preview_create", 1, "demo_02"), item("file_preview_attach", 1, "demo_02", ["notes_prev"])] },
    ] : [];
    return json({ user: { id: user.id, email: user.email }, now: now.toISOString(), gapMinutes: 30,
      window: board(url.searchParams.get("window") ?? "block").window, sessions });
  }
  if (url.pathname.startsWith("/api/admin/usage/")) {
    const user = users.find((u) => u.id === url.pathname.split("/").at(-1))!;
    return json({ user: { id: user.id, email: user.email, previewPrompt: "" }, now: now.toISOString(), activityCatalog, activityGroups,
      lectures: [{ subject: "가짜 과목 2", runId: "demo_01", title: "가짜 강의", date: "2026-12-01", fileRequests: [],
        activities: Object.fromEntries(activityCatalog.map((a) => [a.key, { count: Math.ceil((user.activities[a.key].count) / 2), lastAt: user.lastAt }])) }] });
  }
  return new Response(JSON.stringify({ detail: `fixture: ${url.pathname} 없음` }), { status: 404 });
};
createRoot(document.getElementById("root")!).render(<MemoryRouter initialEntries={["/admin"]}>
  <Routes><Route path="/admin/*" element={<AdminPage />} /></Routes>
</MemoryRouter>);
