import { useCallback, useMemo, useRef, useState } from "react";
import { ariaKeys } from "../shortcuts/catalog";
import { Keys } from "../shortcuts/ShortcutDialog";
import { api } from "../api";
import type { JokboItem, JokboItemNote } from "../types/jokbo";

/**
 * 족보 문항의 「내 메모」와 별표(docs/changes/2026-12-03-jokbo-memo-star, 사용자 「사실상 복습퀴즈랑 똑같이… `를 누르면 별표」).
 *
 * 메모는 복습 퀴즈의 뒷면 메모 상자(`MemoBox`)를 그대로 쓴다 — 답을 본 뒤에만 보이고 나만 본다.
 * 별표는 오답노트 표시(모르겠음·주의)와 별개다. ` 또는 ~(숫자 1 왼쪽 키)로 켜고 끄며, 별표 문항만 모아 풀 수 있다.
 * 열쇠는 화면의 문항 ID(모아풀기는 `<칸>~<ID>`)이고, 서버에는 `split`으로 원래 칸·ID로 보낸다.
 */
export type ItemNotes = {
  stars: Record<string, boolean>;
  memos: Record<string, string>;
  toggleStar: (key: string) => void;
  /** `MemoBox`가 PUT하는 주소. */
  memoPath: (key: string) => string;
  setMemo: (key: string, memo: string) => void;
  /** 서버에서 읽은 줄을 싣는다. 그 사이 이 화면에서 바꾼 값은 그대로 둔다. */
  load: (notes: JokboItemNote[], keyOf: (note: JokboItemNote) => string) => void;
};

function itemPath(eventId: string, itemId: string) {
  return `/api/jokbo/events/${encodeURIComponent(eventId)}/items/${encodeURIComponent(itemId)}`;
}

export function putStar(eventId: string, itemId: string, starred: boolean) {
  return api<JokboItemNote>(`${itemPath(eventId, itemId)}/star`, { method: "PUT", body: JSON.stringify({ starred }) });
}

export const memoPathOf = (eventId: string, itemId: string) => `${itemPath(eventId, itemId)}/memo`;

/** 합친 문제는 다른 해 사본의 ID로 별표·메모가 붙어 있을 수 있다. */
export function noteKeys(item: JokboItem): string[] {
  return [item.id, ...(item.mergedFrom ?? []).map(m => m.id)];
}

export function useItemNotes(split: (key: string) => { eventId: string; itemId: string }): ItemNotes {
  const [stars, setStars] = useState<Record<string, boolean>>({});
  const [memos, setMemos] = useState<Record<string, string>>({});
  const starsRef = useRef(stars);
  starsRef.current = stars;
  // 같은 문항의 별표 쓰기는 누른 순서대로 간다(빠르게 두 번 누르면 마지막 것이 남게).
  const queue = useRef<Record<string, Promise<unknown>>>({});

  const toggleStar = useCallback((key: string) => {
    const next = !starsRef.current[key];
    starsRef.current = { ...starsRef.current, [key]: next };
    setStars(starsRef.current);
    const { eventId, itemId } = split(key);
    queue.current[key] = (queue.current[key] ?? Promise.resolve())
      .then(() => putStar(eventId, itemId, next))
      .catch(() => { /* 실패는 풀이를 막지 않는다. 다음 불러오기에서 서버 값으로 */ });
  }, [split]);

  const memoPath = useCallback((key: string) => {
    const { eventId, itemId } = split(key);
    return memoPathOf(eventId, itemId);
  }, [split]);

  const setMemo = useCallback((key: string, memo: string) => setMemos(prev => ({ ...prev, [key]: memo })), []);

  const load = useCallback((notes: JokboItemNote[], keyOf: (note: JokboItemNote) => string) => {
    if (!Array.isArray(notes)) return; // 모양이 다른 응답은 없는 것으로 본다(화면을 깨지 않는다)
    const gotStars = Object.fromEntries(notes.map(n => [keyOf(n), Boolean(n.starred)]));
    const gotMemos = Object.fromEntries(notes.map(n => [keyOf(n), n.memo ?? ""]));
    setStars(prev => {
      starsRef.current = { ...gotStars, ...prev };
      return starsRef.current;
    });
    setMemos(prev => ({ ...gotMemos, ...prev }));
  }, []);

  return useMemo(() => ({ stars, memos, toggleStar, memoPath, setMemo, load }), [stars, memos, toggleStar, memoPath, setMemo, load]);
}

/** 별표 단추. 오답노트는 카드 머리줄에, 족보 풀이는 아래 독의 다음(답 보기) 단추 왼쪽에 둔다. */
/** `keys`: 풀이 화면에서 이 버튼을 부르는 단축키(기본 `, 2026-12-08 사용자 「별표 단축키 일괄적으로 `로」(12-03의 Q에서) — 사용자가 바꿀 수 있다, shortcuts/catalog.ts `jokbo.star`). */
export function StarButton({ on, onToggle, keys, className }: { on: boolean; onToggle: () => void; keys?: readonly string[]; className?: string }) {
  return (
    <button type="button" className={`jokbo-star${on ? " is-on" : ""}${className ? ` ${className}` : ""}`} aria-pressed={on} aria-keyshortcuts={ariaKeys(keys)}
      title={on ? "별표 떼기" : "별표"} onClick={onToggle}>
      <span aria-hidden="true">{on ? "★" : "☆"}</span><span className="jokbo-star-label">별표</span><Keys keys={keys} />
    </button>
  );
}
