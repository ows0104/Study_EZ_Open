import { useSyncExternalStore } from "react";
import { readPreference, savePreference } from "../preferences";

/**
 * 순서와 고정(핀)을 고르는 목록의 저장(2026-12-08-settings-hub). 좌측 메뉴와 강의 패널이 쓴다.
 *
 * 항목마다 두 키: `<prefix>-rank-<id>`(자리 "0"~"29")와 `<prefix>-pin-<id>`("1"/"0").
 * 짧은 글자 값만 쓰는 화면 설정 저장(preferences.ts)에 그대로 실린다 — 그쪽이 계정 저장이 되면 이것도 계정에 남는다.
 * 저장값이 없는 항목은 기본 자리·기본 고정. 자리가 같으면 기본 순서가 먼저다.
 */
export type OrderItem<T extends string> = { id: T; pinned: boolean };
export type OrderSpec<T extends string> = { prefix: string; items: readonly OrderItem<T>[] };

const RANKS = Array.from({ length: 30 }, (_, i) => String(i));
const FLAG = ["1", "0"] as const;
const EVENT = "studyez-order-prefs";

const rankKey = (prefix: string, id: string) => `${prefix}-rank-${id}`;
const pinKey = (prefix: string, id: string) => `${prefix}-pin-${id}`;

export type OrderState<T extends string> = { order: T[]; pinned: Record<T, boolean> };

export function readOrder<T extends string>(spec: OrderSpec<T>): OrderState<T> {
  const ranked = spec.items.map((item, index) => ({
    id: item.id, index,
    rank: Number(readPreference(rankKey(spec.prefix, item.id), String(index), RANKS)),
  }));
  ranked.sort((a, b) => a.rank - b.rank || a.index - b.index);
  const pinned = {} as Record<T, boolean>;
  for (const item of spec.items) pinned[item.id] = readPreference(pinKey(spec.prefix, item.id), item.pinned ? "1" : "0", FLAG) === "1";
  return { order: ranked.map(r => r.id), pinned };
}

export function saveOrder<T extends string>(spec: OrderSpec<T>, order: readonly T[]) {
  order.forEach((id, index) => savePreference(rankKey(spec.prefix, id), String(index)));
  window.dispatchEvent(new Event(EVENT));
}

export function savePin<T extends string>(spec: OrderSpec<T>, id: T, pinned: boolean) {
  savePreference(pinKey(spec.prefix, id), pinned ? "1" : "0");
  window.dispatchEvent(new Event(EVENT));
}

/** 기본 순서·기본 고정으로 되돌린다. */
export function resetOrder<T extends string>(spec: OrderSpec<T>) {
  spec.items.forEach((item, index) => {
    savePreference(rankKey(spec.prefix, item.id), String(index));
    savePreference(pinKey(spec.prefix, item.id), item.pinned ? "1" : "0");
  });
  window.dispatchEvent(new Event(EVENT));
}

const caches = new WeakMap<object, { sig: string; value: unknown }>();
export function useOrder<T extends string>(spec: OrderSpec<T>): OrderState<T> {
  return useSyncExternalStore(
    listener => {
      window.addEventListener(EVENT, listener);
      window.addEventListener("storage", listener);
      return () => { window.removeEventListener(EVENT, listener); window.removeEventListener("storage", listener); };
    },
    () => {
      const next = readOrder(spec);
      const sig = JSON.stringify(next);
      const hit = caches.get(spec);
      if (hit && hit.sig === sig) return hit.value as OrderState<T>;
      caches.set(spec, { sig, value: next });
      return next;
    },
  );
}
