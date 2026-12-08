import { readOrder, resetOrder, savePin, saveOrder, useOrder, type OrderSpec, type OrderState } from "../settings/orderPrefs";

/**
 * 좌측 메뉴에 고정할 메뉴와 순서(2026-12-08-settings-hub). 설정에서 고른다.
 * 묶음(학습·커뮤니티) 안에서만 순서를 바꾼다. 이용방법·문의하기·관리·설정은 늘 아래에 있다.
 * 저장은 settings/orderPrefs.ts — 메뉴마다 자리·고정 키 하나씩.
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

export const MENU_SPEC: OrderSpec<MenuId> = {
  prefix: "studyez-menu",
  items: MENU_GROUPS.flatMap(group => group.items).map(id => ({ id, pinned: true })),
};

export type MenuPrefs = OrderState<MenuId>;
export const useMenuPrefs = () => useOrder(MENU_SPEC);
export const readMenuPrefs = () => readOrder(MENU_SPEC);
export const pinMenu = (id: MenuId, pinned: boolean) => savePin(MENU_SPEC, id, pinned);
export const resetMenuPrefs = () => resetOrder(MENU_SPEC);

/** 이 묶음의 메뉴를 고른 순서로. */
export function orderedGroup(prefs: MenuPrefs, group: MenuGroup): MenuId[] {
  const items = MENU_GROUPS.find(g => g.id === group)?.items ?? [];
  return prefs.order.filter(id => items.includes(id));
}

/** 한 묶음의 새 순서를 저장한다. 다른 묶음 자리는 그대로. */
export function saveGroupOrder(prefs: MenuPrefs, group: MenuGroup, next: MenuId[]) {
  saveOrder(MENU_SPEC, placeWithin(prefs.order, orderedGroup(prefs, group), next));
}

/** 전체 순서에서 한 묶음이 차지한 자리들에 새 순서를 차례로 넣는다. */
export function placeWithin<T>(all: readonly T[], members: readonly T[], next: readonly T[]): T[] {
  const queue = [...next];
  return all.map(id => (members.includes(id) ? queue.shift()! : id));
}
