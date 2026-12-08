import { readOrder, resetOrder, savePin, saveOrder, useOrder, type OrderSpec, type OrderState } from "../settings/orderPrefs";

/**
 * 강의 패널(캘린더·강의 목록에서 여는 오른쪽 패널) 칸 순서와 고정(2026-12-08-settings-hub).
 *
 * 묶음 차례를 바꾸고, 예습(예습 대화·예습 퀴즈)·복습(복습 퀴즈·복습 대화)은 묶음 안에서만 순서를 바꾼다
 * (사용자 「예습 퀴즈랑 예습 대화는 붙어있긴 해야」). 고정한 칸은 패널 본문에, 고정을 푼 칸은 「더 보기」 안에 선다.
 * 묶음을 풀면 그 안의 칸도 모두 「더 보기」로 간다. 아무 칸도 사라지지는 않는다.
 * 저장은 settings/orderPrefs.ts — 칸마다 자리·고정 키 하나씩.
 */
export type PanelTop = "pre" | "jokbo" | "post" | "stats" | "reads" | "memo" | "cards" | "notes" | "decks" | "tools" | "feedback";
export type PanelChild = "talk" | "prequiz" | "review" | "reviewTalk";
export type PanelLeaf = Exclude<PanelTop, "pre" | "post"> | PanelChild;

export const PANEL_LABEL: Record<PanelTop | PanelChild, string> = {
  pre: "예습", talk: "예습 대화", prequiz: "예습 퀴즈",
  jokbo: "족보",
  post: "복습", review: "복습 퀴즈", reviewTalk: "복습 대화",
  stats: "학습률", reads: "회독", memo: "메모", cards: "카드", notes: "강의록", decks: "덱 다운로드", tools: "예습 대화 도구", feedback: "오류 제보",
};

const PREFIX = "studyez-panel";
export const PANEL_TOP: OrderSpec<PanelTop> = {
  prefix: PREFIX,
  items: [
    { id: "pre", pinned: true }, { id: "jokbo", pinned: true }, { id: "post", pinned: true }, { id: "stats", pinned: true },
    { id: "reads", pinned: false }, { id: "memo", pinned: false }, { id: "cards", pinned: false }, { id: "notes", pinned: false },
    { id: "decks", pinned: false }, { id: "tools", pinned: false }, { id: "feedback", pinned: false },
  ],
};
export const PANEL_CHILDREN: Partial<Record<PanelTop, OrderSpec<PanelChild>>> = {
  pre: { prefix: PREFIX, items: [{ id: "talk", pinned: true }, { id: "prequiz", pinned: true }] },
  post: { prefix: PREFIX, items: [{ id: "review", pinned: true }, { id: "reviewTalk", pinned: true }] },
};
const NO_CHILDREN: OrderSpec<PanelChild> = { prefix: PREFIX, items: [] };

export type PanelPrefs = { top: OrderState<PanelTop>; pre: OrderState<PanelChild>; post: OrderState<PanelChild> };

export function usePanelPrefs(): PanelPrefs {
  return { top: useOrder(PANEL_TOP), pre: useOrder(PANEL_CHILDREN.pre!), post: useOrder(PANEL_CHILDREN.post!) };
}
export function readPanelPrefs(): PanelPrefs {
  return { top: readOrder(PANEL_TOP), pre: readOrder(PANEL_CHILDREN.pre!), post: readOrder(PANEL_CHILDREN.post!) };
}
export const childSpec = (top: PanelTop) => PANEL_CHILDREN[top] ?? NO_CHILDREN;
export const savePanelTop = (order: PanelTop[]) => saveOrder(PANEL_TOP, order);
export const savePanelChildren = (top: PanelTop, order: PanelChild[]) => saveOrder(childSpec(top), order);
export const pinPanelTop = (id: PanelTop, pinned: boolean) => savePin(PANEL_TOP, id, pinned);
export const pinPanelChild = (top: PanelTop, id: PanelChild, pinned: boolean) => savePin(childSpec(top), id, pinned);
export function resetPanelPrefs() {
  resetOrder(PANEL_TOP);
  for (const spec of Object.values(PANEL_CHILDREN)) resetOrder(spec!);
}

/** 패널에 그릴 차례. 줄마다 칸 이름과, 앞 칸과 한 번호를 쓰는지(같은 묶음의 둘째 칸). */
export type PanelRun = { top: PanelTop; leaves: PanelLeaf[] };
export type PanelLayout = { body: PanelRun[]; more: PanelRun[] };

export function panelLayout(prefs: PanelPrefs): PanelLayout {
  const body: PanelRun[] = [];
  const more: PanelRun[] = [];
  for (const top of prefs.top.order) {
    const kids = top === "pre" ? prefs.pre : top === "post" ? prefs.post : null;
    if (!kids) {
      (prefs.top.pinned[top] ? body : more).push({ top, leaves: [top as PanelLeaf] });
      continue;
    }
    const shown = prefs.top.pinned[top] ? kids.order.filter(id => kids.pinned[id]) : [];
    const folded = kids.order.filter(id => !shown.includes(id));
    if (shown.length) body.push({ top, leaves: shown });
    if (folded.length) more.push({ top, leaves: folded });
  }
  return { body, more };
}
