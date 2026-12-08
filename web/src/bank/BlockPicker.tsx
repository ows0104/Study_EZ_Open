import { useState } from "react";
import { Icon } from "../shell/icons";
import "./block-picker.css";

/**
 * 블럭 드롭다운. 강의 목록(StudyOverview)과 오답노트(2026-12-08-wrongnote-block)가 같이 쓴다.
 * 블럭은 `lectureRows`가 정한 `course`(시간표 블럭 이름)이고, 기본 블럭은 `useStudyCourse`가 고른다.
 */
export const OTHER_BLOCK = "기타 강의";

export type Block = { name: string; start: string; end: string };

export const shortDate = (date: string) => date.slice(5).replace("-", ".");

/** 줄마다 붙은 블럭 이름으로 블럭 목록을 세운다. 날짜 순, 「기타 강의」는 맨 뒤. */
export function blocksOf(rows: readonly { course: string; date: string }[]): Block[] {
  const out = new Map<string, Block>();
  for (const l of rows) {
    const b = out.get(l.course);
    if (!b) out.set(l.course, { name: l.course, start: l.date, end: l.date });
    else { if (l.date < b.start) b.start = l.date; if (l.date > b.end) b.end = l.date; }
  }
  return [...out.values()].sort((a, b) => Number(a.name === OTHER_BLOCK) - Number(b.name === OTHER_BLOCK) || a.start.localeCompare(b.start));
}

/** 이번 블럭 다음 블럭(「기타 강의」는 건너뛴다). */
export function nextBlockOf(blocks: Block[], current: string): string {
  const at = blocks.findIndex(b => b.name === current);
  return at >= 0 ? blocks.slice(at + 1).find(b => b.name !== OTHER_BLOCK)?.name ?? "" : "";
}

export function BlockPicker({ blocks, value, current, next, onChange, className }: {
  blocks: Block[]; value: string; current: string; next: string; onChange: (name: string) => void; className?: string;
}) {
  const [open, setOpen] = useState(false);
  const mark = (name: string) => name === current ? <span className="block-now">이번 블럭</span>
    : name === next ? <span className="block-now is-next">다음 블럭</span> : null;
  return <div className={className ? `block-picker ${className}` : "block-picker"}>
    <button type="button" className="pill-button block-picker-button" data-block={value} aria-expanded={open} aria-haspopup="listbox"
      onClick={() => setOpen(old => !old)}>
      <span className="block-picker-label">블럭</span>{value || "—"}{mark(value)}<Icon.chevronDown />
    </button>
    {open ? <>
      <div className="block-scrim" onClick={() => setOpen(false)} />
      <div className="block-menu" role="listbox" aria-label="블럭"
        onKeyDown={e => { if (e.key === "Escape") setOpen(false); }}>
        {blocks.map(b => <button type="button" key={b.name} role="option" aria-selected={b.name === value}
          onClick={() => { onChange(b.name); setOpen(false); }}>
          <span className="block-menu-text"><b>{b.name}{mark(b.name)}</b><small>{shortDate(b.start)} – {shortDate(b.end)}</small></span>
          {b.name === value ? <Icon.check /> : null}
        </button>)}
      </div>
    </> : null}
  </div>;
}
