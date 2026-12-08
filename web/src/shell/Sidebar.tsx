import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { FeedbackButton } from "../feedback/FeedbackButton";
import { Icon } from "./icons";
import { useFlagPreference } from "../preferences";
import { MENU_GROUPS, MENU_LABEL, orderedGroup, useMenuPrefs, type MenuId } from "./menuPrefs";
import { SETTINGS_PATH, settingsTarget } from "../settings/layer";

/**
 * 좌측 메뉴(2026-11 개편). 위에서부터 학습 · 커뮤니티 · 도움 · 프로필.
 *
 * 아직 없는 화면(통합 퀴즈·오류 토의·진탐 공유·결제)은 기능이 생길 때까지 넣지 않는다
 * (2026-11-06 사용자 결정). 자유 노트는 서버 저장과 함께 열었다(2026-11-07). 오답노트(족보, 강의 구분 없이 한 화면)는 2026-11-14. 관리는 관리자에게만 보인다. 접으면 아이콘만 남고, 접힘은 이 기기에 남긴다.
 * 학습·커뮤니티 묶음의 메뉴는 설정에서 고정·순서를 고른다(2026-12-08-settings-hub). 「설정」은 이용방법 위.
 */
const KEY = "studyez-sidebar";

type Item = { to: string; label: string; icon: () => ReactNode; end?: boolean; dot?: boolean };

function Nav({ item, collapsed }: { item: Item; collapsed: boolean }) {
  return (
    <NavLink
      to={item.to}
      end={item.end}
      className={({ isActive }) => `nav-item${isActive ? " is-current" : ""}`}
      title={collapsed ? item.label : undefined}
    >
      <span className="nav-icon">
        <item.icon />
        {item.dot ? <i className="nav-dot" aria-label="새 공지" /> : null}
      </span>
      <span className="nav-label">{item.label}</span>
    </NavLink>
  );
}

export function Sidebar({ email, cohort, isAdmin, unseenNotice, onSignOut }: {
  email: string;
  /** 내 학번의 이름. 학번이 둘 이상일 때만 온다 — 지금 어느 학번을 보고 있는지가 화면마다 달라지기 때문이다. */
  cohort?: string;
  isAdmin: boolean;
  unseenNotice: boolean;
  onSignOut: () => void;
}) {
  const [collapsed, setCollapsed] = useFlagPreference(KEY);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  // 메뉴 밖을 누르거나 Esc면 프로필 메뉴를 닫는다.
  useEffect(() => {
    if (!menu) return;
    const onDown = (ev: MouseEvent) => {
      if (!menuRef.current?.contains(ev.target as Node)) setMenu(false);
    };
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setMenu(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menu]);

  const prefs = useMenuPrefs();
  const location = useLocation();
  const groups = MENU_GROUPS.map(group => ({
    ...group,
    items: orderedGroup(prefs, group.id).filter(id => !prefs.hidden.includes(id)).map(id => menuItem(id, unseenNotice)),
  })).filter(group => group.items.length);
  const onSettings = location.pathname === SETTINGS_PATH;
  const initials = (email.split("@")[0] || "?").slice(0, 2);

  return (
    <aside className={`sidebar${collapsed ? " is-collapsed" : ""}`} aria-label="주 메뉴">
      <div className="sidebar-head">
        <Link className="sidebar-brand" to="/" title="Study_EZ 홈">Study_EZ</Link>
        <button
          type="button"
          className="icon-button sidebar-toggle"
          onClick={() => setCollapsed(!collapsed)}
          aria-label={collapsed ? "메뉴 펼치기" : "메뉴 접기"}
          title={collapsed ? "메뉴 펼치기" : "메뉴 접기"}
        >
          <Icon.panel />
        </button>
      </div>

      <nav className="sidebar-scroll">
        {groups.map(group => (
          <div key={group.id} className="nav-group">
            <div className="nav-group-title">{group.label}</div>
            {group.items.map(item => <Nav key={item.to} item={item} collapsed={collapsed} />)}
          </div>
        ))}
      </nav>

      <div className="sidebar-foot">
        {/* 설정은 지금 화면을 숨겨 둔 채 위에 뜬다(settings/layer.ts). 설정 안에서 다시 누르면 아무것도 안 한다. */}
        <button
          type="button"
          className={`nav-item${onSettings ? " is-current" : ""}`}
          aria-current={onSettings ? "page" : undefined}
          title={collapsed ? "설정" : undefined}
          onClick={() => { if (!onSettings) { const t = settingsTarget(location); navigate(t.to, t.options); } }}
        >
          <span className="nav-icon"><Icon.settings /></span>
          <span className="nav-label">설정</span>
        </button>
        <Nav item={{ to: "/guide", label: "이용방법", icon: Icon.help }} collapsed={collapsed} />
        <FeedbackButton
          launch={{
            className: "nav-item",
            title: collapsed ? "문의하기" : undefined,
            content: <><span className="nav-icon"><Icon.mail /></span><span className="nav-label">문의하기</span></>,
          }}
        />
        {isAdmin ? <Nav item={{ to: "/admin", label: "관리", icon: Icon.shield }} collapsed={collapsed} /> : null}
        <div className="profile-wrap" ref={menuRef}>
          <button
            type="button"
            className="profile"
            onClick={() => setMenu(v => !v)}
            aria-expanded={menu}
            aria-haspopup="menu"
            title={collapsed ? email : undefined}
          >
            <span className="avatar" aria-hidden="true">{initials}</span>
            <span className="profile-text">
              <strong>{email.split("@")[0]}</strong>
              <small>{cohort ? `${cohort} · ${email}` : email}</small>
            </span>
            <span className="profile-caret"><Icon.upDown /></span>
          </button>
          {menu ? (
            <div className="profile-menu" role="menu">
              <div className="profile-menu-head">{email}</div>
              <button type="button" role="menuitem" onClick={() => { setMenu(false); onSignOut(); }}>
                <Icon.logout /> 로그아웃
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </aside>
  );
}

const MENU_ROUTE: Record<MenuId, { to: string; icon: () => ReactNode }> = {
  // 로고는 `/` — 고른 시작 화면으로 간다.
  today: { to: "/today", icon: Icon.target },
  calendar: { to: "/calendar", icon: Icon.calendar },
  study: { to: "/study", icon: Icon.list },
  "wrong-notes": { to: "/wrong-notes", icon: Icon.flag },
  notes: { to: "/notes", icon: Icon.note },
  notices: { to: "/notices", icon: Icon.bell },
};
export const menuIcon = (id: MenuId) => MENU_ROUTE[id].icon;

function menuItem(id: MenuId, unseenNotice: boolean): Item {
  return { ...MENU_ROUTE[id], label: MENU_LABEL[id], dot: id === "notices" && unseenNotice };
}
