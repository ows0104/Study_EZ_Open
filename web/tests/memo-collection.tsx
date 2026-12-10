/**
 * 자유 노트의 「메모 모음」(docs/changes/2026-12-10-memo-collection). 가짜 API로 NotesPage만 띄운다.
 * `?memos`는 검사 없이 「메모 모음」이 열린 화면만, `?empty`는 메모가 하나도 없을 때를 본다.
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import "../src/styles/base.css";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };

const COLLECTION = {
  updatedAt: "2026-12-10T00:12:00Z",
  lectures: [
    { key: "감염과 면역/261105_05", title: "세균 독소와 병원성", date: "2026-11-05",
      quiz: [
        { id: "q1", question: "콜레라 독소가 장 상피세포에서 cAMP를 올리는 기전은?", at: "2026-12-08T10:00:00Z",
          text: "**Gs** 고정 → cAMP↑. 백일해는 `Gi` 억제라 결과는 같고 표적이 다르다." },
        { id: "q2", question: "내독소(LPS)를 만드는 세균은?", at: "2026-12-09T09:30:00Z",
          text: "그람음성만.\n- lipid A가 독성\n- O 항원은 혈청형" },
      ],
      jokbo: [
        { id: "j1", question: "2025 가교수 12번 · 다음 중 A-B 독소가 아닌 것은?", at: "2026-12-09T11:10:00Z", text: "선지 3이 헷갈림. superantigen은 A-B 구조가 아니다." },
      ] },
    { key: "감염과 면역/261107_02", title: "바이러스의 복제", date: "2026-11-07",
      quiz: [
        { id: "q3", question: "역전사효소를 쓰는 DNA 바이러스는?", at: "2026-12-09T20:05:00Z",
          text: "| 바이러스 | 유전체 |\n|---|---|\n| HBV | 부분 이중가닥 DNA |\n| HIV | (+)ssRNA |\n\n> HBV만 DNA인데 RT를 쓴다" },
      ],
      jokbo: [] },
    { key: "감염과 면역/261110_03", title: "항생제 내성 기전", date: "2026-11-10",
      quiz: [],
      jokbo: [
        { id: "j2", question: "2024 나교수 7번 · MRSA의 내성 기전은?", at: "2026-12-07T08:00:00Z", text: "mecA → PBP2a" },
        { id: "j3", question: "2023 나교수 3번 · ESBL 생성균의 치료제는?", at: "2026-12-10T00:12:00Z", text: "carbapenem. 3세대 cephalosporin은 **안 됨**." },
      ] },
  ],
};
const NOTES = [
  { id: "n1", title: "감염과 면역 정리", tags: ["감염"], updatedAt: "2026-12-09T12:00:00Z",
    blocks: [{ id: "b1", type: "h1", html: "세균" }, { id: "b2", type: "text", html: "그람 염색부터 다시 보기" }] },
  { id: "n2", title: "시험 전날 볼 것", tags: [], updatedAt: "2026-12-06T03:00:00Z", blocks: [{ id: "b3", type: "todo", html: "독소 표", checked: false }] },
];

window.fetch = (async (input: RequestInfo | URL) => {
  const path = decodeURIComponent(new URL(String(input), location.origin).pathname);
  const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  if (path === "/api/me") return json({ id: "test", email: "student@studyez.kr", approved: true, isAdmin: false, canManage: false, cohort: "2026", multiCohort: false });
  if (path === "/api/me/memo-collection") return json(location.search.includes("empty") ? { updatedAt: "", lectures: [] } : COLLECTION);
  if (path === "/api/me/notes") return json({ notes: NOTES.map(({ blocks: _blocks, ...summary }) => summary) });
  const note = NOTES.find(n => path === `/api/me/notes/${n.id}`);
  if (note) return json(note);
  return json({});
}) as typeof fetch;

const check = (value: unknown, message: string) => { if (!value) throw new Error(message); results.push(`PASS ${message}`); show(); };
const tick = (ms = 60) => new Promise(resolve => setTimeout(resolve, ms));
const until = async (test: () => unknown) => { for (let i = 0; i < 80 && !test(); i++) await tick(); };
const $ = <T extends Element = HTMLElement>(s: string) => document.querySelector<T & HTMLElement>(s);
const $$ = (s: string) => [...document.querySelectorAll<HTMLElement>(s)];

try {
  const { NotesPage } = await import("../src/notes/NotesPage");
  createRoot(document.getElementById("root")!).render(<MemoryRouter><NotesPage /></MemoryRouter>);
  const empty = location.search.includes("empty");
  await until(() => $$(".notes-item").length >= (empty ? 2 : 3) && $(".nb-editor"));
  if (location.search.includes("memos")) {
    $<HTMLButtonElement>(".notes-item.is-memos .notes-item-open")?.click();
    results.push("view"); show();
  } else if (empty) {
    await tick(300);
    check($$(".notes-item").length === 2 && !$(".notes-item.is-memos"), "메모가 하나도 없으면 「메모 모음」 줄이 없다");
    results.push("ALL PASSED"); show();
    document.title = "PASS";
  } else {
    // ── 목록 맨 위에 자동으로 생긴 줄. 지울 수 없고, 처음에는 쓰던 노트가 열려 있다.
    const items = $$(".notes-item");
    check(items[0].classList.contains("is-memos") && items[0].querySelector("b")?.textContent === "메모 모음" && items.length === 3,
      "목록 맨 위에 「메모 모음」이 있다");
    check(!items[0].querySelector(".notes-item-delete") && items[0].querySelector("small")?.textContent, "지우기 단추가 없고 마지막으로 고친 때가 보인다");
    check(!items[0].classList.contains("is-active") && items[1].classList.contains("is-active") && !$(".memo-collection"), "처음에는 노트가 열려 있다");

    // ── 열면 강의(대제목) > 퀴즈 메모·족보 메모(중제목) > 메모(쓴 순서).
    items[0].querySelector<HTMLButtonElement>(".notes-item-open")!.click(); await until(() => $(".memo-collection"));
    check($(".memo-collection .nb-title")?.textContent === "메모 모음" && $(".notes-item.is-memos.is-active") && $$(".notes-item.is-active").length === 1,
      "「메모 모음」이 열리고 그 줄만 골라진다");
    check($$(".memo-collection h2").map(h => h.textContent).join("|") === "세균 독소와 병원성|바이러스의 복제|항생제 내성 기전", "대제목은 강의 제목, 받은 순서대로");
    const lectures = $$(".memo-collection-lecture");
    check($$(".memo-collection h2").every(h => h.classList.contains("is-h1")) && $$(".memo-collection h3").every(h => h.classList.contains("is-h2")),
      "노트의 대제목·중제목 글씨를 쓴다");
    const heads = (section: HTMLElement) => [...section.querySelectorAll("h3")].map(h => h.textContent).join("|");
    check(heads(lectures[0]) === "퀴즈 메모|족보 메모" && heads(lectures[1]) === "퀴즈 메모" && heads(lectures[2]) === "족보 메모",
      "중제목은 퀴즈 메모·족보 메모, 메모가 없는 쪽은 그리지 않는다");
    const lists = [...lectures[0].querySelectorAll<HTMLElement>(".memo-collection-list")];
    check(lists.length === 2 && lists[0].children.length === 2 && lists[1].children.length === 1, "메모는 그 중제목 아래에 선다");
    check([...lists[0].querySelectorAll(".memo-collection-question")].map(p => p.textContent).join("|")
      === "콜레라 독소가 장 상피세포에서 cAMP를 올리는 기전은?|내독소(LPS)를 만드는 세균은?", "받은 순서(쓴 순서) 그대로, 어느 문제의 메모인지 한 줄");
    check(lists[0].querySelector("strong")?.textContent === "Gs" && lists[0].querySelector("code")?.textContent === "Gi"
      && lists[0].querySelectorAll(".mq-md ul > li").length === 2 && lectures[1].querySelector("table") && lectures[1].querySelector("blockquote"),
      "메모는 문제에서 보이는 대로 마크다운으로 그린다");
    const firstEntry = lists[0].children[0] as HTMLElement, inner = lists[0].querySelector<HTMLElement>(".mq-md ul > li")!;
    check(getComputedStyle(inner).borderTopWidth === "0px" && getComputedStyle(firstEntry.nextElementSibling!).borderTopWidth !== "0px",
      "구분선은 메모 사이에만 — 메모 안 목록 줄에는 없다");
    check(!$(".memo-collection [contenteditable]") && !$(".memo-collection button") && !$(".memo-collection textarea"), "읽기 전용이다(고치는 곳이 없다)");

    // ── 노트를 누르면 편집기로 돌아간다.
    $$(".notes-item")[2].querySelector<HTMLButtonElement>(".notes-item-open")!.click();
    await until(() => !$(".memo-collection") && $(".nb-title")?.textContent === "시험 전날 볼 것");
    check(!$(".memo-collection") && $(".nb-title")?.textContent === "시험 전날 볼 것" && !$(".notes-item.is-memos.is-active") && $$(".notes-item")[2].classList.contains("is-active"),
      "노트를 누르면 그 노트의 편집기로 돌아간다");
    results.push("ALL PASSED"); show();
    document.title = "PASS";
  }
} catch (cause) {
  results.push(`FAIL ${(cause as Error).message}`); show();
  document.title = "FAIL";
  console.error(cause);
}
