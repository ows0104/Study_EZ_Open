/**
 * 문항 지도(docs/changes/2026-12-01-question-map-split). 서버 없이 QuestionMap만 그린다.
 * 배치 규칙: 선행은 왼쪽 열, 겹치는 상자 없음, 혼자 선 문항은 아래 따로, 돌고 도는 선행은 그 줄만 건너뜀.
 * `?data=<json 주소>`를 주면 그 문항으로 그린다(눈으로 볼 때). 없으면 아래 합성 문항이다.
 */
import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import "../src/styles/base.css";
import "../src/bank/main-quiz.css";
import { QuestionMap } from "../src/bank/QuestionMap";
import { layoutQuestionMap, NODE_H, NODE_W } from "../src/bank/questionMapLayout";
import type { RootMapData, RootQuestionMapRow } from "../src/types/rootLearning";

const TIERS = ["Essential", "Core", "Important", "Optional"];
const row = (n: number, prerequisites: number[]): RootQuestionMapRow => ({ questionId: "Q" + n, tier: TIERS[n % 4], format: "basic",
  question: `합성 문항 ${n}의 발문은 무엇을 묻는가?`, answer: `합성 답 ${n}`, figures: n % 7 === 0 ? 1 : 0, page: n, prerequisites: prerequisites.map(p => "Q" + p) });
// 1 → 2,3 → 4(2,3) → 5 ; 6·7은 서로를 선행으로(돌고 돈다) ; 8·9는 혼자 ; 10은 없는 문항을 선행으로.
const synthetic = [row(1, []), row(2, [1]), row(3, [1]), row(4, [2, 3]), row(5, [4]), row(6, [7]), row(7, [6]), row(8, []), row(9, []), row(10, [99, 1])];

const results: string[] = [];
const check = (ok: boolean, name: string) => results.push((ok ? "PASS " : "FAIL ") + name);
const layout = layoutQuestionMap(synthetic);
const box = new Map(layout.boxes.map(b => [b.id, b]));
check(layout.edges.every(e => box.get(e.from)!.x < box.get(e.to)!.x), "선행은 왼쪽 열에 있다");
check(box.get("Q4")!.depth === 2 && box.get("Q5")!.depth === 3 && box.get("Q10")!.depth === 1, "열은 가장 깊은 선행 다음이다");
check(layout.boxes.every(a => layout.boxes.every(b => a === b || a.x + NODE_W <= b.x || b.x + NODE_W <= a.x || a.y + NODE_H <= b.y || b.y + NODE_H <= a.y)), "상자가 겹치지 않는다");
check(layout.aloneCount === 2 && box.get("Q8")!.alone && box.get("Q9")!.alone && box.get("Q8")!.y > box.get("Q5")!.y, "혼자 선 문항은 아래에 따로 모인다");
check(layout.skipped.length === 1 && layout.edges.filter(e => [e.from, e.to].sort().join() === "Q6,Q7").length === 1, "돌고 도는 선행은 한 줄만 건너뛴다");
check(layout.boxes.map(b => b.n).join() === "1,2,3,4,5,6,7,8,9,10" && !layout.edges.some(e => e.from === "Q99"), "번호는 받은 순서, 없는 선행은 버린다");

const source = new URLSearchParams(location.search).get("data");
const load = source ? fetch(source).then(r => r.json() as Promise<RootQuestionMapRow[]>) : Promise.resolve(synthetic);
void load.then(questionMap => {
  const map = { questionMap, conceptMap: true, concepts: [], relations: [], targets: [], scope: { label: "", limitations: [] } } as RootMapData;
  flushSync(() => createRoot(document.getElementById("root")!).render(<QuestionMap map={map} title="합성 강의" onBack={() => {}} onConcept={() => {}} />));
  const nodes = document.querySelectorAll(".mq-qmap-node");
  check(nodes.length === questionMap.length, "문항이 모두 그려진다");
  check(!!document.querySelector(".mq-qmap-concept"), "개념 지도가 있는 판은 전환 버튼이 있다");
  document.getElementById("results")!.textContent = results.join("\n");
  document.title = results.some(r => r.startsWith("FAIL")) ? "FAIL" : "PASS";
});
