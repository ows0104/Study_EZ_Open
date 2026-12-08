import { useCallback, useSyncExternalStore } from "react";
import { readFlagPreference, savePreference, subscribePreferences } from "../preferences";
import { planHash } from "./plan";

/**
 * 「오늘」에서 뺀 계획(2026-12-08-today-planner). 다시 넣을 때까지 계속 빠져 있다(사용자 2026-12-08).
 * 계정 설정에 줄마다 키 하나(`studyez-today-off.<이름>` = 1/0)로 둔다 — 계정 설정 값은 짧은 글자만 받아 목록을 한 값에 못 담는다.
 * 지금 화면에 뜰 수 있는 줄만 물으므로 목록을 따로 들 필요가 없다.
 */
const keyOf = (id: string) => `studyez-today-off.${planHash(id)}`;

let version = 0;
const subscribe = (listener: () => void) => subscribePreferences(() => { version += 1; listener(); });

export function useRemovedPlans() {
  useSyncExternalStore(subscribe, () => version);
  const isRemoved = useCallback((id: string) => readFlagPreference(keyOf(id)), []);
  const setRemoved = useCallback((id: string, removed: boolean) => savePreference(keyOf(id), removed ? "1" : "0"), []);
  return { isRemoved, setRemoved };
}
