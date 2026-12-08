import { useEffect, useMemo, useState } from "react";
import {
  actionsOf, CONTEXT_LABEL, KIND_LABEL, keyLabel, keyToken, PHASE_LABEL, removeKey, resetKeys, setKey,
  type Overrides, type Phase, type ShortcutAction, type ShortcutContext,
} from "../shortcuts/catalog";
import { loadShortcuts, saveShortcuts, useShortcuts } from "../shortcuts/store";

/**
 * 단축키 설정(2026-12-08-settings-hub, 사용자 「키보드 매핑 페이지처럼 키보드 그림과 함께 각 기능에 할당된 단축키를
 * 눈으로 보고 설정」). 상황(예습·복습·족보)과 면(앞면·뒷면)을 고르면 그 면에서 듣는 키가 자판 위에 행동 이름으로 뜬다.
 *
 * 행동의 키를 누르면 「키 입력…」이 되고, 다음에 누른 키(또는 자판에서 누른 키)로 그 키가 바뀐다 — 더하지 않고 바꾼다.
 * 키가 없는 행동은 빈 칸을 눌러 준다. ×는 키를 뺀다. 같은 면의 다른 행동이 쓰는 키를 누르면 그 줄에서 바꿀지 묻는다:
 * 「바꾸기」는 그 행동에서 키를 빼고 이 행동에 준다(키 설정 화면의 흔한 꼴 — JetBrains·macOS·게임 설정의 재지정 확인).
 * 저장은 풀이 화면과 같다(shortcuts/catalog.ts·store.ts): 바꿀 때마다 계정에 저장한다.
 */

type Cap = { key: string; label?: string; w?: number; off?: boolean; gap?: boolean };
const row = (keys: string, w = 1): Cap[] => [...keys].map(key => ({ key, w }));
// 노트북 꼴 자판 한 덩어리(15칸 폭) — 설정의 다른 줄과 같은 폭에 맞춘다(사용자 2026-12-08 「키보드 혼자 너무 커서」).
// Del은 Backspace 옆, 화살표는 맨 아랫줄 오른쪽. Esc는 지정할 수 없어 뺐다.
const MAIN: Cap[][] = [
  [...row("`1234567890-="), { key: "Backspace", label: "⌫" }, { key: "Delete", label: "Del" }],
  [{ key: "Tab", label: "Tab", w: 1.5 }, ...row("QWERTYUIOP[]"), { key: "\\", w: 1.5 }],
  [{ key: "CapsLock", label: "Caps", w: 1.75, off: true }, ...row("ASDFGHJKL;'"), { key: "Enter", label: "Enter", w: 2.25 }],
  [{ key: "Shift", label: "Shift", w: 2.25, off: true }, ...row("ZXCVBNM,./"), { key: "", w: 0.75, gap: true }, { key: "ArrowUp", label: "↑" }, { key: "", gap: true }],
  [{ key: "Ctrl", label: "Ctrl", w: 1.25, off: true }, { key: "Alt", label: "Alt", w: 1.25, off: true }, { key: "Space", label: "Space", w: 9.5 },
    { key: "ArrowLeft", label: "←" }, { key: "ArrowDown", label: "↓" }, { key: "ArrowRight", label: "→" }],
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
  // 키를 받는 자리: 행동과 바꿀 키(null이면 키가 없는 행동에 처음 준다).
  const [taking, setTaking] = useState<{ id: string; old: string | null } | null>(null);
  const capturing = taking?.id ?? "";
  const setCapturing = (id: string) => { if (!id) { setTaking(null); setClash(null); } };
  // 누른 키가 다른 행동의 키일 때: 바꿀지 그 줄에서 묻는다.
  const [clash, setClash] = useState<{ token: string; with: ShortcutAction } | null>(null);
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
  function assign(token: string, take = false) {
    if (!taking) return;
    const change = setKey(overrides, taking.id, taking.old, token, take);
    if (!change.ok) {
      // 받는 중은 유지한다 — 「바꾸기」를 누르거나 다른 키를 바로 누른다.
      if (change.conflict) { setClash({ token, with: change.conflict.action }); setNote(""); }
      else { setClash(null); setNote(change.reason); }
      return;
    }
    setTaking(null); setClash(null); setNote("");
    void save(change.overrides);
  }
  const start = (id: string, old: string | null) => { setNote(""); setClash(null); setSelected(id); setTaking({ id, old }); };

  // 키 받기: 설정 화면의 다른 처리보다 먼저 받는다. 조합 키만 누른 것은 다음 키를 기다린다.
  useEffect(() => {
    if (!capturing) return;
    function onKey(event: KeyboardEvent) {
      event.preventDefault(); event.stopPropagation();
      if (event.key === "Escape") { setTaking(null); setClash(null); setNote(""); return; }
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
    </div>

    <div className="kb-actions">
      {groups.map(group => <section key={group.kind} className="kb-group">
        <h3>{kinds[group.kind]}</h3>
        <ul>{group.list.map(action => {
          const keys = bindings[action.id] ?? [];
          const mine = capturing === action.id;
          const keyButton = (key: string | null) => {
            const here = mine && taking?.old === key;
            return <span key={key ?? ""} className={`kb-chip${here ? " is-taking" : ""}`}>
              <button type="button" className="kb-chip-key" disabled={locked}
                aria-label={key === null ? `${action.label}: 키 지정` : `${action.label}: ${keyLabel(key)} 바꾸기`}
                onClick={() => (here ? setCapturing("") : start(action.id, key))}>
                {here ? <span className="kb-wait">키 입력…</span> : key === null ? <span className="kb-empty">없음</span> : <kbd>{keyLabel(key)}</kbd>}
              </button>
              {key !== null && !here ? <button type="button" className="kb-chip-x" disabled={locked} aria-label={`${action.label}: ${keyLabel(key)} 빼기`}
                onClick={() => { setCapturing(""); void save(removeKey(overrides, action.id, key)); }}>×</button> : null}
            </span>;
          };
          return <li key={action.id} className={`kb-action${mine ? " is-taking" : ""}${selected === action.id ? " is-selected" : ""}${clash?.with.id === action.id ? " is-clash" : ""}`}
            onMouseEnter={() => setHover(action.id)} onMouseLeave={() => setHover("")}>
            <div className="kb-action-main">
              <button type="button" className="kb-action-name" aria-pressed={selected === action.id}
                onClick={() => setSelected(selected === action.id ? "" : action.id)}>{action.label}</button>
              <span className="kb-action-keys">
                {keys.length ? keys.map(keyButton) : keyButton(null)}
                {action.id in overrides && !mine ? <button type="button" className="is-quiet kb-default" disabled={locked}
                  aria-label={`${action.label}: 기본값으로`} onClick={() => void save(resetKeys(overrides, { id: action.id }))}>기본값</button> : null}
              </span>
            </div>
            {mine && clash ? <div className="kb-clash" role="alert">
              <span><kbd>{keyLabel(clash.token)}</kbd> 「{clash.with.label}」에서 사용 중</span>
              <button type="button" className="set-button" disabled={locked} onClick={() => assign(clash.token, true)}>바꾸기</button>
              <button type="button" className="set-button" onClick={() => setCapturing("")}>취소</button>
            </div> : null}
          </li>;
        })}</ul>
      </section>)}
    </div>
  </div>;
}
