import { useSyncExternalStore } from "react";

/**
 * 좌측 메뉴에 고정할 메뉴와 순서(2026-12-08-settings-hub). 설정에서 고르고 이 기기에 남는다.
 * 묶음(학습·커뮤니티) 안에서만 순서를 바꾼다. 이용방법·문의하기·관리·설정은 늘 아래에 있다.
 * 저장값에 없는 새 메뉴는 기본 자리에 고정된 채로 붙는다.
 */
export type MenuId = "today" | "calendar" | "study" | "wrong-notes" | "notes" | "notices";
export type MenuGroup = "study" | "community";

export const MENU_GROUPS: { id: MenuGroup; label: string; items: MenuId[] }[] = [
  { id: "study", label: "학습", items: ["today", "calendar", "study", "wrong-notes", "notes"] },
  { id: "community", label: "커뮤니티", items: ["notices"] },
];
export const MENU_LABEL: Record<MenuId, string> = {
  today: "오늘", calendar: "캘린더", study: "강의 목록", "wrong-notes": "오답노트", notes: "자유 노트", notices: "공지사항",
};
const ALL = new Set<string>(MENU_GROUPS.flatMap(group => group.items));

export type MenuPrefs = { order: MenuId[]; hidden: MenuId[] };

const KEY = "studyez-sidebar-menu";
const EVENT = "studyez-sidebar-menu";

function clean(value: unknown): MenuPrefs {
  const raw = value && typeof value === "object" ? (value as Partial<Record<keyof MenuPrefs, unknown>>) : {};
  const list = (v: unknown) => (Array.isArray(v) ? v.filter((id): id is MenuId => typeof id === "string" && ALL.has(id)) : []);
  return { order: [...new Set(list(raw.order))], hidden: [...new Set(list(raw.hidden))] };
}

let cache: { raw: string | null; value: MenuPrefs } | null = null;
function read(): MenuPrefs {
  let raw: string | null = null;
  try { raw = localStorage.getItem(KEY); } catch { /* 기본값 */ }
  if (cache && cache.raw === raw) return cache.value;
  let parsed: unknown = null;
  try { parsed = raw ? JSON.parse(raw) : null; } catch { parsed = null; }
  cache = { raw, value: clean(parsed) };
  return cache.value;
}

export function saveMenuPrefs(next: MenuPrefs) {
  try { localStorage.setItem(KEY, JSON.stringify(clean(next))); } catch { /* 이번 화면에서는 기본값 */ }
  window.dispatchEvent(new Event(EVENT));
}

export function useMenuPrefs(): MenuPrefs {
  return useSyncExternalStore(
    listener => {
      window.addEventListener(EVENT, listener);
      window.addEventListener("storage", listener);
      return () => { window.removeEventListener(EVENT, listener); window.removeEventListener("storage", listener); };
    },
    read,
  );
}

/** 이 묶음의 메뉴를 저장한 순서로(없는 것은 기본 자리에). */
export function orderedGroup(prefs: MenuPrefs, group: MenuGroup): MenuId[] {
  const items = MENU_GROUPS.find(g => g.id === group)?.items ?? [];
  const saved = prefs.order.filter(id => items.includes(id));
  const out = [...saved];
  items.forEach((id, i) => {
    if (out.includes(id)) return;
    // 기본 순서에서 바로 앞 메뉴 뒤에 끼운다.
    const before = items.slice(0, i).reverse().find(prev => out.includes(prev));
    out.splice(before ? out.indexOf(before) + 1 : 0, 0, id);
  });
  return out;
}

export function moveMenu(prefs: MenuPrefs, group: MenuGroup, id: MenuId, to: number): MenuPrefs {
  const list = orderedGroup(prefs, group).filter(other => other !== id);
  list.splice(Math.max(0, Math.min(to, list.length)), 0, id);
  const others = MENU_GROUPS.filter(g => g.id !== group).flatMap(g => orderedGroup(prefs, g.id));
  return { order: [...others, ...list], hidden: prefs.hidden };
}

export function pinMenu(prefs: MenuPrefs, id: MenuId, pinned: boolean): MenuPrefs {
  const hidden = prefs.hidden.filter(other => other !== id);
  return { order: prefs.order, hidden: pinned ? hidden : [...hidden, id] };
}
