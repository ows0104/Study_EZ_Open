import { useEffect, useMemo, useState } from "react";
import {
  actionsOf, addKey, CONTEXT_LABEL, KIND_LABEL, keyLabel, keyToken, PHASE_LABEL, removeKey, resetKeys,
  type Overrides, type Phase, type ShortcutAction, type ShortcutContext,
} from "../shortcuts/catalog";
import { loadShortcuts, saveShortcuts, useShortcuts } from "../shortcuts/store";

/**
 * 단축키 설정(2026-12-08-settings-hub, 사용자 「키보드 매핑 페이지처럼 키보드 그림과 함께 각 기능에 할당된 단축키를
 * 눈으로 보고 설정」). 상황(예습·복습·족보)과 면(앞면·뒷면)을 고르면 그 면에서 듣는 키가 자판 위에 행동 이름으로 뜬다.
 *
 * 행동의 「+ 키」를 누른 뒤 실제 키를 누르거나 자판의 키를 누르면 붙는다. 붙은 키 칩을 누르면 빠진다.
 * 규칙·저장은 풀이 화면과 같다(shortcuts/catalog.ts·store.ts): 같은 면의 다른 행동이 쓰는 키는 받지 않고, 바꿀 때마다 계정에 저장한다.
 */

type Cap = { key: string; label?: string; w?: number; off?: boolean; gap?: boolean };
const row = (keys: string, w = 1): Cap[] => [...keys].map(key => ({ key, w }));
const MAIN: Cap[][] = [
  [...row("`1234567890-="), { key: "Backspace", label: "Backspace", w: 2 }],
  [{ key: "Tab", label: "Tab", w: 1.5 }, ...row("QWERTYUIOP[]"), { key: "\\", w: 1.5 }],
  [{ key: "CapsLock", label: "Caps", w: 1.75, off: true }, ...row("ASDFGHJKL;'"), { key: "Enter", label: "Enter", w: 2.25 }],
  [{ key: "Shift", label: "Shift", w: 2.25, off: true }, ...row("ZXCVBNM,./"), { key: "Shift", label: "Shift", w: 2.75, off: true }],
  [{ key: "Ctrl", label: "Ctrl", w: 1.5, off: true }, { key: "Alt", label: "Alt", w: 1.5, off: true }, { key: "Space", label: "Space", w: 9 },
    { key: "Alt", label: "Alt", w: 1.5, off: true }, { key: "Ctrl", label: "Ctrl", w: 1.5, off: true }],
];
const SIDE: Cap[][] = [
  [{ key: "Escape", label: "Esc", off: true }, { key: "Delete", label: "Del" }, { key: "", gap: true }],
  [{ key: "", gap: true }, { key: "", gap: true }, { key: "", gap: true }],
  [{ key: "", gap: true }, { key: "", gap: true }, { key: "", gap: true }],
  [{ key: "", gap: true }, { key: "ArrowUp", label: "↑" }, { key: "", gap: true }],
  [{ key: "ArrowLeft", label: "←" }, { key: "ArrowDown", label: "↓" }, { key: "ArrowRight", label: "→" }],
];

/** `Ctrl+Shift+Z` → { mods: "Ctrl+Shift", base: "Z" }. 기호 `+` 자체도 받는다. */
function split(token: string) {
  const at = token.length > 1 && token.endsWith("+") ? token.length - 2 : token.lastIndexOf("+");
  return at < 0 ? { mods: "", base: token } : { mods: token.slice(0, at), base: token.slice(at + 1) };
}

const CONTEXTS = Object.keys(CONTEXT_LABEL) as ShortcutContext[];
const PHASES: Phase[] = ["front", "back"];

export function ShortcutKeyboard({ initial }: { initial?: { context: ShortcutContext; phase: Phase } }) {
  const { bindings, overrides, loaded } = useShortcuts();
  const [context, setContext] = useState<ShortcutContext>(initial?.context ?? "review");
  const [phase, setPhase] = useState<Phase>(initial?.phase ?? "front");
  const [selected, setSelected] = useState("");
  const [hover, setHover] = useState("");
  const [capturing, setCapturing] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [waited, setWaited] = useState(false);
  useEffect(() => { void loadShortcuts().finally(() => setWaited(true)); }, []);

  const actions = useMemo(() => actionsOf(context).filter(a => a.phases.includes(phase)), [context, phase]);
  const locked = busy || !loaded;

  async function save(next: Overrides) {
    setBusy(true); setNote("");
    try { await saveShortcuts(next); }
    catch (cause) { setNote(`저장하지 못했습니다. ${(cause as Error).message}`); }
    finally { setBusy(false); }
  }
  function assign(token: string) {
    if (!capturing) return;
    const change = addKey(overrides, capturing, token);
    if (!change.ok) { setNote(change.reason); return; }   // 받는 중은 유지한다 — 다른 키를 바로 누른다.
    setCapturing("");
    void save(change.overrides);
  }

  // 키 받기: 설정 화면의 다른 처리보다 먼저 받는다. 조합 키만 누른 것은 다음 키를 기다린다.
  useEffect(() => {
    if (!capturing) return;
    function onKey(event: KeyboardEvent) {
      event.preventDefault(); event.stopPropagation();
      if (event.key === "Escape") { setCapturing(""); setNote(""); return; }
      const token = keyToken(event);
      if (!token || event.repeat) return;
      assign(token);
    }
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  });

  // 자판 위 키마다 이 면에서 그 키를 쓰는 행동.
  const onKey = useMemo(() => {
    const map = new Map<string, { action: ShortcutAction; mods: string[] }[]>();
    for (const action of actions) {
      for (const token of bindings[action.id] ?? []) {
        const { mods, base } = split(token);
        const list = map.get(base) ?? [];
        const hit = list.find(entry => entry.action.id === action.id);
        if (hit) hit.mods.push(mods); else list.push({ action, mods: [mods] });
        map.set(base, list);
      }
    }
    return map;
  }, [actions, bindings]);
  const focus = capturing || hover || selected;
  const focusKeys = new Set((bindings[focus] ?? []).map(token => split(token).base));

  const cap = (c: Cap, i: number) => {
    if (c.gap) return <span key={`gap${i}`} className="kb-key is-gap" style={{ flexGrow: c.w ?? 1 }} aria-hidden="true" />;
    const uses = c.off ? [] : onKey.get(c.key) ?? [];
    const label = c.label ?? keyLabel(c.key);
    const cls = ["kb-key", c.off ? "is-off" : "", uses.length ? "is-bound" : "", focusKeys.has(c.key) ? "is-focus" : ""].filter(Boolean).join(" ");
    const names = uses.map(({ action, mods }) => (mods.includes("") ? action.label : `${mods[0]} ${action.label}`));
    return <button key={`${c.key}${i}`} type="button" className={cls} style={{ flexGrow: c.w ?? 1 }}
      disabled={c.off || (capturing ? locked : !uses.length)}
      title={names.join(" · ") || undefined}
      aria-label={names.length ? `${label}: ${names.join(", ")}` : label}
      onClick={() => {
        if (capturing) assign(c.key);
        else if (uses.length) setSelected(selected === uses[0].action.id ? "" : uses[0].action.id);
      }}>
      <span className="kb-cap">{label}</span>
      {names.map(name => <span key={name} className="kb-use">{name}</span>)}
    </button>;
  };

  const kinds = KIND_LABEL[context];
  const groups = Object.keys(kinds)
    .map(kind => ({ kind, list: actions.filter(a => a.kind === kind) }))
    .filter(group => group.list.length);
  const changed = actionsOf(context).some(a => a.id in overrides);

  return <div className="kb-settings">
    <div className="set-row">
      <span className="set-label">상황</span>
      <div className="seg" role="radiogroup" aria-label="상황">
        {CONTEXTS.map(id => <button key={id} type="button" role="radio" aria-checked={id === context}
          onClick={() => { setContext(id); setSelected(""); setCapturing(""); setNote(""); }}>{CONTEXT_LABEL[id]}</button>)}
      </div>
    </div>
    <div className="set-row">
      <span className="set-label">면</span>
      <div className="seg" role="radiogroup" aria-label="면">
        {PHASES.map(id => <button key={id} type="button" role="radio" aria-checked={id === phase}
          onClick={() => { setPhase(id); setSelected(""); setCapturing(""); setNote(""); }}>{PHASE_LABEL[id]}</button>)}
      </div>
    </div>
    <div className="set-row">
      <span className="set-label">{CONTEXT_LABEL[context]} 단축키 전체</span>
      <button type="button" className="set-button" disabled={locked || !changed}
        onClick={() => { if (window.confirm(`${CONTEXT_LABEL[context]} 단축키를 모두 기본값으로 돌릴까요?`)) void save(resetKeys(overrides, { context })); }}>
        기본값으로</button>
    </div>

    {!loaded ? <p className="kb-note" role="status">{waited
      ? <>단축키 설정을 불러오지 못했습니다. <button type="button" className="is-quiet" onClick={() => { setWaited(false); void loadShortcuts().finally(() => setWaited(true)); }}>다시 불러오기</button></>
      : "불러오는 중…"}</p> : null}
    {note ? <p className="kb-note is-error" role="alert">{note}</p> : null}

    <div className={`kb${capturing ? " is-capturing" : ""}`} aria-label="자판">
      <div className="kb-block">{MAIN.map((keys, r) => <div key={r} className="kb-row">{keys.map(cap)}</div>)}</div>
      <div className="kb-block kb-side">{SIDE.map((keys, r) => <div key={r} className="kb-row">{keys.map(cap)}</div>)}</div>
    </div>

    <div className="kb-actions">
      {groups.map(group => <section key={group.kind} className="kb-group">
        <h3>{kinds[group.kind]}</h3>
        <ul>{group.list.map(action => {
          const keys = bindings[action.id] ?? [];
          const taking = capturing === action.id;
          return <li key={action.id} className={`kb-action${taking ? " is-taking" : ""}${selected === action.id ? " is-selected" : ""}`}
            onMouseEnter={() => setHover(action.id)} onMouseLeave={() => setHover("")}>
            <button type="button" className="kb-action-name" aria-pressed={selected === action.id}
              onClick={() => setSelected(selected === action.id ? "" : action.id)}>{action.label}</button>
            <span className="kb-action-keys">
              {keys.map(key => <button key={key} type="button" className="kb-chip" disabled={locked}
                aria-label={`${action.label}: ${keyLabel(key)} 빼기`}
                onClick={() => { setCapturing(""); void save(removeKey(overrides, action.id, key)); }}>
                <kbd>{keyLabel(key)}</kbd><i aria-hidden="true">×</i></button>)}
              {taking
                ? <button type="button" className="kb-add is-taking" onClick={() => { setCapturing(""); setNote(""); }}>키 입력…</button>
                : <button type="button" className="kb-add" disabled={locked} aria-label={`${action.label}: 키 추가`}
                  onClick={() => { setNote(""); setSelected(action.id); setCapturing(action.id); }}>+ 키</button>}
              {action.id in overrides && !taking ? <button type="button" className="is-quiet kb-default" disabled={locked}
                aria-label={`${action.label}: 기본값으로`} onClick={() => void save(resetKeys(overrides, { id: action.id }))}>기본값</button> : null}
            </span>
          </li>;
        })}</ul>
      </section>)}
    </div>
  </div>;
}
