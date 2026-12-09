import { resetOrder, saveOrder, savePin, useOrder, type OrderSpec, type OrderState } from "../settings/orderPrefs";

/**
 * 복습 퀴즈 풀이 카드의 칸 순서와 보임(docs/changes/2026-12-09-quiz-memo,
 * 사용자 「"문제"-"정답/해설"-"메모"-"근거 슬라이드" … 이 묶음은 바꾸지 않되 순서를 바꾸고 … 보이는 여부도」).
 *
 * 네 묶음은 그대로 두고 차례만 바꾼다. 답을 보기 전에는 문제만 있으므로 차례는 답을 본 뒤의 카드에 쓰인다.
 * 문제와 정답·해설은 늘 보인다 — 끌 수 있는 것은 메모와 근거 슬라이드뿐이다.
 * 저장은 settings/orderPrefs.ts(계정마다) — 칸마다 자리·보임 키 하나씩(`studyez-solve-rank-memo` …).
 */
export type SolveBlock = "question" | "answer" | "memo" | "slides";

export const SOLVE_LABEL: Record<SolveBlock, string> = { question: "문제", answer: "정답·해설", memo: "메모", slides: "근거 슬라이드" };
/** 끌 수 있는 칸. */
export const SOLVE_OPTIONAL: readonly SolveBlock[] = ["memo", "slides"];

const SOLVE: OrderSpec<SolveBlock> = {
  prefix: "studyez-solve",
  items: [{ id: "question", pinned: true }, { id: "answer", pinned: true }, { id: "memo", pinned: true }, { id: "slides", pinned: true }],
};

export const useSolveOrder = (): OrderState<SolveBlock> => useOrder(SOLVE);
export const saveSolveOrder = (order: SolveBlock[]) => saveOrder(SOLVE, order);
export const showSolveBlock = (id: SolveBlock, shown: boolean) => { if (SOLVE_OPTIONAL.includes(id)) savePin(SOLVE, id, shown); };
export const resetSolveOrder = () => resetOrder(SOLVE);
/** 이 칸을 그리는가. 문제와 정답·해설은 저장값과 상관없이 그린다. */
export const solveShown = (state: OrderState<SolveBlock>, id: SolveBlock) => !SOLVE_OPTIONAL.includes(id) || state.pinned[id];
