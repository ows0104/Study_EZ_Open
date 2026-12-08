import { useEffect, useState, type DragEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ACCENTS, loadAccent, saveAccent, type AccentId } from "../theme";
import { useStartScreen, type StartScreen } from "../today/startScreen";
import { useMe } from "../useMe";
import { menuIcon } from "../shell/Sidebar";
import { MENU_GROUPS, MENU_LABEL, moveMenu, orderedGroup, pinMenu, saveMenuPrefs, useMenuPrefs, type MenuGroup, type MenuId } from "../shell/menuPrefs";
import { CohortPicker } from "./CohortPicker";
import { settingsState, type SettingsTab } from "./layer";
import { ShortcutKeyboard } from "./ShortcutKeyboard";
import "./settings.css";

const START_SCREENS: { id: StartScreen; name: string }[] = [
  { id: "today", name: "오늘" },
  { id: "calendar", name: "캘린더" },
  { id: "study", name: "강의 목록" },
];
const TABS: { id: SettingsTab; name: string }[] = [
  { id: "general", name: "일반" },
  { id: "sidebar", name: "사이드바" },
  { id: "shortcuts", name: "단축키" },
];

/**
 * 설정(2026-11 개편, 2026-12-08-settings-hub). 일반(시작 화면·색 조합·학번·계정) · 사이드바(고정·순서) · 단축키(자판).
 * 어디서 열었든 그 화면 위에 뜨고, 뒤로가기는 연 화면을 그대로 다시 보인다(layer.ts). 바로 들어왔으면 시작 화면으로 간다.
 * 회색 부연 문구는 두지 않는다 — 이름·값·버튼만.
 */
export function SettingsPage({ email, onSignOut, hasFrom }: { email: string; onSignOut: () => void; hasFrom: boolean }) {
  const location = useLocation();
  const navigate = useNavigate();
  const state = settingsState(location);
  const [tab, setTab] = useState<SettingsTab>(state.settingsTab ?? "general");

  useEffect(() => {
    const previous = document.title;
    document.title = "설정 · Study_EZ";
    return () => { document.title = previous; };
  }, []);

  return (
    <div className={`settings-page${tab === "shortcuts" ? " is-wide" : ""}`}>
      <header className="settings-head">
        <button type="button" className="settings-back" onClick={() => (hasFrom ? navigate(-1) : navigate("/", { replace: true }))}>
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5" /></svg>
          뒤로
        </button>
        <h1>설정</h1>
        <span className="settings-email">{email}</span>
      </header>

      <div className="seg settings-tabs" role="tablist" aria-label="설정">
        {TABS.map(t => <button key={t.id} type="button" role="tab" aria-selected={t.id === tab} onClick={() => setTab(t.id)}>{t.name}</button>)}
      </div>

      {tab === "general" ? <General onSignOut={onSignOut} /> : null}
      {tab === "sidebar" ? <SidebarMenus /> : null}
      {tab === "shortcuts" ? <section className="settings-section"><ShortcutKeyboard initial={state.settingsShortcut} /></section> : null}
    </div>
  );
}

function General({ onSignOut }: { onSignOut: () => void }) {
  const [accent, setAccent] = useState<AccentId>(loadAccent);
  const [start, setStart] = useStartScreen();
  const me = useMe();
  return <>
    <section className="settings-section">
      <h2>시작 화면</h2>
      <div className="start-screen-list" role="radiogroup" aria-label="시작 화면">
        {START_SCREENS.map(s => (
          <button key={s.id} type="button" role="radio" aria-checked={s.id === start}
            className="accent-option" onClick={() => setStart(s.id)}>
            <span className="accent-name">{s.name}</span>
          </button>
        ))}
      </div>
    </section>

    <section className="settings-section">
      <h2>색 조합</h2>
      <div className="accent-list" role="radiogroup" aria-label="색 조합">
        {ACCENTS.map(a => (
          <button key={a.id} type="button" role="radio" aria-checked={a.id === accent} className="accent-option"
            onClick={() => { setAccent(a.id); saveAccent(a.id); }}>
            <span className="accent-swatch" aria-hidden="true">
              <span style={{ background: a.accent }} />
              <span style={{ background: a.accent2 }} />
            </span>
            <span className="accent-name">{a.name}</span>
          </button>
        ))}
      </div>
    </section>

    {/* 학번이 둘 이상일 때만 선다(CohortPicker). */}
    {me ? <CohortPicker current={me.cohort} heading="학번" /> : null}

    <section className="settings-section">
      <h2>계정</h2>
      <button type="button" className="is-quiet" onClick={onSignOut}>로그아웃</button>
    </section>
  </>;
}

/** 좌측 메뉴에 고정할 메뉴와 순서. 바꾸면 왼쪽 메뉴가 바로 따라 바뀐다. 끌어서 옮기거나 ↑↓로 옮긴다. */
function SidebarMenus() {
  const prefs = useMenuPrefs();
  const [dragging, setDragging] = useState<{ group: MenuGroup; id: MenuId } | null>(null);
  const move = (group: MenuGroup, id: MenuId, to: number) => saveMenuPrefs(moveMenu(prefs, group, id, to));

  return <>{MENU_GROUPS.map(group => {
    const items = orderedGroup(prefs, group.id);
    const dropAt = (event: DragEvent<HTMLLIElement>, index: number) => {
      if (!dragging || dragging.group !== group.id) return;
      event.preventDefault();
      const box = event.currentTarget.getBoundingClientRect();
      const after = event.clientY > box.top + box.height / 2;
      const from = items.indexOf(dragging.id);
      let to = index + (after ? 1 : 0);
      if (from < to) to -= 1;
      if (to !== from) move(group.id, dragging.id, to);
    };
    return <section key={group.id} className="settings-section">
      <h2>{group.label}</h2>
      <ul className="menu-prefs">
        {items.map((id, index) => {
          const pinned = !prefs.hidden.includes(id);
          const IconOf = menuIcon(id);
          return <li key={id} className={`menu-pref${pinned ? "" : " is-unpinned"}${dragging?.id === id ? " is-dragging" : ""}`}
            draggable onDragStart={event => { event.dataTransfer.effectAllowed = "move"; setDragging({ group: group.id, id }); }}
            onDragEnd={() => setDragging(null)}
            onDragOver={event => { if (dragging?.group === group.id) event.preventDefault(); }}
            onDrop={event => dropAt(event, index)}>
            <span className="menu-pref-grip" aria-hidden="true">⋮⋮</span>
            <label className="menu-pref-pin">
              <input type="checkbox" checked={pinned} aria-label={`${MENU_LABEL[id]} 고정`}
                onChange={event => saveMenuPrefs(pinMenu(prefs, id, event.target.checked))} />
              <span className="nav-icon"><IconOf /></span>
              <span>{MENU_LABEL[id]}</span>
            </label>
            <span className="menu-pref-move">
              <button type="button" className="icon-button" disabled={index === 0} aria-label={`${MENU_LABEL[id]} 위로`}
                onClick={() => move(group.id, id, index - 1)}>↑</button>
              <button type="button" className="icon-button" disabled={index === items.length - 1} aria-label={`${MENU_LABEL[id]} 아래로`}
                onClick={() => move(group.id, id, index + 1)}>↓</button>
            </span>
          </li>;
        })}
      </ul>
    </section>;
  })}</>;
}
