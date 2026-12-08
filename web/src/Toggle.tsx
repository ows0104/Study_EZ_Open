import type { ReactNode } from "react";

/**
 * 사이트의 켜짐/꺼짐 스위치는 전부 이것 하나다(2026-12-08 사용자 「모든 스위치는 전부 토글로」,
 * docs/changes/2026-12-08-account-switches). 체크박스나 눌린 모양 버튼으로 스위치를 따로 만들지 않는다.
 *
 * 값은 계정마다 남아야 한다. 화면이 정하는 스위치는 `useFlagPreference`(src/preferences.ts)에서 받고,
 * 서버 계산을 바꾸는 스위치(Optional 제외·오늘 학습의 선행 문항)는 그 기능의 계정별 API 값을 넘긴다.
 * 모양은 `.toggle`(styles/base.css) 하나다. className은 놓인 자리의 글자 크기·여백만 맞춘다.
 */
export function Toggle({ checked, onChange, children, className, disabled, title, keys }: {
  checked: boolean;
  onChange: (next: boolean) => void;
  children: ReactNode;
  className?: string;
  disabled?: boolean;
  title?: string;
  /** aria-keyshortcuts에 실을 키. */
  keys?: string;
}) {
  return <button type="button" role="switch" aria-checked={checked} disabled={disabled} title={title} aria-keyshortcuts={keys}
    className={`toggle${className ? ` ${className}` : ""}`} onClick={() => onChange(!checked)}>{children}<i aria-hidden="true" /></button>;
}
