/**
 * Main-Quiz 그림의 가림 칸(2026-12-02 사용자: 「그림에서 라벨을 가리고 이게 뭐게? 하는 문제가 많아」·「라벨을 클릭하면 열리게 할 수 있나?」).
 * 표지가 적힌 그림 위에 덮개를 그려 ① 덮개가 표지 자리를 덮는지 ② 글자 덮개를 누르면 그 칸만 열리고 다시 누르면 닫히는지
 * ③ 글자 없는 덮개는 누를 수 없는지 ④ 누른 뒤 Space(답 보기)가 덮개를 다시 누르지 않는지 ⑤ 답을 열면 전부 열리는지 잰다.
 * 서버·운영 DB를 부르지 않는다. `?src=<그림 주소>&masks=<JSON>`을 주면 그 그림으로 그린다(눈으로 볼 때).
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import "../src/styles/base.css";
import "../src/bank/main-quiz.css";
import type { RootView } from "../src/types/rootLearning";

const results: string[] = [];
const out = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => {
  if (!value) throw new Error(message);
  results.push(`PASS ${message}`); out();
};
const frame = () => new Promise(resolve => setTimeout(resolve, 60));
const wait = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

type Mask = { box: [number, number, number, number]; label: string };
const WIDTH = 1200, HEIGHT = 700;
const LABELS: [string, number, number, string][] = [["양막공간", 820, 120, "A"], ["위판", 840, 300, "B"], ["아래판", 820, 480, "C"], ["필기: A는 양막", 60, 40, ""]];

/** 표지가 적힌 도식 흉내. 표지 글자 자리를 재서 그 자리를 덮는 칸을 만든다. */
function figure() {
  const c = document.createElement("canvas"); c.width = WIDTH; c.height = HEIGHT;
  const g = c.getContext("2d")!;
  g.fillStyle = "#f6f1e6"; g.fillRect(0, 0, WIDTH, HEIGHT);
  g.fillStyle = "#2f7d3a"; g.beginPath(); g.arc(420, 380, 250, 0, Math.PI * 2); g.fill();
  g.fillStyle = "#2d6cdf"; g.beginPath(); g.arc(420, 330, 90, 0, Math.PI * 2); g.fill();
  g.font = "34px sans-serif"; g.textBaseline = "top"; g.strokeStyle = "#111"; g.lineWidth = 2;
  const masks: Mask[] = [];
  for (const [text, x, y, label] of LABELS) {
    g.fillStyle = "#111"; g.fillText(text, x, y);
    const w = g.measureText(text).width;
    if (label) { g.beginPath(); g.moveTo(x - 6, y + 18); g.lineTo(520, 330 + (y - 300) / 3); g.stroke(); }
    masks.push({ box: [(x - 8) / WIDTH, (y - 6) / HEIGHT, (x + w + 8) / WIDTH, (y + 46) / HEIGHT], label });
  }
  return { sha256: "fake-figure", width: WIDTH, height: HEIGHT, url: c.toDataURL("image/png"), alt: "문항 그림 1", masks };
}

const params = new URLSearchParams(location.search);
const real = params.get("src");
const image = real ? { sha256: "real", width: Number(params.get("w") || 1200), height: Number(params.get("h") || 700), url: real, alt: "문항 그림 1",
  masks: JSON.parse(params.get("masks") || "[]") as Mask[] } : figure();
const view = (answered: boolean): RootView => ({
  sessionId: "s1", revision: "v1", version: 1, day: "2026-12-02", policy: {} as RootView["policy"], position: 0, count: 5,
  finished: false, blocked: null, canUndo: true, mapSeen: false, summary: {} as RootView["summary"],
  task: { id: "t1", question: { question_id: "Q1", question: "9일째 주머니배 그림이다. A~C가 가리키는 구조는 각각 무엇인가?", concept_id: "C1", tier: "Core", importance: 5, format: "list",
    retrieval_direction: "recall", source_refs: [], conflict_id: "", options: [], matching_left: [], matching_right: [], sequence_items: [],
    stimuli: [image] } as never,
    response: null, attempted: answered ? true : null, helped: false,
    answer: answered ? { answer: "A: 양막공간 / B: 위판 / C: 아래판", answerUnits: ["A: 양막공간", "B: 위판", "C: 아래판"], answerPairs: [],
      correctOrder: [], correctOptionIds: [], medicalReview: null, slides: [] } as never : null },
});

try {
  const { RootSolve } = await import("../src/bank/RootSolve");
  const root = createRoot(document.getElementById("root")!);
  let answered = false, reveals = 0;
  const render = () => root.render(<MemoryRouter><main className="root-learning main-quiz-learning">
    <RootSolve view={view(answered)} scope="figure" disabled={false} advancing={false}
      onAction={action => { if (action.kind === "reveal") { reveals += 1; answered = true; render(); } }} onToday={() => {}} onError={() => {}} />
  </main></MemoryRouter>);
  try { localStorage.setItem("studyez:quiz-timer", "off"); } catch { /* 저장소 없이도 돈다 */ }
  render();
  const img = () => document.querySelector<HTMLImageElement>(".mq-card .bank-stimuli img")!;
  for (let i = 0; i < 50 && !(img()?.complete && img().naturalWidth); i++) await wait(50);
  await frame();
  if (real) { results.push("real image: look at it"); out(); throw null; }

  const covers = () => [...document.querySelectorAll<HTMLElement>(".mq-card .stimulus-mask")];
  const buttons = () => [...document.querySelectorAll<HTMLButtonElement>(".mq-card button.stimulus-mask")];
  check(covers().length === 4 && buttons().length === 3, `four covers, three of them buttons (covers ${covers().length}, buttons ${buttons().length})`);
  check(buttons().map(b => b.textContent).join("") === "ABC", "the lettered covers read A, B, C");
  const ir = img().getBoundingClientRect();
  for (const [i, cover] of covers().entries()) {
    const r = cover.getBoundingClientRect(), [l, t, rr, b] = image.masks[i].box;
    check(Math.abs(r.left - (ir.left + l * ir.width)) < 1.5 && Math.abs(r.top - (ir.top + t * ir.height)) < 1.5
      && Math.abs(r.right - (ir.left + rr * ir.width)) < 1.5 && Math.abs(r.bottom - (ir.top + b * ir.height)) < 1.5,
      `cover ${i + 1} sits on its label at the picture's own scale`);
  }
  const solid = (el: HTMLElement) => getComputedStyle(el).backgroundColor !== "rgba(0, 0, 0, 0)";
  check(covers().every(solid), "every cover hides what is under it before the answer");
  check(Math.abs(ir.width / ir.height - WIDTH / HEIGHT) < 0.02, "the picture keeps its aspect ratio inside the cover frame");

  buttons()[1].click(); await frame();
  check(buttons()[1].getAttribute("aria-pressed") === "true" && !solid(buttons()[1]), "clicking B opens B");
  check(solid(buttons()[0]) && solid(buttons()[2]), "A and C stay covered");
  check(document.activeElement !== buttons()[1], "focus leaves the cover after the click");
  buttons()[1].click(); await frame();
  check(buttons()[1].getAttribute("aria-pressed") === "false" && solid(buttons()[1]), "clicking B again covers it");
  check(covers().filter(c => c.tagName !== "BUTTON").length === 1, "the note cover without a letter cannot be pressed");
  check(reveals === 0, "opening a label does not reveal the answer");

  buttons()[0].click(); await frame();
  document.querySelector<HTMLButtonElement>(".quiz-submit")!.click(); await frame(); await frame();
  check(reveals === 1 && document.querySelector(".mq-card.is-answered"), "the answer opens");
  check(buttons().length === 3 && buttons().every(b => !solid(b) && b.disabled), "on the answer side every lettered cover is open");
  check(covers().filter(c => c.tagName !== "BUTTON").length === 0, "the note cover is gone on the answer side");
  const after = img().getBoundingClientRect();
  check(after.height >= Math.min(innerHeight * 0.4, ir.height) - 1, `the picture stays large enough to read its labels on the answer side (${Math.round(after.height)}px)`);
  results.push("ALL PASS"); out();
} catch (error) {
  if (error) { results.push(`FAIL ${(error as Error).message}`); out(); }
}
