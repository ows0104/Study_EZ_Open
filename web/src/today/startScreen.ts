import { readPreference, usePreference } from "../preferences";

/**
 * 시작 화면(2026-12-06-today-home): 사이트 주소(`/`)로 들어오면 열리는 화면.
 * 기본은 「오늘」(사용자 2026-12-06 「모두 오늘로」), 캘린더로 시작하던 사람은 한 번 고르면 이 기기에 남는다.
 */
export type StartScreen = "today" | "calendar";

export const TODAY_PATH = "/today";
export const CALENDAR_PATH = "/calendar";

const KEY = "studyez-start-screen";
const SCREENS = ["today", "calendar"] as const;

export const readStartScreen = () => readPreference<StartScreen>(KEY, "today", SCREENS);
export const useStartScreen = () => usePreference<StartScreen>(KEY, "today", SCREENS);
export const startPath = (screen: StartScreen) => (screen === "calendar" ? CALENDAR_PATH : TODAY_PATH);

/**
 * `/`가 갈 곳. 날짜·열린 강의가 붙은 옛 캘린더 주소(`/?date=…&event=…`)는 설정과 상관없이 캘린더를 연다.
 */
export function rootTarget(search: string, screen: StartScreen): string {
  const params = new URLSearchParams(search);
  if (params.has("date") || params.has("event")) return `${CALENDAR_PATH}${search}`;
  return startPath(screen);
}
