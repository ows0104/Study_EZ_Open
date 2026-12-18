import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ACCENTS, loadAccent, saveAccent, type AccentId } from "../theme";
import { useStartScreen, type StartScreen } from "../today/startScreen";
import { useMe } from "../useMe";
import { useFlagPreference } from "../preferences";
import { Toggle } from "../Toggle";
import { NOTE_FLOAT_KEY } from "../notes/FloatingNotes";
import { api } from "../api";
import { menuIcon } from "../shell/Sidebar";
import { MENU_GROUPS, MENU_LABEL, orderedGroup, pinMenu, resetMenuPrefs, saveGroupOrder, useMenuPrefs, type MenuGroup, type MenuPrefs } from "../shell/menuPrefs";
import {
  PANEL_LABEL, pinPanelChild, pinPanelTop, resetPanelPrefs, savePanelChildren, savePanelTop, usePanelPrefs,
  type PanelChild, type PanelTop,
} from "../calendar/panelOrder";
import type { OrderState } from "./orderPrefs";
import { saveShortcuts } from "../shortcuts/store";
import { Grip, PinButton, useSortable } from "./Sortable";
import { CohortPicker } from "./CohortPicker";
import { NameForm } from "./NameField";
import { resetSolveOrder, SOLVE_CARDS, SOLVE_CARD_LABEL } from "../bank/solveOrder";
import { SolveBlocks } from "./SolveBlocks";
import { settingsState, type SettingsSection } from "./layer";
import { ShortcutKeyboard } from "./ShortcutKeyboard";
import { usePageTitle } from "../pageTitle";
import "./settings.css";

type Tab = "general" | "order" | "shortcuts" | "account";

const START_SCREENS: { id: StartScreen; name: string }[] = [
  { id: "today", name: "오늘" },
  { id: "calendar", name: "캘린더" },
  { id: "study", name: "강의 목록" },
];

const icon = (d: ReactNode) => (
  <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>
);
/** 왼쪽 분류. 줄 사이 null은 구분선. */
const TABS: ({ id: Tab; name: string; icon: ReactNode } | null)[] = [
  { id: "general", name: "일반", icon: icon(<><path d="M4 6h7M15 6h1M4 14h1M9 14h7" /><circle cx="13" cy="6" r="2" /><circle cx="7" cy="14" r="2" /></>) },
  null,
  { id: "order", name: "순서", icon: icon(<><path d="M7 4v12M4.5 6.5 7 4l2.5 2.5M13 16V4M10.5 13.5 13 16l2.5-2.5" /></>) },
  { id: "shortcuts", name: "단축키", icon: icon(<><rect x="2.5" y="5" width="15" height="10" rx="2" /><path d="M6 8.5h.01M9 8.5h.01M12 8.5h.01M15 8.5h-1M7 12h6" /></>) },
  null,
  { id: "account", name: "계정", icon: icon(<><circle cx="10" cy="7" r="3" /><path d="M4 16.5c1.2-2.6 3.4-3.9 6-3.9s4.8 1.3 6 3.9" /></>) },
];
const SECTION_TAB: Record<SettingsSection, Tab> = { start: "general", accent: "general", sidebar: "order", shortcuts: "shortcuts", account: "account" };

/**
 * 설정(2026-11 개편, 2026-12-08-settings-hub → 2026-12-08-settings-layout-fold).
 * 연 화면 위에 뜨는 창이다 — 왼쪽은 분류, 오른쪽은 고른 분류의 낮은 줄(이름 왼쪽, 고르는 것 오른쪽).
 * 사용자 2026-12-08 「설정 이런 식의 플로팅 탭으로 바꿔줄 수 있어?」(클로드 설정 창). 같은 날의 「탭으로 나누지 마」는 이 지시로 바뀌었다.
 * 분류: 일반(시작 화면·색 조합·자유 노트 플로팅·학번) │ 순서(사이드바·강의 패널·복습 퀴즈 카드·족보 퀴즈 카드) · 단축키 │ 계정, 맨 아래 초기화.
 * 로그아웃은 좌측 메뉴의 계정 칸에 있어 두지 않는다(사용자 같은 날). 회색 부연 문구는 두지 않는다.
 * 닫기(✕·Esc·바깥 누르기)는 방문 기록을 한 칸 되돌린다 — 아래 화면이 그대로 남아 있다(layer.ts). 바로 들어왔으면 시작 화면으로 간다.
 */
export function SettingsPage({ email, onSignOut, hasFrom }: { email: string; onSignOut: () => void; hasFrom: boolean }) {
  const location = useLocation();
  const navigate = useNavigate();
  const state = settingsState(location);
  const [accent, setAccent] = useState<AccentId>(loadAccent);
  const [start, setStart] = useStartScreen();
  const [noteFloat, setNoteFloat] = useFlagPreference(NOTE_FLOAT_KEY, false);
  const me = useMe();
  const [tab, setTab] = useState<Tab>(() => SECTION_TAB[state.settingsSection ?? "start"] ?? "general");
  const [resetError, setResetError] = useState("");
  const dialog = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const [leaving, setLeaving] = useState(false);
  const [leaveError, setLeaveError] = useState("");
  const close = () => (hasFrom ? navigate(-1) : navigate("/", { replace: true }));

  // 모든 설정을 처음 값으로(사용자 2026-12-08 「초기화를 누르면 기본 설정 그대로」). 학번·로그인은 설정값이 아니라 그대로 둔다.
  async function resetAll() {
    if (!window.confirm("설정을 모두 기본값으로 돌릴까요?")) return;
    setResetError("");
    setStart("today");
    setNoteFloat(false);
    resetMenuPrefs();
    resetPanelPrefs();
    resetSolveOrder();
    setAccent(ACCENTS[0].id);
    saveAccent(ACCENTS[0].id);
    try { await saveShortcuts({}); }
    catch (cause) { setResetError(`단축키를 되돌리지 못했습니다. ${(cause as Error).message}`); }
  }

  // 회원 탈퇴(server/app/withdrawal.py, 사용자 2026-12-08): 로그인 계정과 땡시는 남고, StudyEZ 기록은 익명으로 남는다.
  async function leave() {
    if (!window.confirm("StudyEZ에서 탈퇴할까요? 기록은 계정과 분리되어 되돌릴 수 없습니다. 땡시는 그대로 쓸 수 있습니다.")) return;
    setLeaving(true);
    setLeaveError("");
    try {
      await api("/api/me/withdraw", { method: "POST", body: JSON.stringify({ email }) });
      onSignOut();
    } catch (cause) {
      setLeaveError(`탈퇴하지 못했습니다. ${(cause as Error).message}`);
      setLeaving(false);
    }
  }

  usePageTitle("설정");
  useEffect(() => {
    // 창이 떠 있는 동안 아래 화면은 굴러가지 않는다.
    const root = document.documentElement;
    const overflow = root.style.overflow;
    root.style.overflow = "hidden";
    dialog.current?.focus();
    return () => { root.style.overflow = overflow; };
  }, []);
  // 풀이 화면의 「단축키」로 다시 열었으면 단축키로.
  useEffect(() => {
    if (state.settingsSection) setTab(SECTION_TAB[state.settingsSection]);
  }, [location.key]);
  useEffect(() => { pane.current?.scrollTo(0, 0); }, [tab]);

  return (
    <div className="settings-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) close(); }}>
      <div className="settings-dialog" role="dialog" aria-modal="true" aria-labelledby="settings-title" tabIndex={-1} ref={dialog}
        onKeyDown={event => { if (event.key === "Escape") { event.preventDefault(); close(); } }}>
        <header className="settings-head">
          <h1 id="settings-title">설정</h1>
          <button type="button" className="settings-close" aria-label="닫기" onClick={close}>
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8" /></svg>
          </button>
        </header>
        <div className="settings-body">
          <nav className="settings-nav" aria-label="설정 분류">
            <div className="settings-tabs" role="tablist" aria-orientation="vertical">
              {TABS.map((t, i) => t ? (
                <button key={t.id} type="button" role="tab" id={`settings-tab-${t.id}`} aria-selected={t.id === tab}
                  aria-controls="settings-pane" className="settings-tab" onClick={() => setTab(t.id)}>
                  {t.icon}{t.name}
                </button>
              ) : <hr key={`line-${i}`} />)}
            </div>
            <button type="button" className="settings-reset" onClick={() => void resetAll()}>초기화</button>
          </nav>
          <div className="settings-pane" id="settings-pane" role="tabpanel" aria-labelledby={`settings-tab-${tab}`} ref={pane}>
            {resetError ? <p className="set-error" role="alert">{resetError}</p> : null}
            {tab === "general" ? <>
              <Row label="시작 화면">
                <div className="seg" role="radiogroup" aria-label="시작 화면">
                  {START_SCREENS.map(s => <button key={s.id} type="button" role="radio" aria-checked={s.id === start}
                    onClick={() => setStart(s.id)}>{s.name}</button>)}
                </div>
              </Row>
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
              <Row label="자유 노트 플로팅">
                <Toggle checked={noteFloat} onChange={setNoteFloat} title="자유 노트 플로팅">{null}</Toggle>
              </Row>
              {/* 학번이 둘 이상이면 고르기, 하나면 이름만(CohortPicker). */}
              {me ? <CohortPicker current={me.cohort} row /> : null}
            </> : null}
            {tab === "order" ? <>
              <h2 className="set-heading">사이드바</h2>
              <SidebarMenus />
              <h2 className="set-heading">강의 패널</h2>
              <PanelBlocks />
              {SOLVE_CARDS.map(card => <Fragment key={card}>
                <h2 className="set-heading">{SOLVE_CARD_LABEL[card]}</h2>
                <SolveBlocks card={card} />
              </Fragment>)}
            </> : null}
            {tab === "shortcuts" ? <ShortcutKeyboard initial={state.settingsShortcut} /> : null}
            {tab === "account" ? <>
              <Row label="이메일"><span className="set-value">{email}</span></Row>
              {/* 운영자만 보는 이름. 적지 않아도 쓰는 데 지장이 없다(2026-12-17-signup-name). */}
              {me ? <Row label="이름"><NameForm key={me.id} current={me.name ?? ""} className="is-row" /></Row> : null}
              <Row label="회원 탈퇴">
                <button type="button" className="set-button is-danger" disabled={leaving} onClick={() => void leave()}>회원 탈퇴</button>
              </Row>
              {leaveError ? <p className="set-error" role="alert">{leaveError}</p> : null}
            </> : null}
          </div>
        </div>
      </div>
    </div>
  );
}

function Row({ label, children }: { label: ReactNode; children: ReactNode }) {
  return <div className="set-row"><span className="set-label">{label}</span>{children}</div>;
}

/** 좌측 메뉴에 고정할 메뉴와 순서. 바꾸면 왼쪽 메뉴가 바로 따라 바뀐다. */
function SidebarMenus() {
  const prefs = useMenuPrefs();
  return <>{MENU_GROUPS.map(group => <MenuGroupRows key={group.id} group={group.id} label={group.label} prefs={prefs} />)}</>;
}

function MenuGroupRows({ group, label, prefs }: { group: MenuGroup; label: string; prefs: MenuPrefs }) {
  const items = orderedGroup(prefs, group);
  const sort = useSortable(items, next => saveGroupOrder(prefs, group, next));
  return <>
    <h3 className="set-sub">{label}</h3>
    <div className="set-list">{items.map(id => {
      const IconOf = menuIcon(id);
      return <div key={id} ref={sort.itemRef(id)} style={sort.itemStyle(id)}
        className={`set-row is-order${prefs.pinned[id] ? "" : " is-off"}${sort.dragging === id ? " is-dragging" : ""}`}>
        <span className="set-label">
          <Grip {...sort.handle(id, MENU_LABEL[id])} />
          <span className="set-icon"><IconOf /></span>
          {MENU_LABEL[id]}
        </span>
        <PinButton name={MENU_LABEL[id]} pinned={prefs.pinned[id]} onChange={on => pinMenu(id, on)} />
      </div>;
    })}</div>
  </>;
}

/**
 * 강의 패널(캘린더·강의 목록의 오른쪽 패널) 칸. 묶음째 옮기고, 예습·복습 안의 두 칸은 그 안에서만 옮긴다.
 * 고정한 칸은 패널 본문, 푼 칸은 「더 보기」 안. 번호는 패널이 순서대로 다시 센다.
 */
function PanelBlocks() {
  const prefs = usePanelPrefs();
  const sort = useSortable(prefs.top.order, savePanelTop);
  return <div className="set-list">{prefs.top.order.map(id => {
    const kids = id === "pre" ? prefs.pre : id === "post" ? prefs.post : null;
    const on = prefs.top.pinned[id];
    return <div key={id} ref={sort.itemRef(id)} style={sort.itemStyle(id)} className={`set-block${sort.dragging === id ? " is-dragging" : ""}`}>
      <div className={`set-row is-order${on ? "" : " is-off"}`}>
        <span className="set-label"><Grip {...sort.handle(id, PANEL_LABEL[id])} />{PANEL_LABEL[id]}</span>
        <PinButton name={PANEL_LABEL[id]} pinned={on} onChange={next => pinPanelTop(id, next)} />
      </div>
      {kids ? <PanelChildren top={id} state={kids} groupOn={on} /> : null}
    </div>;
  })}</div>;
}

function PanelChildren({ top, state, groupOn }: { top: PanelTop; state: OrderState<PanelChild>; groupOn: boolean }) {
  const sort = useSortable(state.order, next => savePanelChildren(top, next));
  return <div className="set-list set-children">{state.order.map(id => (
    <div key={id} ref={sort.itemRef(id)} style={sort.itemStyle(id)}
      className={`set-row is-order${groupOn && state.pinned[id] ? "" : " is-off"}${sort.dragging === id ? " is-dragging" : ""}`}>
      <span className="set-label"><Grip {...sort.handle(id, PANEL_LABEL[id])} />{PANEL_LABEL[id]}</span>
      <PinButton name={PANEL_LABEL[id]} pinned={state.pinned[id]} onChange={next => pinPanelChild(top, id, next)} />
    </div>
  ))}</div>;
}
