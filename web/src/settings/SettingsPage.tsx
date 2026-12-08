import { useEffect, useRef, useState, type DragEvent, type ReactNode, type Ref } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ACCENTS, loadAccent, saveAccent, type AccentId } from "../theme";
import { useStartScreen, type StartScreen } from "../today/startScreen";
import { useMe } from "../useMe";
import { menuIcon } from "../shell/Sidebar";
import { MENU_GROUPS, MENU_LABEL, moveMenu, orderedGroup, pinMenu, saveMenuPrefs, useMenuPrefs, type MenuGroup, type MenuId } from "../shell/menuPrefs";
import { movePanelBlock, PANEL_LABEL, savePanelOrder, usePanelOrder } from "../calendar/panelOrder";
import { CohortPicker } from "./CohortPicker";
import { settingsState } from "./layer";
import { ShortcutKeyboard } from "./ShortcutKeyboard";
import "./settings.css";

const START_SCREENS: { id: StartScreen; name: string }[] = [
  { id: "today", name: "오늘" },
  { id: "calendar", name: "캘린더" },
  { id: "study", name: "강의 목록" },
];

/**
 * 설정(2026-11 개편, 2026-12-08-settings-hub). 한 장에 차례로: 일반(시작 화면) · 사이드바 · 강의 패널 · 단축키 · 색 조합 · 계정.
 * 분류 제목 아래에 낮은 줄을 늘어놓는다 — 이름은 왼쪽, 고르는 것은 오른쪽(사용자 2026-12-08 「클로드 설정처럼 분류 아래에 세부 항목처럼…
 * 하나하나 설정의 높이를 줄여서」). 탭은 두지 않는다(같은 날 「탭으로 나누지 마」). 회색 부연 문구는 두지 않는다 — 이름·값·버튼만.
 * 어디서 열었든 그 화면 위에 뜨고, 뒤로가기는 연 화면을 그대로 다시 보인다(layer.ts). 바로 들어왔으면 시작 화면으로 간다.
 */
export function SettingsPage({ email, onSignOut, hasFrom }: { email: string; onSignOut: () => void; hasFrom: boolean }) {
  const location = useLocation();
  const navigate = useNavigate();
  const state = settingsState(location);
  const [accent, setAccent] = useState<AccentId>(loadAccent);
  const [start, setStart] = useStartScreen();
  const me = useMe();
  const shortcuts = useRef<HTMLElement>(null);

  useEffect(() => {
    const previous = document.title;
    document.title = "설정 · Study_EZ";
    return () => { document.title = previous; };
  }, []);
  // 풀이 화면의 「단축키」로 열었으면 단축키 칸으로. App이 설정을 열 때 맨 위로 올린 뒤(layout effect)에 돈다.
  useEffect(() => {
    if (state.settingsSection === "shortcuts") shortcuts.current?.scrollIntoView({ block: "start" });
  }, [location.key]);

  return (
    <div className="settings-page">
      <header className="settings-head">
        <button type="button" className="settings-back" onClick={() => (hasFrom ? navigate(-1) : navigate("/", { replace: true }))}>
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5" /></svg>
          뒤로
        </button>
        <h1>설정</h1>
      </header>

      <Group title="일반">
        <Row label="시작 화면">
          <div className="seg" role="radiogroup" aria-label="시작 화면">
            {START_SCREENS.map(s => <button key={s.id} type="button" role="radio" aria-checked={s.id === start}
              onClick={() => setStart(s.id)}>{s.name}</button>)}
          </div>
        </Row>
      </Group>

      <Group title="사이드바"><SidebarMenus /></Group>

      <Group title="강의 패널"><PanelBlocks /></Group>

      <Group title="단축키" ref={shortcuts} wide>
        <ShortcutKeyboard initial={state.settingsShortcut} />
      </Group>

      <Group title="색 조합">
        <Row label="색 조합">
          <div className="swatches" role="radiogroup" aria-label="색 조합">
            {ACCENTS.map(a => (
              <button key={a.id} type="button" role="radio" aria-checked={a.id === accent} className="swatch"
                title={a.name} aria-label={a.name} onClick={() => { setAccent(a.id); saveAccent(a.id); }}>
                <span style={{ background: a.accent }} />
                <span style={{ background: a.accent2 }} />
              </button>
            ))}
          </div>
        </Row>
      </Group>

      <Group title="계정">
        <Row label="이메일"><span className="set-value">{email}</span></Row>
        {/* 학번이 둘 이상일 때만 선다(CohortPicker). */}
        {me ? <CohortPicker current={me.cohort} row /> : null}
        <Row label="로그아웃"><button type="button" className="set-button" onClick={onSignOut}>로그아웃</button></Row>
      </Group>
    </div>
  );
}

function Group({ title, children, ref, wide }: { title: string; children: ReactNode; ref?: Ref<HTMLElement>; wide?: boolean }) {
  return <section className={`set-group${wide ? " is-wide" : ""}`} ref={ref} aria-label={title}>
    <h2>{title}</h2>
    {children}
  </section>;
}

function Row({ label, children }: { label: ReactNode; children: ReactNode }) {
  return <div className="set-row"><span className="set-label">{label}</span>{children}</div>;
}

/** 위·아래로 옮기는 단추 둘. */
function MoveButtons({ name, index, count, onMove }: { name: string; index: number; count: number; onMove: (to: number) => void }) {
  return <span className="set-move">
    <button type="button" className="icon-button" disabled={index === 0} aria-label={`${name} 위로`} onClick={() => onMove(index - 1)}>↑</button>
    <button type="button" className="icon-button" disabled={index === count - 1} aria-label={`${name} 아래로`} onClick={() => onMove(index + 1)}>↓</button>
  </span>;
}

/** 끌어서 옮기기. 줄 위·아래 절반 어디에 놓았는지로 자리를 정한다. */
function useDragOrder<T extends string>(items: T[], move: (id: T, to: number) => void) {
  const [dragging, setDragging] = useState<T | null>(null);
  const props = (id: T, index: number) => ({
    draggable: true,
    onDragStart: (event: DragEvent<HTMLElement>) => { event.dataTransfer.effectAllowed = "move"; setDragging(id); },
    onDragEnd: () => setDragging(null),
    onDragOver: (event: DragEvent<HTMLElement>) => { if (dragging && items.includes(dragging)) event.preventDefault(); },
    onDrop: (event: DragEvent<HTMLElement>) => {
      if (!dragging || !items.includes(dragging)) return;
      event.preventDefault();
      const box = event.currentTarget.getBoundingClientRect();
      const from = items.indexOf(dragging);
      let to = index + (event.clientY > box.top + box.height / 2 ? 1 : 0);
      if (from < to) to -= 1;
      if (to !== from) move(dragging, to);
    },
  });
  return { dragging, props };
}

/** 좌측 메뉴에 고정할 메뉴와 순서. 바꾸면 왼쪽 메뉴가 바로 따라 바뀐다. */
function SidebarMenus() {
  const prefs = useMenuPrefs();
  return <>{MENU_GROUPS.map(group => <MenuGroupRows key={group.id} group={group.id} label={group.label} prefs={prefs} />)}</>;
}

function MenuGroupRows({ group, label, prefs }: { group: MenuGroup; label: string; prefs: ReturnType<typeof useMenuPrefs> }) {
  const items = orderedGroup(prefs, group);
  const move = (id: MenuId, to: number) => saveMenuPrefs(moveMenu(prefs, group, id, to));
  const drag = useDragOrder(items, move);
  return <>
    <h3 className="set-sub">{label}</h3>
    {items.map((id, index) => {
      const pinned = !prefs.hidden.includes(id);
      const IconOf = menuIcon(id);
      return <div key={id} className={`set-row is-order${pinned ? "" : " is-off"}${drag.dragging === id ? " is-dragging" : ""}`} {...drag.props(id, index)}>
        <span className="set-label">
          <span className="set-grip" aria-hidden="true">⋮⋮</span>
          <span className="set-icon"><IconOf /></span>
          {MENU_LABEL[id]}
        </span>
        <span className="set-controls">
          <MoveButtons name={MENU_LABEL[id]} index={index} count={items.length} onMove={to => move(id, to)} />
          <input type="checkbox" role="switch" className="set-switch" checked={pinned} aria-label={`${MENU_LABEL[id]} 고정`}
            onChange={event => saveMenuPrefs(pinMenu(prefs, id, event.target.checked))} />
        </span>
      </div>;
    })}
  </>;
}

/** 강의 패널(캘린더·강의 목록의 오른쪽 패널) 칸 순서. 번호는 패널이 순서대로 다시 센다. */
function PanelBlocks() {
  const order = usePanelOrder();
  const move = (id: (typeof order)[number], to: number) => savePanelOrder(movePanelBlock(order, id, to));
  const drag = useDragOrder(order, move);
  return <>{order.map((id, index) => (
    <div key={id} className={`set-row is-order${drag.dragging === id ? " is-dragging" : ""}`} {...drag.props(id, index)}>
      <span className="set-label">
        <span className="set-grip" aria-hidden="true">⋮⋮</span>
        {PANEL_LABEL[id]}
      </span>
      <span className="set-controls">
        <MoveButtons name={PANEL_LABEL[id]} index={index} count={order.length} onMove={to => move(id, to)} />
      </span>
    </div>
  ))}</>;
}
