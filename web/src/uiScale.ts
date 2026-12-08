/* 노트북마다 화면 배율이 달라도 같은 비율로 보이게 화면 전체를 줄인다.
 *
 * 2560×1600·150% 노트북은 화면 가로가 1707 CSS px이고, 2880×1800·200% 노트북은
 * 1440 CSS px이다. 사이드바·강의 패널은 CSS px 고정 폭이라 뒤쪽에서는 화면의 더 큰
 * 몫을 차지했다. 화면(screen) 가로가 REFERENCE보다 좁으면 그 비율로 <html>을 줄여
 * 1707 노트북과 같은 비율로 맞춘다.
 *
 * 창 크기(innerWidth)가 아니라 화면 크기를 보는 이유: Chrome 확대/축소(Ctrl +/-)는
 * innerWidth를 바꾸므로, 그것을 기준으로 하면 사용자가 키운 만큼 도로 줄여 버린다.
 *
 * 줄인 뒤에는 CSS 길이 1px이 화면에서 zoom px이 된다. 그래서
 * - CSS의 100vh·100dvh·100vw는 var(--full-h)·var(--full-dh)·var(--full-w)를 쓴다
 *   (base.css :root). 그대로 두면 화면 끝까지 차지 않는다.
 * - getBoundingClientRect·clientX 값(화면 px)을 style 길이로 넣을 때는 toCssPx로 바꾼다.
 */

/** 이 폭(CSS px)의 화면에서 보이는 비율에 맞춘다. */
const REFERENCE = 1700;
/** 이보다 많이는 줄이지 않는다. 글자가 너무 작아진다. */
const MIN_ZOOM = 0.75;
/** 이보다 좁은 화면(태블릿·휴대폰)은 줄이지 않는다. 좁은 화면 배치가 따로 있다. */
const MIN_SCREEN = 1100;

let zoom = 1;

function pick(): number {
  if (typeof window === "undefined" || typeof screen === "undefined") return 1;
  // Safari의 zoom은 표준 이전 방식이라 좌표·vh 처리가 다르다. 확인한 Chromium·Firefox에만 쓴다.
  const ua = navigator.userAgent;
  const safari = /Safari\//.test(ua) && !/(Chrome|Chromium|CriOS|Edg|Firefox|FxiOS)\//.test(ua);
  if (safari || !CSS.supports("zoom", "1")) return 1;
  if (screen.width < MIN_SCREEN) return 1;
  return Math.max(MIN_ZOOM, Math.min(1, screen.width / REFERENCE));
}

function apply() {
  const next = pick();
  if (next === zoom) return;
  zoom = next;
  const root = document.documentElement.style;
  if (zoom === 1) {
    root.removeProperty("zoom");
    root.removeProperty("--ui-zoom");
  } else {
    const value = zoom.toFixed(4);
    root.setProperty("zoom", value);
    root.setProperty("--ui-zoom", value);
  }
}

/** 화면 배율을 적용하고, 창이 다른 모니터로 옮겨 가면 다시 맞춘다. */
export function startUiScale() {
  apply();
  addEventListener("resize", apply);
}

/** 지금 화면 전체에 걸린 배율. */
export function uiZoom(): number {
  return zoom;
}

/** 화면 px(getBoundingClientRect·clientX)를 style에 넣을 CSS px로 바꾼다. */
export function toCssPx(screenPx: number): number {
  return screenPx / zoom;
}
