/**
 * 복습 퀴즈 별표(docs/changes/2026-12-08-mq-star). 가짜 API로 RootSolve만 띄운다.
 * 별표 단추는 넓은 화면은 아래 막대(되돌리기와 Again 사이), 좁은 화면은 카드 오른쪽 위에, `(자판 자리, 한글 입력 중도)·Shift+`로 켜고 끈다(2026-12-08 Q에서 바꿈), 저장(PUT …/star), 답 뒤에도 된다,
 * 메모 입력 중의 `는 별표가 아니다, 다른 문항으로 갔다 와도 방금 바꾼 값이 보인다, 옛 서버(starred 없음)·내 문제에는 단추가 없다,
 * 저장에 실패하면 되돌리고 알린다.
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import "../src/styles/base.css";
import "../src/bank/main-quiz.css";
import type { RootView } from "../src/types/rootLearning";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => { if (!value) throw new Error(message); results.push(`PASS ${message}`); show(); };
const frame = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
const $ = <T extends Element = HTMLElement>(s: string) => document.querySelector<T & HTMLElement>(s);

const calls: { path: string; body: any }[] = [];
let failNext = false;
window.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const path = decodeURIComponent(new URL(String(input), location.origin).pathname);
  const body = init.body ? JSON.parse(String(init.body)) : null;
  calls.push({ path, body });
  if (failNext) { failNext = false; return new Response(JSON.stringify({ detail: "서버 오류" }), { status: 500, headers: { "Content-Type": "application/json" } }); }
  return new Response(JSON.stringify(path.endsWith("/star") ? { starred: body.starred } : { memo: body?.text ?? "" }),
    { status: 200, headers: { "Content-Type": "application/json" } });
}) as typeof fetch;
const stars = () => calls.filter(c => c.path.endsWith("/star"));

const question = (id: string, extra: object = {}) => ({ question_id: id, question: `${id} 문제?`, concept_id: "C1", tier: "Core", importance: 5,
  format: "basic", retrieval_direction: "recall", source_refs: [], conflict_id: "", options: [], matching_left: [], matching_right: [],
  sequence_items: [], ...extra }) as never;
const view = (id: string, opts: { answered?: boolean; starred?: boolean; mine?: boolean } = {}): RootView => ({
  sessionId: "s1", revision: "v1", version: 1, day: "2026-12-08", policy: {} as RootView["policy"], position: 0, count: 3,
  finished: false, blocked: null, canUndo: false, mapSeen: false, summary: {} as RootView["summary"],
  task: { id: `t-${id}`, question: question(id, opts.mine ? { personalAdded: true } : {}), response: null, attempted: opts.answered ? true : null, helped: false,
    ...(opts.starred === undefined ? {} : { starred: opts.starred }),
    answer: opts.answered ? { answer: "답", answerUnits: [], answerPairs: [], correctOrder: [], correctOptionIds: [], medicalReview: null, slides: [], memo: "" } as never : null },
});
const key = (code: string, k: string, shift = false) => {
  const e = new KeyboardEvent("keydown", { key: k, code, shiftKey: shift, bubbles: true, cancelable: true });
  (document.activeElement ?? document.body).dispatchEvent(e);
  return e;
};

try {
  const { RootSolve } = await import("../src/bank/RootSolve");
  const errors: string[] = [];
  const root = createRoot(document.getElementById("root")!);
  const render = (v: RootView) => root.render(<MemoryRouter><main className="root-learning main-quiz-learning">
    <RootSolve view={v} scope="star" disabled={false} advancing={false} onAction={() => {}} onToday={() => {}} onError={m => errors.push(m)}
      mineBase="/api/root-learning/lectures/test/demo" />
  </main></MemoryRouter>);

  render(view("Q1", { starred: false })); await frame();
  // 자리(2026-12-09-star-bar-pc): 900px 이상은 아래 막대의 되돌리기 바로 다음, 그보다 좁으면 문제 카드 안 맨 앞(오른쪽 위).
  const wide = matchMedia("(min-width: 900px)").matches;
  if (wide) check($(".quiz-bar .mq-star") && $(".quiz-bar .quiz-undo")!.nextElementSibling === $(".quiz-bar .mq-star") && !$(".mq-card > .mq-star"),
    `넓은 화면(${innerWidth}px): 별표는 아래 막대의 되돌리기 바로 다음, 카드 안에는 없다`);
  else check($(".mq-card > .mq-star") && $(".mq-card > .mq-star") === $(".mq-card")!.firstElementChild && !$(".quiz-bar .mq-star"),
    `좁은 화면(${innerWidth}px): 별표는 문제 카드 안 맨 앞(오른쪽 위), 아래 막대에는 없다`);
  // 카드 안 별표는 별 아이콘만(2026-12-09-star-mobile-icon): 「별표」 글씨는 0px, 단축키 표시는 숨김. 이름은 읽기 프로그램에 남는다.
  if (!wide) {
    const star = $(".mq-card > .mq-star")!, icon = star.querySelector("span")!, kbd = star.querySelector("kbd");
    check(getComputedStyle(star).fontSize === "0px" && parseFloat(getComputedStyle(icon).fontSize) >= 18 && (!kbd || getComputedStyle(kbd).display === "none")
      && star.textContent?.includes("별표") && star.getBoundingClientRect().width <= 44, "좁은 화면: 카드 안 별표는 별 아이콘만(글씨·단축키 숨김)");
  }
  check($(".mq-star")?.getAttribute("aria-pressed") === "false" && $(".mq-star")?.textContent?.includes("☆"), "처음은 꺼짐");
  check(!key("KeyQ", "q").defaultPrevented, "Q는 이제 별표가 아니다");
  check(key("Backquote", "`").defaultPrevented, "`를 삼킨다");
  await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "true" && $(".mq-star.is-on"), "` → 켜짐");
  await frame();
  check(stars().at(-1)?.path === "/api/root-learning/lectures/test/demo/questions/Q1/star" && stars().at(-1)?.body.starred === true, "켜짐 저장");
  key("Backquote", "Process"); await frame(); await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "false" && stars().at(-1)?.body.starred === false, "한글 입력 중(같은 자리) → 꺼짐 저장");
  key("Backquote", "~", true); await frame(); await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "true", "Shift+`도 된다");

  // 다른 문항에 갔다가 돌아오면(서버 값은 아직 옛 false) 방금 켠 값이 보인다.
  render(view("Q2", { starred: false })); await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "false", "다음 문항은 제 값");
  render(view("Q1", { starred: false })); await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "true", "돌아오면 방금 바꾼 별표");

  // 답 뒤에도 된다. 단추 클릭.
  render(view("Q3", { starred: true, answered: true })); await frame();
  check($(".mq-star.is-on") && $(".quiz-bar .quiz-grade"), "답 화면: 켜진 별표");
  if (wide) check($(".quiz-bar .quiz-undo")!.nextElementSibling === $(".quiz-bar .mq-star") && $(".quiz-bar .mq-star")!.nextElementSibling?.classList.contains("is-again"),
    "답 화면 넓은 막대: 되돌리기 · 별표 · Again 순서");
  $(".mq-star")!.click(); await frame(); await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "false" && stars().at(-1)?.path.endsWith("/Q3/star") && stars().at(-1)?.body.starred === false, "답 뒤 단추로 끔");
  // 메모 입력 중의 `는 글자다.
  const before = stars().length;
  const memoOpen = [...document.querySelectorAll<HTMLButtonElement>(".mq-memo button")].find(b => b.textContent?.includes("메모"));
  memoOpen?.click(); await frame();
  const area = $<HTMLTextAreaElement>(".mq-memo textarea");
  if (area) { area.focus(); key("Backquote", "`"); await frame(); }
  check(area && stars().length === before, "메모 입력 중 `는 별표가 아니다");
  area?.blur();

  // 저장 실패 → 되돌리고 알림.
  render(view("Q4", { starred: false })); await frame();
  failNext = true;
  $(".mq-star")!.click(); await frame();
  for (let i = 0; i < 20 && !errors.length; i++) await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "false" && errors.some(m => m.includes("별표")), "저장 실패 → 되돌리고 알림");

  // 옛 서버(starred 없음)·내 문제: 단추 없음, Q 무시.
  render(view("Q5")); await frame();
  check(!$(".mq-star") && !key("Backquote", "`").defaultPrevented, "옛 서버: 단추 없음, ` 무시");
  render(view("mine-1", { starred: false, mine: true })); await frame();
  check(!$(".mq-star"), "내 문제: 단추 없음");
  // 답 화면 막대(되돌리기·평가 넷·제외하기)가 화면 폭 안에 든다. 폰 폭(375)에서도 이 고정물을 돌린다.
  render(view("Q1", { starred: true, answered: true })); await frame();
  const barBox = $(".quiz-bar")!.getBoundingClientRect();
  const over = [...document.querySelectorAll(".quiz-bar button")].filter(b => b.getBoundingClientRect().right > barBox.right + 1 || b.getBoundingClientRect().left < barBox.left - 1);
  check(!over.length && barBox.right <= innerWidth + 1, `답 화면 막대가 폭(${innerWidth}px) 안에 든다`);
  // 미리 받은 다음 문항으로 넘어가도 별표 값이 따라온다(2026-12-09-star-bar-pc: 새로고침 뒤 첫 문제만 별표가 보였다).
  const { moveAhead } = await import("../src/bank/rootPredict");
  const nextTask = { id: "t-Q2", question: question("Q2"), answer: null, helped: false, starred: true };
  const moved = moveAhead(view("Q1", { starred: false }), p => p === 1 ? { position: 1, taskId: "t-Q2", blocked: null, task: nextTask } as never : undefined, new Set());
  check(moved?.task?.starred === true, "미리 받은 다음 문항도 starred를 옮긴다");
  render(moved!); await frame();
  check($(".mq-star")?.getAttribute("aria-pressed") === "true", "미리 받은 다음 문항에서도 별표 단추가 보인다");
  results.push("ALL PASSED"); show();
} catch (error) { results.push(`FAIL ${String((error as Error).message ?? error)}`); show(); }
