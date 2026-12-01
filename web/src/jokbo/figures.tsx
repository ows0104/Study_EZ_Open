import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import type { JokboDoc } from "../types/jokbo";

/**
 * 족보 그림 주소 갱신(docs/changes/2026-12-01-jokbo-resume, 사용자 「1시간 지나면 사진이 로딩이 안 돼」).
 *
 * 그림은 족보를 열 때 받은 R2 서명 주소(기본 1시간)다. 그림이 안 뜨면 족보 문서를 다시 받아
 * 파일 이름 → 새 주소 표로 덮는다. 갱신 뒤 1분 안의 실패는 다시 받지 않는다(없는 그림에서 돌지 않게).
 */
export type FigureFix = { src: (file: string, url: string) => string; failed: (file: string) => void };

const FigureContext = createContext<FigureFix | null>(null);
export const FigureProvider = FigureContext.Provider;
export const useFigureFix = () => useContext(FigureContext);

export const FIGURE_RETRY_MS = 60_000;

export function figureUrls(docs: JokboDoc[]): Map<string, string> {
  const out = new Map<string, string>();
  for (const doc of docs)
    for (const item of doc.items)
      for (const fig of item.figures ?? []) if (fig.url) out.set(fig.file, fig.url);
  return out;
}

/** `load`: 이 화면이 보여 주는 족보 문서를 새로 받는다. */
export function useFreshFigures(load: () => Promise<JokboDoc[]>): FigureFix {
  const [urls, setUrls] = useState<Map<string, string>>(() => new Map());
  const last = useRef(0);
  const busy = useRef(false);
  const loadRef = useRef(load);
  loadRef.current = load;

  const failed = useCallback((file: string) => {
    void file;
    if (busy.current || Date.now() - last.current < FIGURE_RETRY_MS) return;
    busy.current = true;
    last.current = Date.now();
    loadRef.current()
      .then(docs => setUrls(figureUrls(docs)))
      .catch(() => { /* 다음 실패에서 다시 */ })
      .finally(() => { busy.current = false; last.current = Date.now(); });
  }, []);
  const src = useCallback((file: string, url: string) => urls.get(file) ?? url, [urls]);
  return useMemo(() => ({ src, failed }), [src, failed]);
}
