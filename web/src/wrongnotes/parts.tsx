import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { useFlagPreference } from "../preferences";
import { Toggle } from "../Toggle";

/**
 * 오답노트 두 탭(족보·퀴즈)이 같이 쓰는 조각(docs/changes/2026-12-08-wrong-notes-redesign).
 * 출처 스위치, 강의 체크 드롭다운, 조작 줄의 칩, 접히는 강의 묶음, 카드 오른쪽 위 X와 처음 한 번의 알림.
 */
export type Source = "jokbo" | "quiz";
export const SOURCES: readonly Source[] = ["jokbo", "quiz"];
const SOURCE_LABEL: Record<Source, string> = { jokbo: "족보", quiz: "퀴즈" };

const Chevron = () => (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4" /></svg>
);

/** 족보 | 퀴즈. 두 칸은 같은 폭·같은 크기이고 고르지 않은 쪽도 이름과 수가 그대로 보인다. */
export function SourceSwitch({ source, counts, onChange }: {
  source: Source; counts: Record<Source, number | null>; onChange: (next: Source) => void;
}) {
  return (
    <div className="wn-source" role="radiogroup" aria-label="출처">
      {SOURCES.map(s => (
        <button key={s} type="button" role="radio" aria-checked={source === s} onClick={() => onChange(s)}>
          {SOURCE_LABEL[s]}<b>{counts[s] ?? "…"}</b>
        </button>
      ))}
    </div>
  );
}

export type PickLecture = { id: string; label: string; count: number };

/** 강의 체크 드롭다운. `off`에 든 강의가 꺼진 것이다(처음은 전부 켜짐). */
export function LecturePicker({ lectures, off, onChange }: {
  lectures: PickLecture[]; off: ReadonlySet<string>; onChange: (next: Set<string>) => void;
}) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (ev: MouseEvent) => { if (!wrap.current?.contains(ev.target as Node)) setOpen(false); };
    const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  const on = lectures.filter(l => !off.has(l.id));
  const total = lectures.reduce((n, l) => n + l.count, 0);
  const shown = on.reduce((n, l) => n + l.count, 0);
  const all = on.length === lectures.length;
  const label = all ? "전체 강의" : on.length === 1 ? on[0].label : `강의 ${on.length}개`;
  const toggle = (id: string) => {
    const next = new Set(off);
    if (next.has(id)) next.delete(id); else next.add(id);
    onChange(next);
  };
  return (
    <div className="wn-pick-wrap" ref={wrap}>
      <button type="button" className={`wn-pick${all ? "" : " is-set"}`} aria-haspopup="true" aria-expanded={open} onClick={() => setOpen(v => !v)}>
        <span>{label}</span><b>{shown}</b><Chevron />
      </button>
      {open ? (
        <div className="wn-menu" role="group" aria-label="강의">
          <button type="button" role="checkbox" aria-checked={all ? true : on.length ? "mixed" : false} className="is-all"
            onClick={() => onChange(all ? new Set(lectures.map(l => l.id)) : new Set())}>
            <i aria-hidden="true" /><span>전체 강의</span><b>{total}</b>
          </button>
          <hr />
          {lectures.map(l => (
            <button key={l.id} type="button" role="checkbox" aria-checked={!off.has(l.id)} onClick={() => toggle(l.id)}>
              <i aria-hidden="true" /><span>{l.label}</span><b>{l.count}</b>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/** 「별표만」은 계정에 남는 스위치다(족보·퀴즈 탭과 족보 오답 풀기 시작 화면이 같은 값). */
export const STAR_ONLY = "studyez:wrongnote-star-only";

/** 조작 줄의 「별표만 N」. 스위치는 공용 `<Toggle>` 하나다(web/CLAUDE.md, 2026-12-08). */
export function StarOnlyToggle({ on, count, onChange }: { on: boolean; count: number; onChange: (next: boolean) => void }) {
  return <Toggle checked={on} onChange={onChange} className="wn-toggle">별표만<b>{count}</b></Toggle>;
}

/** 스위치가 아니라 한 번의 행동이다: 모든 카드를 열거나 닫는다(다음에 들어오면 다시 가려져 있다). */
export function ShowAllButton({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return <button type="button" className="wn-all" onClick={onToggle}>{on ? "전체 정답 가리기" : "전체 정답 보기"}</button>;
}

/** 제목 줄 오른쪽의 「퀴즈로 풀기 N」. 지금 걸러 보이는(빼지 않은) 오답을 진입 화면으로 넘긴다. */
export function SolveLink({ to, count }: { to: string; count: number }) {
  if (!count) return <button type="button" className="mq-start-button wn-solve" disabled>퀴즈로 풀기<span className="mq-card-count">0</span></button>;
  return <Link className="mq-start-button wn-solve" to={to}>퀴즈로 풀기<span className="mq-card-count">{count}</span></Link>;
}

/** 강의 묶음. 머리를 누르면 접힌다. */
export function Group({ label, count, children }: { label: string; count: number; children: ReactNode }) {
  const [open, setOpen] = useState(true);
  return (
    <section className={`wn-group${open ? "" : " is-shut"}`}>
      <h2 className="wn-group-head">
        <button type="button" aria-expanded={open} onClick={() => setOpen(v => !v)}>
          <Chevron /><span>{label}</span><b>{count}</b>
        </button>
      </h2>
      {open ? <ol className="jokbo-notes-list">{children}</ol> : null}
    </section>
  );
}

/** 카드 머리줄 오른쪽 끝: 뺀 카드에는 「다시 담기」, 아니면 X. */
export function RemoveButton({ removed, onRemove, onRestore }: { removed: boolean; onRemove: () => void; onRestore: () => void }) {
  if (removed) return <button type="button" className="wn-undo" onClick={onRestore}>다시 담기</button>;
  return (
    <button type="button" className="wn-x" aria-label="오답노트에서 제거" title="오답노트에서 제거" onClick={onRemove}>
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8" /></svg>
    </button>
  );
}

const SEEN = "studyez:wrongnote-remove-seen";

/**
 * X를 처음 누를 때만 알림을 띄운다(계정에 기억). 그 뒤로는 바로 뺀다.
 * `ask(run)`: 알림이 필요하면 띄우고 「제거」를 누르면 run, 아니면 바로 run.
 */
export function useRemoveConfirm(): { ask: (run: () => void) => void; dialog: ReactNode } {
  const [seen, setSeen] = useFlagPreference(SEEN);
  const [pending, setPending] = useState<(() => void) | null>(null);
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (pending && !ref.current?.open) ref.current?.showModal(); }, [pending]);
  const ask = (run: () => void) => { if (seen) run(); else setPending(() => run); };
  const close = (go: boolean) => {
    const run = pending;
    setPending(null);
    if (go && run) { setSeen(true); run(); }
  };
  const dialog = pending ? createPortal(
    <dialog ref={ref} className="wn-dialog" aria-labelledby="wn-remove-title" onCancel={ev => { ev.preventDefault(); close(false); }}>
      <h2 id="wn-remove-title">오답노트에서 제거됩니다</h2>
      <div>
        <button type="button" onClick={() => close(false)}>취소</button>
        <button type="button" className="is-go" autoFocus onClick={() => close(true)}>제거</button>
      </div>
    </dialog>, document.body) : null;
  return { ask, dialog };
}

/** 마우스가 올라간 카드의 열쇠. 별표 단축키가 그 카드에 듣는다. */
export function useHovered() {
  const hovered = useRef<string | null>(null);
  const bind = (key: string) => ({
    onMouseEnter: () => { hovered.current = key; },
    onMouseLeave: () => { if (hovered.current === key) hovered.current = null; },
  });
  return { hovered, bind };
}
