import { useSyncExternalStore } from "react";

/**
 * 강의 패널(캘린더·강의 목록에서 여는 오른쪽 패널) 칸 순서(2026-12-08-settings-hub, 사용자 「캘린더/강의 목록 페이지의
 * 사이드 패널 순서도 설정에서 바꿀 수 있게」). 설정에서 고르고 이 기기에 남는다.
 *
 * 번호는 CSS가 화면 순서대로 센다. 「수업」 구분선은 예습 두 칸 가운데 뒤에 오는 칸 바로 다음에 선다.
 * 예습 퀴즈는 예습 대화 바로 뒤일 때만, 복습 대화는 복습 퀴즈 바로 뒤일 때만 앞 칸과 한 번호를 쓴다.
 */
export type PanelBlock = "talk" | "prequiz" | "jokbo" | "review" | "reviewTalk" | "stats";

export const PANEL_DEFAULT: PanelBlock[] = ["talk", "prequiz", "jokbo", "review", "reviewTalk", "stats"];
export const PANEL_LABEL: Record<PanelBlock, string> = {
  talk: "예습 대화", prequiz: "예습 퀴즈", jokbo: "족보", review: "복습 퀴즈", reviewTalk: "복습 대화", stats: "학습률",
};

const KEY = "studyez-panel-order";
const EVENT = "studyez-panel-order";
const ALL = new Set<string>(PANEL_DEFAULT);

/** 저장값을 정리한다: 모르는 이름·겹친 이름은 버리고, 빠진 칸은 기본 순서에서 바로 앞 칸 뒤에 끼운다. */
export function cleanPanelOrder(value: unknown): PanelBlock[] {
  const saved = Array.isArray(value) ? [...new Set(value.filter((id): id is PanelBlock => typeof id === "string" && ALL.has(id)))] : [];
  const out = [...saved];
  PANEL_DEFAULT.forEach((id, i) => {
    if (out.includes(id)) return;
    const before = PANEL_DEFAULT.slice(0, i).reverse().find(prev => out.includes(prev));
    out.splice(before ? out.indexOf(before) + 1 : 0, 0, id);
  });
  return out;
}

let cache: { raw: string | null; value: PanelBlock[] } | null = null;
function read(): PanelBlock[] {
  let raw: string | null = null;
  try { raw = localStorage.getItem(KEY); } catch { /* 기본 순서 */ }
  if (cache && cache.raw === raw) return cache.value;
  let parsed: unknown = null;
  try { parsed = raw ? JSON.parse(raw) : null; } catch { parsed = null; }
  cache = { raw, value: cleanPanelOrder(parsed) };
  return cache.value;
}

export function savePanelOrder(next: PanelBlock[]) {
  try { localStorage.setItem(KEY, JSON.stringify(cleanPanelOrder(next))); } catch { /* 이번 화면에서는 기본 순서 */ }
  window.dispatchEvent(new Event(EVENT));
}

export function movePanelBlock(order: PanelBlock[], id: PanelBlock, to: number): PanelBlock[] {
  const list = order.filter(other => other !== id);
  list.splice(Math.max(0, Math.min(to, list.length)), 0, id);
  return list;
}

export function usePanelOrder(): PanelBlock[] {
  return useSyncExternalStore(
    listener => {
      window.addEventListener(EVENT, listener);
      window.addEventListener("storage", listener);
      return () => { window.removeEventListener(EVENT, listener); window.removeEventListener("storage", listener); };
    },
    read,
  );
}
