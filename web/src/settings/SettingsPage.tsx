import { useState } from "react";
import { ACCENTS, loadAccent, saveAccent, type AccentId } from "../theme";
import { useStartScreen, type StartScreen } from "../today/startScreen";
import { useMe } from "../useMe";
import { CohortPicker } from "./CohortPicker";
import "../today/today.css";

const START_SCREENS: { id: StartScreen; name: string; sub: string }[] = [
  { id: "today", name: "오늘", sub: "오늘 할 일을 순서대로" },
  { id: "calendar", name: "캘린더", sub: "이번 주 시간표" },
];

/** 설정(2026-11 개편). 시작 화면(2026-12-06)과 색 조합. 고르면 바로 바뀌고 이 기기에 남는다. */
export function SettingsPage({ email, onSignOut }: { email: string; onSignOut: () => void }) {
  const [accent, setAccent] = useState<AccentId>(loadAccent);
  const [start, setStart] = useStartScreen();
  const me = useMe();
  return (
    <div className="settings-page">
      <header className="page-head">
        <div>
          <h1>설정</h1>
          <p className="page-sub">{email}</p>
        </div>
      </header>

      <section className="settings-section">
        <h2>시작 화면</h2>
        <div className="start-screen-list" role="radiogroup" aria-label="시작 화면">
          {START_SCREENS.map(s => (
            <button key={s.id} type="button" role="radio" aria-checked={s.id === start}
              className="accent-option" onClick={() => setStart(s.id)}>
              <span className="accent-name">{s.name}</span>
              <small>{s.sub}</small>
            </button>
          ))}
        </div>
      </section>

      <section className="settings-section">
        <h2>색 조합</h2>
        <div className="accent-list" role="radiogroup" aria-label="색 조합">
          {ACCENTS.map(a => (
            <button
              key={a.id}
              type="button"
              role="radio"
              aria-checked={a.id === accent}
              className="accent-option"
              onClick={() => {
                setAccent(a.id);
                saveAccent(a.id);
              }}
            >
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
    </div>
  );
}
