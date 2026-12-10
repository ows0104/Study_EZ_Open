/**
 * 복습 퀴즈 뒷면 「내 메모」(docs/changes/2026-12-09-quiz-memo). 가짜 API로 RootSolve만 띄운다.
 * 설정 「순서」의 복습 퀴즈 묶음(settings/SolveBlocks.tsx)을 위에 같이 그려, 차례·보임을 바꾸면 카드가 따라 바뀌는지 본다.
 * `?view=filled|empty`는 검사 없이 그 상태만 띄운다(화면 확인용).
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import "../src/styles/base.css";
import "../src/bank/main-quiz.css";
import "../src/settings/settings.css";
import type { RootView } from "../src/types/rootLearning";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => { if (!value) throw new Error(message); results.push(`PASS ${message}`); show(); };
// 창이 가려져 있으면 requestAnimationFrame이 돌지 않는다 — 그때는 타이머로 넘어간다.
const frame = () => new Promise<void>(resolve => {
  const timer = setTimeout(resolve, 120);
  requestAnimationFrame(() => requestAnimationFrame(() => { clearTimeout(timer); resolve(); }));
});
const $ = <T extends Element = HTMLElement>(s: string) => document.querySelector<T & HTMLElement>(s);

const calls: { path: string; method: string; body: any }[] = [];
/** 가짜 서버의 화면 설정(/api/me/preferences). */
const saved: Record<string, string> = {};
window.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const path = decodeURIComponent(new URL(String(input), location.origin).pathname);
  const body = init.body ? JSON.parse(String(init.body)) : null;
  calls.push({ path, method: init.method ?? "GET", body });
  if (path.endsWith("/preferences") && body?.values) for (const [k, v] of Object.entries(body.values)) { if (v === null) delete saved[k]; else saved[k] = String(v); }
  const json = path.endsWith("/memo") ? { memo: body?.text ?? "" }
    : path.endsWith("/shortcuts") ? { bindings: body?.bindings ?? {} }
    : path.endsWith("/preferences") ? { values: { ...saved } } : {};
  return new Response(JSON.stringify(json), { status: 200, headers: { "Content-Type": "application/json" } });
}) as typeof fetch;

export const MEMO = `## 헷갈린 점
**외독소**는 *그람양성·음성* 둘 다 만든다. 내독소(LPS)는 그람음성만.

- 콜레라 독소: \`Gs\` 활성 → cAMP↑
- 백일해 독소: \`Gi\` 억제 → cAMP↑
  - 둘 다 ADP-ribosylation

1. 독소 이름
2. 표적 G 단백
3. 결과

> 시험 전날 다시 보기

| 독소 | 표적 |
|---|---|
| 콜레라 | Gs |
| 백일해 | Gi |

[강의록 12쪽](https://example.com/slide12)`;

const question = (id: string) => ({ question_id: id, question: "콜레라 독소가 장 상피세포에서 cAMP를 올리는 기전은?", concept_id: "C1", tier: "Core", importance: 5,
  format: "basic", retrieval_direction: "recall", source_refs: [], conflict_id: "", options: [], matching_left: [], matching_right: [],
  sequence_items: [] }) as never;
const view = (id: string, opts: { answered?: boolean; memo?: string } = {}): RootView => ({
  sessionId: "s1", revision: "v1", version: 1, day: "2026-12-09", policy: {} as RootView["policy"], position: 0, count: 3,
  finished: false, blocked: null, canUndo: false, mapSeen: false, summary: {} as RootView["summary"],
  task: { id: `t-${id}`, question: question(id), response: null, attempted: opts.answered ? true : null, helped: false, starred: false,
    answer: opts.answered ? { answer: "Gs 단백의 ADP-ribosylation으로 adenylate cyclase가 계속 켜진다",
      explanation: "GTPase 활성이 막힌 Gs가 adenylate cyclase를 계속 자극해 cAMP가 오르고, Cl⁻ 분비가 늘어 수양성 설사가 생긴다.",
      answerUnits: [], answerPairs: [], correctOrder: [], correctOptionIds: [], medicalReview: null, slides: [], memo: opts.memo ?? "" } as never : null },
});
const key = (code: string, k: string, extra: KeyboardEventInit = {}) => {
  const e = new KeyboardEvent("keydown", { key: k, code, bubbles: true, cancelable: true, ...extra });
  (document.activeElement ?? document.body).dispatchEvent(e);
  return e;
};

try {
  const { RootSolve } = await import("../src/bank/RootSolve");
  const errors: string[] = [];
  const root = createRoot(document.getElementById("root")!);
  let memo = "";
  const { SolveBlocks } = await import("../src/settings/SolveBlocks");
  const proto = new URLSearchParams(location.search).get("view") !== "empty";
  const render = (v: RootView) => root.render(<MemoryRouter><main className="root-learning main-quiz-learning">
    {/* 화면 확인용: 설정 「순서」에 들어갈 묶음을 설정 창 줄 모양 그대로 위에 둔다. */}
    {proto ? <div className="settings-pane" style={{ maxWidth: 420, margin: "0 auto 28px", padding: "4px 20px 12px", border: "1px solid var(--line)", borderRadius: 12 }}>
      <h2 className="set-heading">복습 퀴즈</h2><div data-card="review"><SolveBlocks card="review" /></div>
      <h2 className="set-heading">족보 퀴즈</h2><div data-card="jokbo"><SolveBlocks card="jokbo" /></div></div> : null}
    <RootSolve view={v} scope="memo" disabled={false} advancing={false} onAction={() => {}} onToday={() => {}} onError={m => errors.push(m)}
      mineBase="/api/root-learning/lectures/test/demo" onMemo={(_, text) => { memo = text; render(view("Q1", { answered: true, memo })); }} />
  </main></MemoryRouter>);

  const only = new URLSearchParams(location.search).get("view");
  if (only) {
    memo = only === "empty" ? "" : MEMO;
    render(view("Q1", { answered: true, memo }));
    results.push(`view=${only}`); show();
  } else {
    const { saveSolveOrder, showSolveBlock, resetSolveOrder } = await import("../src/bank/solveOrder");
    resetSolveOrder();
    const memoPuts = () => calls.filter(c => c.path.endsWith("/memo") && c.method === "PUT");
    const type = (area: HTMLTextAreaElement, text: string) => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(area, text);
      area.dispatchEvent(new Event("input", { bubbles: true }));
    };
    const before = (a: Element | null, b: Element | null) => !!a && !!b && !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    const slidesNote = () => [...document.querySelectorAll<HTMLElement>(".mq-card .bank-note")].find(p => p.textContent?.includes("참고 슬라이드")) ?? null;

    // ── 답을 보기 전: 메모 칸도 M도 없다.
    render(view("Q1")); await frame();
    check(!$(".mq-memo") && !key("KeyM", "m").defaultPrevented, "답을 보기 전에는 메모 칸이 없고 M을 삼키지 않는다");

    // ── 빈 메모: 가운데 「메모 쓰기」 단추 하나, 단축키 M.
    render(view("Q1", { answered: true })); await frame(); await frame();
    const add = $<HTMLButtonElement>(".mq-memo.is-empty button")!;
    const card = $(".mq-card")!.getBoundingClientRect(), addBox = add.getBoundingClientRect();
    check(add.textContent?.includes("메모 쓰기") && Math.abs((addBox.left + addBox.right) / 2 - (card.left + card.right) / 2) < 2,
      "빈 메모: 「메모 쓰기」 단추가 카드 가운데에 있다");
    check(add.querySelector("kbd")?.textContent === "M" && add.getAttribute("aria-keyshortcuts") === "M", "단추에 단축키 M이 보인다");
    check(key("KeyM", "m").defaultPrevented, "M을 삼킨다"); await frame();
    let area = $<HTMLTextAreaElement>(".mq-memo.is-editing textarea")!;
    check(area && document.activeElement === area && area.value === "", "M → 메모 입력이 열리고 초점이 간다(글자 m은 들어가지 않는다)");
    check(!key("KeyM", "m").defaultPrevented && !key("Digit1", "1").defaultPrevented, "쓰는 동안 M·1은 글자다");
    key("Escape", "Escape"); await frame();
    check($(".mq-memo.is-empty") && !$(".mq-memo textarea"), "Esc로 닫으면 다시 「메모 쓰기」");
    check(key("KeyM", "ㅡ").defaultPrevented, "한글 입력 상태(같은 자리 ㅡ)에서도 M"); await frame();

    // ── 저장하면 해설 상자와 같은 틀에 마크다운으로 그린다.
    area = $<HTMLTextAreaElement>(".mq-memo textarea")!;
    type(area, MEMO); await frame();
    key("Enter", "Enter", { ctrlKey: true }); await frame(); await frame(); await frame();
    check(memoPuts().at(-1)?.path === "/api/root-learning/lectures/test/demo/questions/Q1/memo" && memoPuts().at(-1)?.body.text === MEMO, "Ctrl+Enter로 글 그대로 저장");
    const text = $(".mq-memo .mq-memo-text")!;
    check(text.querySelector("h4")?.textContent === "헷갈린 점" && text.querySelector("strong")?.textContent === "외독소" && text.querySelector("em"), "제목·굵게·기울임");
    check(text.querySelectorAll("ul > li").length === 3 && text.querySelector("ul ul > li")?.textContent === "둘 다 ADP-ribosylation"
      && text.querySelectorAll("ol > li").length === 3, "목록과 들여쓴 하위 목록, 번호 목록");
    check(text.querySelector("code")?.textContent === "Gs" && text.querySelector("blockquote")?.textContent === "시험 전날 다시 보기", "`코드`·인용");
    check(text.querySelectorAll("table th").length === 2 && text.querySelectorAll("table tbody tr").length === 2, "표");
    const link = text.querySelector<HTMLAnchorElement>("a")!;
    check(link.textContent === "강의록 12쪽" && link.href === "https://example.com/slide12" && link.target === "_blank" && link.rel.includes("noreferrer"), "링크는 새 창");
    const box = $(".mq-memo")!, expl = $(".quiz-explanation")!;
    const mb = box.getBoundingClientRect(), eb = expl.getBoundingClientRect();
    check(Math.abs(mb.left - eb.left) < 1 && Math.abs(mb.width - eb.width) < 1
      && getComputedStyle(box).borderRadius === getComputedStyle(expl).borderRadius && getComputedStyle(box).padding === getComputedStyle(expl).padding,
      "메모 상자는 해설 상자와 같은 폭·자리·모서리·여백");
    check($(".mq-memo-head h2")?.textContent === "내 메모"
      && getComputedStyle($(".mq-memo-head h2")!).fontSize === getComputedStyle(expl.querySelector("h2")!).fontSize, "제목 「내 메모」는 「해설」과 같은 크기");

    // ── 고치기: 쓴 글 그대로 열린다. 취소하면 그대로.
    const editButton = $<HTMLButtonElement>(".mq-memo-edit")!;
    check(editButton.textContent?.includes("고치기") && editButton.querySelector("kbd")?.textContent === "M", "「고치기」에도 M");
    editButton.click(); await frame();
    area = $<HTMLTextAreaElement>(".mq-memo textarea")!;
    check(area.value === MEMO && document.activeElement === area, "고치기 → 쓴 글(마크다운 원문)이 그대로 열린다");
    $<HTMLButtonElement>(".mq-memo-actions button")!.click(); await frame();
    check($(".mq-memo-text h4") && !$(".mq-memo textarea"), "취소 → 그대로");

    // ── 메모 속 태그·위험한 주소는 글자일 뿐이다. 옛 메모(줄바꿈만 쓴 글)는 줄이 그대로다.
    render(view("Q2", { answered: true, memo: '<img src=x onerror="window.__hit=1"> [눌러](javascript:alert(1))\n둘째 줄' })); await frame(); await frame();
    const plain = $(".mq-memo-text")!;
    check(!plain.querySelector("img") && !plain.querySelector("a") && !(window as any).__hit && plain.textContent?.includes("<img src=x"), "태그·javascript: 주소는 글자로만 보인다");
    check(plain.querySelectorAll("p").length === 1 && plain.querySelectorAll("br").length === 1, "문단 안의 줄바꿈은 그대로 줄바꿈");

    // ── 설정 「순서」의 묶음: 네 줄, 핀은 메모·근거 슬라이드에만.
    render(view("Q3", { answered: true, memo: "메모" })); await frame(); await frame();
    const rows = (card = "review") => [...document.querySelectorAll<HTMLElement>(`[data-card="${card}"] .set-row`)].map(row => row.textContent?.trim());
    check(rows().join("|") === "문제|정답·해설|메모|근거 슬라이드", "설정: 문제 · 정답·해설 · 메모 · 근거 슬라이드");
    check(rows("jokbo").join("|") === "문제|정답·해설|메모" && document.querySelectorAll('[data-card="jokbo"] .set-pin').length === 1,
      "설정: 족보 퀴즈는 문제 · 정답·해설 · 메모, 핀은 메모에만");
    check(document.querySelectorAll('[data-card="review"] .set-pin').length === 2 && $('.set-pin[aria-label="메모 고정"]') && $('.set-pin[aria-label="근거 슬라이드 고정"]'),
      "보임(핀)은 메모·근거 슬라이드에만 있다");
    const order = () => [[".quiz-stem", "문제"], [".quiz-answer", "정답"], [".mq-memo", "메모"]]
      .map(([sel, name]) => [$(sel), name] as const).concat([[slidesNote(), "슬라이드"] as const])
      .filter(([node]) => node).sort(([a], [b]) => (before(a, b) ? -1 : 1)).map(([, name]) => name).join(">");
    check(order() === "문제>정답>메모>슬라이드" && document.querySelectorAll(".mq-card hr.quiz-line").length === 1, "기본 차례: 문제 > 정답·해설 > 메모 > 근거 슬라이드, 가로줄 하나");

    // 손잡이에 초점을 두고 ↑: 메모가 정답·해설 위로.
    const grip = $<HTMLButtonElement>('.set-grip[aria-label="메모 옮기기"]')!;
    grip.focus();
    grip.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowUp", bubbles: true, cancelable: true })); await frame(); await frame();
    check(rows().join("|") === "문제|메모|정답·해설|근거 슬라이드" && order() === "문제>메모>정답>슬라이드", "메모를 한 칸 올리면 카드도 바로 따라 바뀐다");
    check(saved["studyez-solve-rank-memo"] === "1" && saved["studyez-solve-rank-answer"] === "2", "차례는 계정에 저장된다");
    check(rows("jokbo").join("|") === "문제|정답·해설|메모" && (saved["studyez-jokbocard-rank-memo"] ?? "2") === "2", "복습 퀴즈 차례는 족보 퀴즈 차례를 건드리지 않는다");
    saveSolveOrder(["slides", "answer", "question", "memo"]); await frame(); await frame();
    check(order() === "슬라이드>정답>문제>메모" && document.querySelectorAll(".mq-card hr.quiz-line").length === 2, "문제를 가운데 두면 가로줄은 문제 위아래에 선다");

    // 핀을 풀면 그 칸을 그리지 않는다.
    $<HTMLButtonElement>('.set-pin[aria-label="메모 고정"]')!.click(); await frame(); await frame();
    check(!$(".mq-memo") && !key("KeyM", "m").defaultPrevented && saved["studyez-solve-pin-memo"] === "0", "메모를 끄면 메모 칸이 없고 M도 듣지 않는다(계정 저장)");
    $<HTMLButtonElement>('.set-pin[aria-label="근거 슬라이드 고정"]')!.click(); await frame(); await frame();
    check(!slidesNote() && order() === "정답>문제", "근거 슬라이드를 끄면 그 칸도 없다");
    showSolveBlock("question", false); await frame();
    check($(".quiz-stem") && $(".quiz-answer"), "문제와 정답·해설은 끌 수 없다");
    resetSolveOrder(); await frame(); await frame();
    check(order() === "문제>정답>메모>슬라이드" && rows().join("|") === "문제|정답·해설|메모|근거 슬라이드", "초기화 → 기본 차례, 모두 보임");

    check(!errors.length, "오류 없음");
    results.push("ALL PASSED"); show();
    document.title = "PASS";
  }
} catch (cause) {
  results.push(`FAIL ${(cause as Error).message}`); show();
  document.title = "FAIL";
  console.error(cause);
}
