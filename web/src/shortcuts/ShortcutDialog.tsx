import { useOpenSettings } from "../settings/layer";
import { keyLabel, type Phase, type ShortcutContext } from "./catalog";

/** 버튼 옆의 키 표시. 지정한 키가 없으면 아무것도 그리지 않는다. */
export function Keys({ keys, max = 1 }: { keys: readonly string[] | undefined; max?: number }) {
  if (!keys?.length) return null;
  return <kbd>{keys.slice(0, max).map(keyLabel).join(" / ")}</kbd>;
}

/**
 * 풀이 화면의 「단축키」 버튼. 단축키는 설정에서 바꾼다(2026-12-08-settings-hub) — 이 상황·면을 고른 채 설정을 열고,
 * 설정의 뒤로가기로 지금 문항 그대로 돌아온다. 설정이 떠 있는 동안 타이머는 멈춘다(bank/quizTimer.ts).
 */
export function ShortcutButton({ context, phase, className = "pill-button", disabled }: {
  context: ShortcutContext; phase: Phase; kinds?: readonly string[]; className?: string; disabled?: boolean;
}) {
  const openSettings = useOpenSettings();
  return <button type="button" className={className} disabled={disabled}
    onClick={() => openSettings({ settingsSection: "shortcuts", settingsShortcut: { context, phase } })}>단축키</button>;
}
