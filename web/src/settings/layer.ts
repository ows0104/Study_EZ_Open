import { useCallback, useSyncExternalStore } from "react";
import { useLocation, useNavigate, type Location } from "react-router-dom";
import type { ShortcutContext } from "../shortcuts/catalog";

/**
 * 설정 겹층(2026-12-08-settings-hub, 사용자 「어떤 페이지에서 설정을 키더라도… 뒤로가기 버튼을 누르면 원래 화면으로,
 * 원래 상태 그대로」).
 *
 * `/settings`로 갈 때 지금 주소를 방문 기록의 state(`settingsFrom`)에 싣는다. App은 그 주소의 화면을 그대로 둔 채
 * 설정 창을 그 위에 띄우고(2026-12-08-settings-layout-fold), 설정을 닫으면 방문 기록을 한 칸 되돌린다 — 아래 화면이 그대로 남는다.
 */
export const SETTINGS_PATH = "/settings";

/** 설정을 열며 바로 보일 칸. 설정 창은 왼쪽 분류로 나뉜다 — 칸이 든 분류가 열린다(SettingsPage SECTION_TAB). */
export type SettingsSection = "start" | "sidebar" | "shortcuts" | "accent" | "account";
export type SettingsState = {
  settingsFrom?: Location | null;
  settingsSection?: SettingsSection;
  /** 풀이 화면의 「단축키」 버튼이 여는 상황(예습·복습·족보)과 면. */
  settingsShortcut?: { context: ShortcutContext; phase: "front" | "back" };
};

export const settingsState = (location: Location): SettingsState =>
  (location.state && typeof location.state === "object" ? (location.state as SettingsState) : {});

/**
 * 설정으로 가는 이동. 이미 설정이면 같은 기록 자리를 바꾼다 — 뒤로가기가 설정 안을 맴돌지 않게.
 */
export function settingsTarget(location: Location, extra: Omit<SettingsState, "settingsFrom"> = {}) {
  const here = location.pathname === SETTINGS_PATH;
  const from = here ? settingsState(location).settingsFrom ?? null : location;
  return { to: SETTINGS_PATH, options: { state: { settingsFrom: from, ...extra } satisfies SettingsState, replace: here } };
}

/** 설정을 여는 함수. 화면 안의 버튼(풀이 화면 「단축키」 등)이 쓴다. */
export function useOpenSettings() {
  const location = useLocation();
  const navigate = useNavigate();
  return useCallback((extra: Omit<SettingsState, "settingsFrom"> = {}) => {
    const target = settingsTarget(location, extra);
    navigate(target.to, target.options);
  }, [location, navigate]);
}

// ───────────────────────────────────────────── 설정이 떠 있는가

let open = false;
const listeners = new Set<() => void>();

export function setSettingsOpen(next: boolean) {
  if (open === next) return;
  open = next;
  listeners.forEach(listener => listener());
}
export const isSettingsOpen = () => open;
export function useSettingsOpen(): boolean {
  return useSyncExternalStore(
    listener => { listeners.add(listener); return () => { listeners.delete(listener); }; },
    () => open,
  );
}

// 설정이 떠 있는 동안 숨겨 둔 화면(풀이 등)이 window에 단 키 처리를 받지 않게 한다.
// 이 모듈을 읽을 때 붙여 어느 화면보다 먼저 듣는다. 설정 화면 자신의 키(React·window 캡처)는 그 앞에서 처리된다.
if (typeof window !== "undefined") {
  window.addEventListener("keydown", event => { if (open) event.stopImmediatePropagation(); });
}
