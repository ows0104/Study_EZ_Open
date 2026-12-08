/** 오답노트 개편(2026-12-08-wrong-notes-redesign): 족보·퀴즈 스위치, 강의 체크 드롭다운, 별표만, X(처음만 알림)·다시 담기,
 *  퀴즈 카드의 정답 보기·선지 보기·객관식 스위치·근거 슬라이드 접힘, 「퀴즈로 풀기」 주소와 족보 오답 풀기 시작 화면.
 *  블럭 드롭다운(2026-12-08-wrongnote-block): 들어올 때 이번 블럭만 묻고, 다른 블럭은 고를 때 묻는다.
 *  `?stay=1`이면 검사를 돌리지 않고 화면만 띄운다(눈으로 볼 때). */
import React from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import "../src/styles/base.css";
import "../src/styles/calendar.css";
import "../src/styles/responsive.css";
import type { JokboDoc, JokboItem, JokboNoteEntry } from "../src/types/jokbo";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => {
  if (!value) throw new Error(message);
  results.push(`PASS ${message}`);
  show();
};
const tick = (ms = 40) => new Promise(resolve => setTimeout(resolve, ms));
const until = async (test: () => unknown) => { for (let i = 0; i < 200 && !test(); i++) await tick(); };
const $ = <T extends Element>(selector: string) => document.querySelector<T>(selector);
const $$ = <T extends Element>(selector: string) => [...document.querySelectorAll<T>(selector)];
const text = (selector: string) => $(selector)?.textContent ?? "";
const click = async (el: Element | null | undefined) => { if (!el) throw new Error("없는 것을 눌렀다"); (el as HTMLElement).click(); await tick(); };
const byText = (selector: string, label: string) => $$<HTMLElement>(selector).find(el => el.textContent?.includes(label));

// 숨은 창·헤드리스에서는 프레임을 그리지 않아 IntersectionObserver가 늦게 돈다. 검사에서는 보자마자 「가까이 왔다」로 알린다.
if (!new URLSearchParams(location.search).get("stay")) {
  window.IntersectionObserver = class {
    constructor(private readonly found: IntersectionObserverCallback) {}
    observe(target: Element) { queueMicrotask(() => this.found([{ isIntersecting: true, target } as IntersectionObserverEntry], this as unknown as IntersectionObserver)); }
    unobserve() {} disconnect() {} takeRecords() { return []; }
    root = null; rootMargin = ""; thresholds = [];
  } as unknown as typeof IntersectionObserver;
}
for (const key of ["studyez:wrongnote-remove-seen", "studyez:wrongnote-source", "studyez:wrongnote-star-only", "studyez:main-quiz-mode", "studyez:prefs-dirty", "studyez:prefs-keys"]) localStorage.removeItem(key);

const item = (id: string, n: number, stem: string): JokboItem => ({
  id, setId: "S", year: 2025, yearLabel: "2025", number: n, stem,
  choices: ["GP Ib-IX-V", "GP IIb/IIIa", "P2Y12", "PAR-1"], answers: [2], answerMode: "one_of", selectCount: 1, answerStatus: "key",
  allCorrect: false, verification: "verified",
  explanation: { text: "활성화된 혈소판의 GP IIb/IIIa가 피브리노겐을 사이에 두고 서로 묶인다.", basis: { kind: "notes", pages: [12] }, answerCheck: "agree" },
});
const entry = (eventId: string, number: string, title: string, date: string, it: JokboItem, band: "high" | "mid", starred: boolean, wrong: number): JokboNoteEntry => ({
  mark: { itemId: it.id, eventId, band, wrongCount: wrong, rightCount: 0, lastResult: "wrong", answeredAt: null, markedAt: null },
  memo: "", starred, lecture: { eventId, number, title, date }, kind: "same", professors: ["김교수"], item: it,
});
const jokboItems = [
  entry("E1", "3", "지혈과 혈전", "2026-11-03", item("A1", 12, "혈소판끼리 응집할 때 피브리노겐이 결합하는 수용체는?"), "high", true, 2),
  entry("E1", "3", "지혈과 혈전", "2026-11-03", item("A2", 7, "1차 지혈에 해당하지 않는 것은?"), "mid", false, 0),
  entry("E2", "5", "항응고제", "2026-11-05", item("B1", 21, "미분획 헤파린의 해독제는?"), "high", false, 1),
];
// 지난 블럭(심혈관)의 오답. 처음에는 묻지도 않는다.
const oldJokbo = entry("E0", "2", "심장 주기", "2026-10-06", item("C1", 4, "등용적 수축기에 열려 있는 판막은?"), "high", false, 1);
const docOf = (eventId: string, number: string, title: string, items: JokboItem[]): JokboDoc => ({
  schema: "jokbo-solve/1",
  lecture: { eventId, runId: null, number, title, date: "2026-11-03", currentProfessors: ["김교수"], professorSource: "notes" },
  sections: [{ kind: "same", professors: ["김교수"], years: ["2025"], itemIds: items.map(i => i.id) }], items,
});
const docs: Record<string, JokboDoc> = {
  E1: docOf("E1", "3", "지혈과 혈전", [jokboItems[0].item, jokboItems[1].item, item("A9", 30, "오답노트에 없는 문제")]),
  E2: docOf("E2", "5", "항응고제", [jokboItems[2].item]),
};

const question = (id: string, tier: string, q: string) => ({ question_id: id, concept_id: "", tier, importance: 0, format: "basic", mcq_mode: "none",
  retrieval_direction: "", question: q, source_refs: [], conflict_id: "", options: [], matching_left: [], matching_right: [], sequence_items: [] });
const quizNotes = {
  stars: true,
  lectures: [{ subject: "약리학", runId: "261103_02", revision: "r1", title: "지혈과 혈전", date: "2026-11-03", count: 2 },
    { subject: "약리학", runId: "261105_01", revision: "r1", title: "항응고제", date: "2026-11-05", count: 2 }],
  items: [
    { subject: "약리학", runId: "261103_02", taskId: "t1", questionId: "Q1", lastAt: "2026-12-01T01:00:00+00:00", wrongCount: 3, starred: true, wrong: true,
      question: { ...question("Q1", "Essential", "von Willebrand 인자가 결합하는 혈소판 수용체와 그 결합이 맡는 지혈 단계는?"), figures: 0 } },
    { subject: "약리학", runId: "261103_02", taskId: "t2", questionId: "Q2", lastAt: "2026-12-01T01:00:00+00:00", wrongCount: 1, starred: false,
      question: { ...question("Q2", "Core", "aPTT가 평가하는 응고 경로는?"), figures: 0 } },
    { subject: "약리학", runId: "261105_01", taskId: "t3", questionId: "Q3", lastAt: "2026-12-02T01:00:00+00:00", wrongCount: 2, starred: false,
      question: { ...question("Q3", "Core", "와파린이 억제하는 응고인자 네 가지는?"), figures: 0 } },
    // 별표로만 담긴 문항(2026-12-08-mq-star): 오답 아님 — X 없음, 퀴즈로 풀기에 안 셈.
    { subject: "약리학", runId: "261105_01", taskId: "t4", questionId: "Q4", lastAt: null, wrongCount: 0, starred: true, wrong: false,
      question: { ...question("Q4", "Important", "헤파린의 길항제는?"), figures: 0 } },
  ],
};
const oldQuiz = { subject: "생리학", runId: "261006_01", taskId: "t0", questionId: "Q0", lastAt: "2026-10-07T01:00:00+00:00", wrongCount: 1, starred: false, wrong: true,
  question: { ...question("Q0", "Core", "심박출량을 정하는 두 가지는?"), figures: 0 } };
const oldLecture = { subject: "생리학", runId: "261006_01", revision: "r1", title: "심장 주기", date: "2026-10-06", count: 1 };

// 시간표: 지난 블럭 「심혈관」(10월)과 이번 블럭 「혈액」(11월). E3은 「혈액」의 2시간째 칸(강의 줄로는 E1과 합쳐진다).
const lectureRef = (subject: string, runId: string, title: string) => ({ subject, runId, title, professors: ["김교수"],
  marks: { mainQuiz: true }, prequizProgress: null, grabbed: {} });
const slot = (id: string, date: string, course: string, lectures: unknown[], startTime = "09:00") => ({
  id, date, startTime, endTime: "09:50", title: course, details: "", professor: "김교수", category: "lecture", course, slot: null, lectures });
const timetable = { events: [
  slot("E0", "2026-10-06", "심혈관", [lectureRef("생리학", "261006_01", "심장 주기")]),
  slot("E1", "2026-11-03", "혈액", [lectureRef("약리학", "261103_02", "지혈과 혈전")]),
  slot("E3", "2026-11-03", "혈액", [lectureRef("약리학", "261103_02", "지혈과 혈전")], "10:00"),
  slot("E2", "2026-11-05", "혈액", [lectureRef("약리학", "261105_01", "항응고제")]),
] };
const answers: Record<string, string> = { Q1: "GP Ib-IX-V · 혈소판 부착", Q2: "내인성·공통 경로", Q3: "II, VII, IX, X", Q4: "프로타민" };
const detail = (id: string) => {
  const note = quizNotes.items.find(n => n.questionId === id)!;
  const choices = id === "Q1" ? [{ id: "c1", text: "GP IIb/IIIa · 혈소판 응집" }, { id: "c2", text: "GP Ib-IX-V · 혈소판 부착" }, { id: "c3", text: "P2Y12 · 혈소판 활성화" }] : undefined;
  return {
    question: { ...note.question, stimuli: [], ...(choices ? { mcq_choices: choices } : {}) },
    answer: { answer: answers[id], explanation: id === "Q1" ? "손상된 내피 아래 콜라겐에 붙은 vWF를 GP Ib가 잡는다." : "", answerUnits: [], correctOptionIds: [],
      answerPairs: [], correctOrder: [], slides: [], memo: "", ...(choices ? { mcqCorrectIds: ["c2"], mcqWrongNotes: {} } : {}),
      ...(id === "Q1" ? { pdfSlides: [{ sourceId: "s1", sourceSha256: "x", sourceFilename: "지혈.pdf", page: 14, url: "about:blank", primary: true }], slideFocusKnown: true } : {}) },
  };
};

const calls: { method: string; path: string; body: any }[] = [];
const prefs: Record<string, string> = {};
const toggle = (where: string, label: string) => byText(`${where} button.toggle`, label);
const sent = (method: string, tail: string) => calls.filter(c => c.method === method && c.path.endsWith(tail));
window.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = new URL(String(input), location.origin);
  const path = decodeURIComponent(url.pathname);
  const method = init.method ?? "GET";
  const body = init.body ? JSON.parse(String(init.body)) : null;
  calls.push({ method, path: path + url.search, body });
  const json = (value: unknown) => new Response(JSON.stringify(value), { status: 200, headers: { "Content-Type": "application/json" } });
  // 계정 설정(스위치·보기 선택): 보낸 값을 기억한다.
  if (path === "/api/me/preferences") { if (method === "PATCH") Object.assign(prefs, body.values); return json({ values: prefs }); }
  if (path === "/api/timetable") return json(timetable);
  // 블럭 거르기: event=·lecture=가 있으면 그것만, 없으면 전부(서버와 같다).
  if (path === "/api/jokbo/wrong-notes") {
    const wanted = url.searchParams.getAll("event");
    const all = [oldJokbo, ...jokboItems];
    return json({ items: wanted.length ? all.filter(e => wanted.includes(e.lecture.eventId)) : all, missing: wanted.includes("E0") ? 0 : 1 });
  }
  if (path === "/api/root-learning/wrong-notes") {
    const wanted = url.searchParams.getAll("lecture");
    if (!wanted.length) return json({ ...quizNotes, lectures: [oldLecture, ...quizNotes.lectures], items: [oldQuiz, ...quizNotes.items] });
    if (wanted.includes("생리학/261006_01")) return json({ stars: true, lectures: [oldLecture], items: [oldQuiz] });
    return json(quizNotes);
  }
  if (path === "/api/jokbo/notes") return json({ notes: url.searchParams.get("starred")
    ? [{ itemId: "A1", eventId: "E1", memo: "", starred: true }, { itemId: "Z9", eventId: "E9", memo: "", starred: true }]
    : jokboItems.filter(e => e.lecture.eventId === url.searchParams.get("eventId")).map(e => ({ itemId: e.item.id, eventId: e.lecture.eventId, memo: "", starred: e.starred })) });
  if (path.startsWith("/api/jokbo/marks")) return json({ marks: [] });
  if (path === "/api/jokbo/run") return json({ run: null, updatedAt: null });
  if (/\/(star|mark|memo|wrong-note)$/.test(path) && method === "PUT") return json({ memo: body?.text ?? "", removed: body?.removed, band: body?.band ?? null, starred: body?.starred });
  if (path.endsWith("/answer")) return json({ band: "high", before: { band: null, markedAt: null, lastResult: null, answeredAt: null } });
  const got = path.match(/\/questions\/([^/]+)\/detail$/);
  if (got) return json(detail(got[1]));
  const event = path.match(/^\/api\/jokbo\/events\/([^/]+)$/);
  if (event && docs[event[1]]) { const doc = docs[event[1]]; return json({ eventId: event[1], audience: "all", items: doc.items.length, sameItems: doc.items.length, otherItems: 0, unknownItems: 0, doc }); }
  return json({});
}) as typeof fetch;

let where = "";
function Where() { const l = useLocation(); where = l.pathname + l.search; return null; }

async function main() {
  const { WrongNotePage } = await import("../src/jokbo/WrongNotePage");
  const { JokboMixPage } = await import("../src/jokbo/JokboMix");
  const { Sidebar } = await import("../src/shell/Sidebar");
  createRoot(document.getElementById("root")!).render(<MemoryRouter initialEntries={["/wrong-notes"]}>
    <Where />
    <div className="app-shell">
      <Sidebar email="student@example.com" isAdmin={false} unseenNotice={false} onSignOut={() => {}} />
      <div className="app-column"><main className="app-main"><Routes>
        <Route path="/wrong-notes" element={<WrongNotePage />} />
        <Route path="/study/jokbo-mix" element={<JokboMixPage />} />
        <Route path="/study/mix" element={<p id="quiz-start">퀴즈 오답 풀기 자리</p>} />
        <Route path="*" element={<p>다른 화면</p>} />
      </Routes></main></div>
    </div>
  </MemoryRouter>);
  if (new URLSearchParams(location.search).get("stay")) { document.getElementById("results")!.remove(); return; }

  // ── 스위치: 두 수가 처음부터 보인다 ──
  await until(() => $$(".wn-source button b").every(b => b.textContent !== "…") && $(".jokbo-note"));
  // ── 블럭: 이번 블럭만 묻는다 ──
  const asked = (head: string) => calls.filter(c => c.method === "GET" && c.path.startsWith(head)).map(c => c.path);
  check(text(".wn-block .block-picker-button").includes("혈액") && text(".wn-block .block-picker-button").includes("이번 블럭"), "블럭 드롭다운: 이번 블럭 「혈액」");
  check(asked("/api/jokbo/wrong-notes").join("|") === "/api/jokbo/wrong-notes?event=E1&event=E3&event=E2", "족보는 이번 블럭 칸만(2시간째 칸 포함) 묻는다");
  check(asked("/api/root-learning/wrong-notes").join("|") === `/api/root-learning/wrong-notes?${new URLSearchParams([["lecture", "약리학/261103_02"], ["lecture", "약리학/261105_01"]])}`,
    "퀴즈는 이번 블럭 강의만 묻는다");
  check($$(".wn-source button").map(b => b.textContent).join("|") === "족보3|퀴즈4", "스위치에 족보 3 · 퀴즈 4(오답 3 + 별표로만 1)");
  check($(".wn-source button[aria-checked=true]")?.textContent?.startsWith("족보"), "처음은 족보 탭");

  // ── 족보 탭: 한 목록(모르겠음·주의 구분 없음), 강의 묶음, 별표 띠 ──
  check($$(".jokbo-note").length === 3 && !byText("button", "모르겠음") && !byText("button", "주의"), "족보 3장, 모르겠음·주의 칩 없음");
  check($$(".wn-group-head button").map(b => b.textContent).join("|") === "3. 지혈과 혈전2|5. 항응고제1", "강의 묶음 둘");
  check($$(".jokbo-note.is-starred").length === 1, "별표한 카드만 노란 띠");
  check(text(".wn-solve").includes("3") && $(".wn-solve")?.getAttribute("href") === "/study/jokbo-mix?wrong=1&e=E1&e=E2", "퀴즈로 풀기 3 → 족보 오답 풀기(이 블럭 강의)");
  await tick(80);
  check(text(".jokbo-star-link").includes("1") && $(".jokbo-star-link")?.getAttribute("href") === "/study/jokbo-mix?starred=1&e=E1",
    "별표 모아풀기는 이 블럭 별표만(다른 블럭 칸 E9의 별표는 빼고) 1");
  check(text(".wn-note-line").includes("볼 수 없는 문제 1"), "볼 수 없는 문제 수");

  // 강의 묶음 접기
  await click($(".wn-group-head button"));
  check($$(".jokbo-note").length === 1, "묶음을 접으면 그 강의 카드가 사라진다");
  await click($(".wn-group-head button"));

  // 강의 체크 드롭다운: 여러 개를 켜고 끈다
  await click($(".wn-pick"));
  check($$(".wn-menu button").length === 3, "드롭다운: 전체 + 강의 둘");
  await click(byText(".wn-menu button", "항응고제"));
  check($(".wn-menu") && $$(".jokbo-note").length === 2 && text(".wn-pick").startsWith("3. 지혈과 혈전"), "한 강의를 끄면 목록이 줄고 드롭다운은 열려 있다");
  check($(".wn-solve")?.getAttribute("href") === "/study/jokbo-mix?wrong=1&e=E1", "고른 강의가 풀기 주소로 간다");
  await click($(".wn-menu button.is-all"));
  check($$(".jokbo-note").length === 3, "전체 강의로 다시 전부");
  document.body.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
  await tick();
  check(!$(".wn-menu"), "밖을 누르면 닫힌다");

  // 별표만
  await click(toggle(".wn-bar", "별표만"));
  check($$(".jokbo-note").length === 1 && text(".wn-solve").includes("1") && localStorage.getItem("studyez:wrongnote-star-only") === "1", "별표만(공용 스위치) → 1장, 계정 설정으로 남는다");
  await click(toggle(".wn-bar", "별표만"));

  // 별표 단추
  await click($$(".jokbo-note")[1].querySelector(".jokbo-star"));
  check(sent("PUT", "/items/A2/star").at(-1)?.body.starred === true && $$(".jokbo-note.is-starred").length === 2, "별표 단추가 저장하고 띠가 바뀐다");

  // X: 처음만 알림, 취소하면 그대로
  await click($$(".jokbo-note")[2].querySelector(".wn-x"));
  check($("dialog.wn-dialog[open]") && text(".wn-dialog h2") === "오답노트에서 제거됩니다", "처음 X는 알림");
  await click(byText(".wn-dialog button", "취소"));
  check(!$("dialog.wn-dialog") && !$(".jokbo-note.is-gone") && !sent("PUT", "/items/B1/mark").length, "취소하면 빼지 않는다");
  await click($$(".jokbo-note")[2].querySelector(".wn-x"));
  await click(byText(".wn-dialog button", "제거"));
  await until(() => sent("PUT", "/items/B1/mark").length);
  check($$(".jokbo-note.is-gone").length === 1 && sent("PUT", "/items/B1/mark").at(-1)?.body.band === null, "제거 → 한 줄로 접히고 서버에 뺌");
  check(text(".wn-solve").includes("2"), "뺀 문제는 풀기 수에서 빠진다");
  await click($$(".jokbo-note")[1].querySelector(".wn-x"));
  check(!$("dialog.wn-dialog") && $$(".jokbo-note.is-gone").length === 2, "두 번째부터는 알림 없이 바로");
  await click($(".jokbo-note.is-gone .wn-undo"));
  await until(() => sent("PUT", "/items/A2/mark").length === 2);
  check($$(".jokbo-note.is-gone").length === 1 && sent("PUT", "/items/A2/mark").at(-1)?.body.band === "mid", "다시 담기는 원래 표시로");

  // 풀기: 선지를 고르면 채점, 답 뒤 메모
  await click($$(".jokbo-note")[0].querySelector(".bank-option"));
  check($$(".jokbo-note")[0].querySelector(".jokbo-verdict.is-wrong") && sent("POST", "/items/A1/answer").at(-1)?.body.result === "wrong", "선지를 고르면 채점·기록");
  check($$(".jokbo-note")[0].querySelector(".mq-memo"), "답을 열면 내 메모");
  await click($(".wn-all"));
  check($$(".jokbo-answer").length === 2, "전체 정답 보기");
  await click($(".wn-all"));

  // ── 퀴즈 탭 ──
  await click($$(".wn-source button")[1]);
  await until(() => $$(".jokbo-note").length === 4 && sent("GET", "/Q1/detail").length);
  check(localStorage.getItem("studyez:wrongnote-source") === "quiz", "마지막에 본 탭을 기억");
  check(toggle(".wn-bar", "별표만")?.textContent?.includes("2") && toggle(".wn-bar", "객관식")?.getAttribute("aria-checked") === "false", "퀴즈: 별표만 2(오답+별표, 별표만), 객관식 꺼짐");
  check(text(".wn-solve").includes("3"), "퀴즈로 풀기 수는 오답만(별표로만 담긴 문항 빼고)");
  check($(".jokbo-star-link")?.getAttribute("href") === "/study/mix?l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261103_02&l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261105_01&starred=1"
    && text(".jokbo-star-link").includes("2"), "퀴즈 별표 모아풀기 → 별표 문항이 있는 강의 둘, 수 2");
  const starOnly = $$(".jokbo-note")[3];
  check(starOnly.classList.contains("is-starred") && !starOnly.querySelector(".wn-x") && !starOnly.querySelector(".jokbo-note-wrong")
    && starOnly.querySelector(".jokbo-star.is-on"), "별표로만 담긴 카드: 노란 띠·켜진 별표, X·틀림 없음");
  await click($$(".jokbo-note")[1].querySelector(".jokbo-star"));
  await until(() => sent("PUT", "/Q2/star").length);
  check(sent("PUT", "/Q2/star").at(-1)?.body.starred === true && $$(".jokbo-note")[1].classList.contains("is-starred")
    && toggle(".wn-bar", "별표만")?.textContent?.includes("3"), "퀴즈 카드 별표 단추가 저장하고 띠·별표만 수가 바뀐다");
  await click(toggle(".wn-bar", "별표만"));
  check($$(".jokbo-note").length === 3, "별표만 → 별표 카드 3장");
  await click(toggle(".wn-bar", "별표만"));
  await click($$(".jokbo-note")[1].querySelector(".jokbo-star"));
  await until(() => sent("PUT", "/Q2/star").length === 2);
  check(sent("PUT", "/Q2/star").at(-1)?.body.starred === false && !$$(".jokbo-note")[1].classList.contains("is-starred"), "다시 누르면 별표를 뗀다");
  check($(".wn-solve")?.getAttribute("href") === "/study/mix?l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261103_02&l=%EC%95%BD%EB%A6%AC%ED%95%99%2F261105_01&wrong=1", "퀴즈로 풀기 → 오답 풀기(강의 둘)");
  check($$(".jokbo-note")[0].querySelector(".wn-tier")?.textContent === "Must-Know" && text(".jokbo-note .jokbo-note-wrong") === "틀림 3", "중요도·틀린 횟수");
  await until(() => byText(".jokbo-note:first-child .wn-foot button", "선지 보기"));
  check(!$$(".jokbo-note")[0].querySelector(".bank-option"), "주관식: 선지는 접혀 있다");
  await click(byText(".jokbo-note:first-child .wn-foot button", "선지 보기"));
  check($$(".jokbo-note")[0].querySelectorAll(".bank-option").length === 3, "선지 보기로 편다");
  await click(byText(".jokbo-note:first-child .wn-foot button", "정답 보기"));
  await until(() => $$(".jokbo-note")[0].querySelector(".quiz-answer"));
  check($$(".jokbo-note")[0].querySelector(".quiz-answer")?.textContent?.includes("GP Ib-IX-V"), "정답 보기");
  const evidence = $$(".jokbo-note")[0].querySelector<HTMLDetailsElement>("details.wn-evidence");
  check(evidence && !evidence.open && evidence.textContent?.includes("근거 슬라이드1") && !evidence.querySelector(".wn-evidence-body"), "근거 슬라이드는 접혀 있고 아직 안 그린다");
  check(!$$(".jokbo-note")[1].querySelector("details.wn-evidence"), "근거가 없는 문항은 줄이 없다");
  check(!calls.some(c => c.path.includes("/sessions") || c.path.endsWith("/events")), "답을 봐도 학습 기록을 쓰지 않는다");

  await click(toggle(".wn-bar", "객관식"));
  check(localStorage.getItem("studyez:main-quiz-mode") === "mcq" && toggle(".wn-bar", "객관식")?.getAttribute("aria-checked") === "true", "객관식 스위치는 풀이 화면과 같은 설정");
  await click(toggle(".wn-bar", "객관식"));

  await click($$(".jokbo-note")[2].querySelector(".wn-x"));
  await until(() => sent("PUT", "/Q3/wrong-note").length);
  check($$(".jokbo-note.is-gone").length === 1 && sent("PUT", "/Q3/wrong-note").at(-1)?.body.removed === true, "퀴즈 X → 빼기 저장(알림은 이미 봤다)");
  check($(".wn-solve")?.getAttribute("href")?.endsWith("261103_02&wrong=1") && text(".wn-solve").includes("2"), "다 뺀 강의는 풀기에서 빠진다");
  await click($(".jokbo-note.is-gone .wn-undo"));
  await until(() => sent("PUT", "/Q3/wrong-note").length === 2);
  check(sent("PUT", "/Q3/wrong-note").at(-1)?.body.removed === false, "다시 담기");

  // ── 다른 블럭은 고를 때 묻는다 ──
  await click($$(".wn-source button")[0]);
  await until(() => $(".jokbo-note") && toggle(".wn-bar", "별표만"));
  check(!asked("/api/jokbo/wrong-notes").some(p => p.includes("E0")) && !$$(".jokbo-note").some(c => c.textContent?.includes("등용적")), "지난 블럭 오답은 아직 없다");
  await click($(".wn-block .block-picker-button"));
  check($$(".wn-block .block-menu [role=option]").map(b => b.querySelector("b")?.textContent).join("|") === "심혈관|혈액이번 블럭", "블럭 메뉴: 심혈관 · 혈액(이번 블럭)");
  await click(byText(".wn-block .block-menu [role=option]", "심혈관"));
  await until(() => $$(".jokbo-note").length === 1 && $$(".wn-source button b").every(b => b.textContent !== "…"));
  check(asked("/api/jokbo/wrong-notes").at(-1) === "/api/jokbo/wrong-notes?event=E0" && $(".jokbo-note")?.textContent?.includes("등용적"), "심혈관을 고르면 그 칸만 묻고 그 오답만 보인다");
  check($$(".wn-source button").map(b => b.textContent).join("|") === "족보1|퀴즈1", "스위치 수도 고른 블럭의 것");
  await click($(".wn-block .block-picker-button"));
  await click(byText(".wn-block .block-menu [role=option]", "혈액"));
  await until(() => $$(".jokbo-note").length === 3);
  check($$(".jokbo-note").length === 3 && text(".wn-block .block-picker-button").includes("혈액"), "이번 블럭으로 돌아온다");

  // ── 족보 오답 풀기 시작 화면 ──
  await click($(".wn-solve"));
  await until(() => where.startsWith("/study/jokbo-mix") && $(".mq-start-button .mq-card-count")?.textContent === "3");
  check(text("h1").startsWith("족보 오답 풀기 · 2개 강의"), "족보 오답 풀기 시작 화면");
  check(text(".mq-start-button .mq-card-count") === "3", "오답노트 문항만(강의 문항 4개 중 3개)");
  check(byText(".mq-focus button", "같은 교수만") && toggle(".mq-mix-checks", "별표만") && byText(".mq-mode button", "섞어풀기"), "교수·별표만·순서를 고른다");
  await click(toggle(".mq-mix-checks", "별표만"));
  check(text(".mq-start-button .mq-card-count") === "1", "별표만 → 1");
  results.push("ALL PASSED"); show();
}
main().catch(error => { results.push(`FAIL ${(error as Error).message}`); show(); });
