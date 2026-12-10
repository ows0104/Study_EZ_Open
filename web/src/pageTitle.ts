import { useEffect, useRef } from "react";
import { matchPath } from "react-router-dom";
import { MENU_LABEL } from "./shell/menuPrefs";

/**
 * 브라우저 탭 제목은 여기서만 정한다(2026-12-10-tab-title).
 *
 * 전에는 화면마다 `document.title`을 직접 썼다. 제목을 쓰지 않는 화면(캘린더·자유 노트 등)으로 가면
 * 앞 화면의 제목이 그대로 남았고, 떠날 때 「들어올 때의 제목」으로 되돌리던 화면은 그 남은 제목을 다시 살렸다.
 *
 * - 주소로 이름이 정해지는 화면은 아래 `SCREENS`에서 찾는다. 앱 셸이 주소가 바뀔 때마다 맞춘다.
 * - 받아 온 뒤에야 아는 이름(강의명 등)과 위에 뜨는 창(설정)은 `usePageTitle`로 그 위에 얹는다.
 *   얹은 화면이 사라지면 그 아래 이름으로 돌아간다.
 */
const SITE = "Study_EZ";

const SCREENS: [pattern: string, name: string][] = [
  ["/today", MENU_LABEL.today],
  ["/calendar", MENU_LABEL.calendar],
  ["/study", MENU_LABEL.study],
  ["/wrong-notes", MENU_LABEL["wrong-notes"]],
  ["/notes", MENU_LABEL.notes],
  ["/notices", MENU_LABEL.notices],
  ["/guide", "이용방법"],
  ["/admin/*", "관리"],
  ["/privacy", "개인정보처리방침"],
  ["/jokbo/:eventId", "족보"],
  ["/mainquiz/:subject/:runId", "복습 퀴즈"],
  ["/bank/:subject/:runId", "복습 퀴즈"],
  ["/bank/:subject/:runId/roots", "복습 퀴즈"],
  ["/bank/:subject/:runId/roots/questions", "전체 문항"],
  ["/bank/:subject/:runId/all", "전체 문제"],
];

/** 이 주소의 화면 이름. 정해진 이름이 없으면 null. */
export function screenName(pathname: string): string | null {
  return SCREENS.find(([pattern]) => matchPath(pattern, pathname))?.[1] ?? null;
}

type Layer = { name: string | null };
/** 화면이 얹은 이름. 뒤에 있을수록 나중에 선 화면이다. */
const layers: Layer[] = [];
let screen: string | null = null;

function show() {
  if (typeof document === "undefined") return;
  let name = screen;
  for (const layer of layers) if (layer.name) name = layer.name;
  document.title = name ? `${name} · ${SITE}` : SITE;
}

/** 주소가 정하는 이름을 맞춘다. 로그인 전처럼 화면이 없으면 null. */
export function setScreenPath(pathname: string | null) {
  screen = pathname ? screenName(pathname) : null;
  show();
}

/** 이름 한 층을 얹는다. 돌려준 `set`으로 이름을 바꾸고 `remove`로 걷는다. */
export function addTitleLayer() {
  const layer: Layer = { name: null };
  layers.push(layer);
  return {
    set(name: string | null | undefined) { layer.name = name || null; show(); },
    remove() { layers.splice(layers.indexOf(layer), 1); show(); },
  };
}

/** 앱 셸이 쓴다: 보이는 화면의 주소로 탭 제목을 맞춘다. */
export function useScreenTitle(pathname: string | null) {
  useEffect(() => { setScreenPath(pathname); }, [pathname]);
}

/** 이 화면이 떠 있는 동안 탭 제목을 `name · Study_EZ`로 둔다. 이름이 아직 없으면 주소가 정한 이름이 보인다. */
export function usePageTitle(name: string | null | undefined) {
  const layer = useRef<ReturnType<typeof addTitleLayer> | null>(null);
  useEffect(() => {
    const added = addTitleLayer();
    layer.current = added;
    return () => { added.remove(); layer.current = null; };
  }, []);
  useEffect(() => { layer.current?.set(name); }, [name]);
}
