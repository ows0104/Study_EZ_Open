import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  actionsOf, addKey, CONTEXT_LABEL, isCurrent, KIND_LABEL, keyLabel, keyToken, PHASE_LABEL, removeKey, resetKeys,
  type Overrides, type Phase, type ShortcutAction, type ShortcutContext,
} from "./catalog";
import { loadShortcuts, saveShortcuts, useShortcuts } from "./store";
import "./shortcuts.css";

/** 버튼 옆의 키 표시. 지정한 키가 없으면 아무것도 그리지 않는다. */
export function Keys({ keys, max = 1 }: { keys: readonly string[] | undefined; max?: number }) {
  if (!keys?.length) return null;
  return <kbd>{keys.slice(0, max).map(keyLabel).join(" / ")}</kbd>;
}

/** 풀이 화면의 「단축키」 버튼과 창. 열려 있는 동안 `onOpen(true)`(타이머를 멈추는 화면이 쓴다). */
export function ShortcutButton({ context, phase, kinds = [], className = "pill-button", disabled, onOpen }: {
  context: ShortcutContext; phase: Phase; kinds?: readonly string[]; className?: string; disabled?: boolean;
  onOpen?: (open: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const change = (next: boolean) => { setOpen(next); onOpen?.(next); };
  return <>
    <button type="button" className={className} disabled={disabled} aria-haspopup="dialog" onClick={() => change(true)}>단축키</button>
    {open ? <ShortcutDialog context={context} phase={phase} kinds={kinds} onClose={() => change(false)} /> : null}
  </>;
}

/**
 * 단축키 지정 창(2026-12-03). 지금 Phase·지금 문제유형의 행동을 먼저 보이고, 「자세히」로 이 상황의 나머지를 편다.
 * 키 칩을 누르면 그 키가 빠지고, 「+ 키」를 누른 뒤 누르는 키가 붙는다. 바꿀 때마다 계정에 저장한다.
 */
export function ShortcutDialog({ context, phase, kinds, onClose }: {
  context: ShortcutContext; phase: Phase; kinds: readonly string[]; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { bindings, overrides, loaded } = useShortcuts();
  const [detail, setDetail] = useState(false);
  const [capturing, setCapturing] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [waited, setWaited] = useState(false);
  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => { void loadShortcuts().finally(() => setWaited(true)); }, []);

  async function save(next: Overrides) {
    setBusy(true); setNote("");
    try { await saveShortcuts(next); }
    catch (cause) { setNote(`저장하지 못했습니다. ${(cause as Error).message}`); }
    finally { setBusy(false); }
  }

  // 키 받기: 창 안의 다른 처리(버튼 누름·Esc로 창 닫기)보다 먼저 받는다. 조합 키만 누른 것은 다음 키를 기다린다.
  useEffect(() => {
    if (!capturing) return;
    function onKey(event: KeyboardEvent) {
      event.preventDefault(); event.stopPropagation();
      if (event.key === "Escape") { setCapturing(""); setNote(""); return; }
      const token = keyToken(event);
      if (!token || event.repeat) return;
      const change = addKey(overrides, capturing, token);
      if (!change.ok) { setNote(change.reason); return; }   // 받는 중은 유지한다 — 다른 키를 바로 누른다.
      setCapturing("");
      void save(change.overrides);
    }
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [capturing, overrides]);

  const all = actionsOf(context);
  const kindNames = KIND_LABEL[context];
  const kindOrder = Object.keys(kindNames);
  const byKind = (list: ShortcutAction[]) => kindOrder
    .map(kind => ({ kind, actions: list.filter(a => a.kind === kind) })).filter(group => group.actions.length);
  const nowKinds = kindOrder.filter(kind => kind !== "common" && kinds.includes(kind));
  const sections: { title: string; actions: ShortcutAction[] }[] = detail ? [
    { title: PHASE_LABEL.front, actions: all.filter(a => a.phases.length === 1 && a.phases[0] === "front") },
    { title: PHASE_LABEL.back, actions: all.filter(a => a.phases.length === 1 && a.phases[0] === "back") },
    { title: `${PHASE_LABEL.front}·${PHASE_LABEL.back} 모두`, actions: all.filter(a => a.phases.length > 1) },
  ] : [{ title: "", actions: all.filter(a => isCurrent(a, phase, kinds)) }];
  const changed = all.some(a => a.id in overrides);
  const locked = busy || !loaded;

  const row = (action: ShortcutAction) => {
    const keys = bindings[action.id] ?? [];
    const taking = capturing === action.id;
    return <li key={action.id} className={`shortcut-row${taking ? " is-taking" : ""}`}>
      <span className="shortcut-label">{action.label}</span>
      <span className="shortcut-keys">
        {keys.map(key => <button key={key} type="button" className="shortcut-key" disabled={locked}
          title="누르면 이 키를 뺍니다" aria-label={`${action.label}: ${keyLabel(key)} 빼기`}
          onClick={() => { setCapturing(""); void save(removeKey(overrides, action.id, key)); }}>
          <kbd>{keyLabel(key)}</kbd><i aria-hidden="true">×</i></button>)}
        {!keys.length && !taking ? <span className="shortcut-none">키 없음</span> : null}
        {taking ? <span className="shortcut-taking" role="status">키를 누르세요 · Esc 취소</span>
          : <button type="button" className="is-quiet shortcut-add" disabled={locked} aria-label={`${action.label}: 키 추가`}
            onClick={() => { setNote(""); setCapturing(action.id); }}>+ 키</button>}
        {action.id in overrides && !taking ? <button type="button" className="is-quiet shortcut-reset" disabled={locked}
          aria-label={`${action.label}: 기본값으로`} onClick={() => void save(resetKeys(overrides, { id: action.id }))}>기본값</button> : null}
      </span>
    </li>;
  };

  return createPortal(<dialog ref={dialog} className="bank-feedback-dialog shortcut-dialog" aria-labelledby="shortcut-title"
    onCancel={event => { event.preventDefault(); if (capturing) setCapturing(""); else onClose(); }}>
    <header><h2 id="shortcut-title">단축키 지정 · {CONTEXT_LABEL[context]}</h2>
      <button type="button" className="is-quiet" aria-label="창 닫기" onClick={onClose}>×</button></header>
    <p className="shortcut-hint">
      {detail ? "이 상황의 모든 행동입니다." : <>지금 화면: <b>{PHASE_LABEL[phase]}</b>{nowKinds.length ? <> · {nowKinds.map(kind => kindNames[kind]).join(" · ")}</> : null}</>}
      {" "}같은 면에서는 한 키를 한 행동에만 쓸 수 있습니다. 바꾸면 내 계정에 바로 저장됩니다.
    </p>
    {!loaded ? <p className="shortcut-note" role="status">{waited
      ? <>단축키 설정을 불러오지 못했습니다. 지금은 바꿀 수 없습니다. <button type="button" className="is-quiet" onClick={() => { setWaited(false); void loadShortcuts().finally(() => setWaited(true)); }}>다시 불러오기</button></>
      : "단축키 설정을 불러오는 중…"}</p> : null}
    {note ? <p className="shortcut-note is-error" role="alert">{note}</p> : null}
    {sections.filter(section => section.actions.length).map(section => <section key={section.title} className="shortcut-section">
      {section.title ? <h3>{section.title}</h3> : null}
      {byKind(section.actions).map(group => <div key={group.kind} className="shortcut-group">
        <h4>{kindNames[group.kind]}</h4>
        <ul>{group.actions.map(row)}</ul>
      </div>)}
    </section>)}
    <footer>
      <button type="button" className="is-quiet" disabled={locked || !changed}
        onClick={() => { if (window.confirm(`${CONTEXT_LABEL[context]} 단축키를 모두 기본값으로 돌릴까요?`)) void save(resetKeys(overrides, { context })); }}>
        {CONTEXT_LABEL[context]} 전체 기본값으로</button>
      <button type="button" aria-expanded={detail} onClick={() => { setCapturing(""); setDetail(!detail); }}>{detail ? "지금 화면 것만" : "자세히"}</button>
      <button type="button" className="shortcut-close" onClick={onClose}>닫기</button>
    </footer>
  </dialog>, document.body);
}
