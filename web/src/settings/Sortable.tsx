import { useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { toCssPx } from "../uiScale";

/**
 * 손잡이(가로줄 셋)를 잡아 끌어 순서를 바꾸는 목록(2026-12-08-settings-hub, 사용자 「왼쪽에 가로줄 세 개로 된 이동 핸들」).
 * 끄는 동안 다른 줄이 비켜서고, 놓으면 그 자리에 들어간다. 손잡이에 초점이 있으면 위·아래 화살표 키로도 한 칸씩 옮긴다.
 * 줄(묶음이면 묶음 통째)은 서로 붙어 있어야 한다 — 비켜서는 거리가 끄는 줄의 높이다.
 */
type Drag<T> = { id: T; from: number; to: number; dy: number; size: number };
export type HandleProps = {
  "aria-label": string;
  onPointerDown: (event: PointerEvent<HTMLElement>) => void;
  onPointerMove: (event: PointerEvent<HTMLElement>) => void;
  onPointerUp: () => void;
  onPointerCancel: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
};

export function useSortable<T extends string>(ids: readonly T[], commit: (next: T[]) => void) {
  const nodes = useRef(new Map<T, HTMLElement>());
  const boxes = useRef<{ y: number; rects: DOMRect[] }>({ y: 0, rects: [] });
  const [drag, setDrag] = useState<Drag<T> | null>(null);

  const place = (from: number, to: number) => {
    const next = ids.filter((_, i) => i !== from);
    next.splice(to, 0, ids[from]);
    commit(next);
  };

  const itemRef = (id: T) => (node: HTMLElement | null) => {
    if (node) nodes.current.set(id, node); else nodes.current.delete(id);
  };

  const itemStyle = (id: T): CSSProperties | undefined => {
    if (!drag) return undefined;
    const i = ids.indexOf(id);
    if (id === drag.id) return { transform: `translateY(${toCssPx(drag.dy)}px)`, position: "relative", zIndex: 2 };
    let shift = 0;
    if (drag.from < drag.to && i > drag.from && i <= drag.to) shift = -drag.size;
    if (drag.to < drag.from && i >= drag.to && i < drag.from) shift = drag.size;
    return { transform: `translateY(${toCssPx(shift)}px)`, transition: "transform 0.15s ease" };
  };

  const handle = (id: T, name: string): HandleProps => ({
    "aria-label": `${name} 옮기기`,
    onPointerDown(event: PointerEvent<HTMLElement>) {
      if (event.button !== 0 || ids.length < 2) return;
      event.preventDefault();
      event.currentTarget.setPointerCapture(event.pointerId);
      const rects = ids.map(other => nodes.current.get(other)?.getBoundingClientRect() ?? new DOMRect());
      const from = ids.indexOf(id);
      boxes.current = { y: event.clientY, rects };
      setDrag({ id, from, to: from, dy: 0, size: rects[from].height });
    },
    onPointerMove(event: PointerEvent<HTMLElement>) {
      if (!drag || drag.id !== id) return;
      const { y, rects } = boxes.current;
      const dy = event.clientY - y;
      const own = rects[drag.from];
      const center = own.top + own.height / 2 + dy;
      const to = rects.filter((rect, i) => i !== drag.from && center > rect.top + rect.height / 2).length;
      setDrag({ ...drag, dy, to });
    },
    onPointerUp() {
      if (!drag || drag.id !== id) return;
      if (drag.to !== drag.from) place(drag.from, drag.to);
      setDrag(null);
    },
    onPointerCancel() { setDrag(null); },
    onKeyDown(event: KeyboardEvent<HTMLElement>) {
      const from = ids.indexOf(id);
      const to = event.key === "ArrowUp" ? from - 1 : event.key === "ArrowDown" ? from + 1 : -1;
      if (to < 0 || to >= ids.length) return;
      event.preventDefault();
      place(from, to);
      requestAnimationFrame(() => nodes.current.get(id)?.querySelector<HTMLElement>(".set-grip")?.focus());
    },
  });

  return { dragging: drag?.id ?? null, itemRef, itemStyle, handle };
}

export function Grip(props: HandleProps) {
  return <button type="button" className="set-grip" {...props}>
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
      <path d="M3 4.5h10M3 8h10M3 11.5h10" />
    </svg>
  </button>;
}

/** 고정 단추: 빈 핀 = 풀림, 채운 핀 = 고정. */
export function PinButton({ name, pinned, onChange }: { name: string; pinned: boolean; onChange: (pinned: boolean) => void }) {
  return <button type="button" className={`set-pin${pinned ? " is-on" : ""}`} aria-pressed={pinned} aria-label={`${name} 고정`}
    title={pinned ? "고정됨" : "고정"} onClick={() => onChange(!pinned)}>
    <svg viewBox="0 0 24 24" fill={pinned ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 17v5" />
      <path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1z" />
    </svg>
  </button>;
}
