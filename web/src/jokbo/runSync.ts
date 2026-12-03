import { api } from "../api";
import { flushRuns, setRunRemote } from "./resume";

/**
 * 족보 이어풀기 판을 서버에 둔다(docs/changes/2026-12-02-jokbo-run-sync, 사용자 「폰-웹 연동」).
 * 이 파일을 import하면 `resume.ts`의 저장·지우기·읽기가 `/api/jokbo/run`과 맞춰진다.
 */
const path = (slot: string) => `/api/jokbo/run?slot=${encodeURIComponent(slot)}`;
// 페이지를 떠날 때도 보내지도록 작은 판은 keepalive(브라우저 상한 64KB).
const KEEPALIVE_MAX = 60_000;

setRunRemote({
  get: slot => api<{ run: unknown }>(path(slot)).then(got => got.run),
  put: (slot, run) => {
    const body = JSON.stringify({ run });
    return api(path(slot), { method: "PUT", body, keepalive: body.length < KEEPALIVE_MAX }).then(() => undefined);
  },
  del: slot => api(path(slot), { method: "DELETE", keepalive: true }).then(() => undefined),
});

if (typeof window !== "undefined") {
  window.addEventListener("pagehide", flushRuns);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flushRuns(); });
}
