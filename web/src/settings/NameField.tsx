import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { rememberName } from "../firstScreen";
import { useFlagPreference } from "../preferences";

/** 서버(`server/app/models/accounts.py`의 NAME_MAX)와 같은 길이. */
export const NAME_MAX = 40;

const NAME_SAVED = "studyez:name-saved";

/** 이름을 왜 받는지. 안내 띠와 승인 대기 화면이 같은 문장을 쓴다(사용자 2026-12-29 「부담을 덜도록」). */
export const NAME_WHY = "이름을 적어 주세요. 계정이 누구 것인지 확인하는 데에만 씁니다.";

/** 내 이름을 저장한다. 서버가 다듬은 값(앞뒤 공백 제거)을 돌려준다. */
export async function saveName(name: string): Promise<string> {
  const saved = await api<{ name: string }>("/api/me/name", { method: "PUT", body: JSON.stringify({ name }) });
  rememberName(saved.name);
  // 설정에서 적어도 아래 화면의 안내 띠가 바로 사라지게 알린다.
  window.dispatchEvent(new CustomEvent(NAME_SAVED, { detail: saved.name }));
  return saved.name;
}

/**
 * 이름 한 칸과 저장 단추(2026-12-17-signup-name). 승인 대기 화면·설정의 계정 줄·이름 안내 띠가 같이 쓴다.
 *
 * **이름은 운영자만 본다.** 가입 승인 때 이메일만으로는 누구인지 알 수 없어서 받는다.
 * 다른 학생에게 보이는 화면에는 쓰지 않는다.
 */
export function NameForm({ current, onSaved, className, autoFocus }: {
  current: string; onSaved?: (name: string) => void; className?: string; autoFocus?: boolean;
}) {
  const [saved, setSaved] = useState(current);
  const [value, setValue] = useState(current);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const typed = value.trim();

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!typed || typed === saved) return;
    setBusy(true);
    setError("");
    try {
      const name = await saveName(typed);
      setSaved(name);
      setValue(name);
      onSaved?.(name);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={`name-form${className ? ` ${className}` : ""}`} onSubmit={(event) => void submit(event)}>
      <div className="name-form-row">
        <input aria-label="이름" value={value} maxLength={NAME_MAX} placeholder="이름" autoComplete="name"
          autoFocus={autoFocus} disabled={busy} onChange={(event) => setValue(event.target.value)} />
        <button type="submit" disabled={busy || !typed || typed === saved}>{saved ? "고치기" : "저장"}</button>
      </div>
      {error ? <p className="name-form-error" role="alert">{error}</p> : null}
    </form>
  );
}

/** 「나중에」를 눌렀는가. 계정에 남긴다 — 다른 브라우저에서 다시 묻지 않게. */
const LATER_KEY = "studyez:name-ask-later";

/**
 * 이름을 안 적은 채 쓰고 있는 사람에게 한 번 묻는 띠. 이름 칸이 생기기 전에 가입한 사람이 본다.
 *
 * **막지 않는다**(사용자 2026-12-17 「기존 이용자는 강제하지 말고」). 「나중에」를 누르면 다시 안 뜨고,
 * 이름은 설정 → 계정에서 언제든 적는다.
 */
export function NameAsk({ onSaved }: { onSaved: (name: string) => void }) {
  const [later, setLater] = useFlagPreference(LATER_KEY, false);
  // 이 띠의 칸이 아니라 설정 → 계정에서 적은 경우에도 닫힌다.
  useEffect(() => {
    const heard = (event: Event) => onSaved((event as CustomEvent<string>).detail);
    window.addEventListener(NAME_SAVED, heard);
    return () => window.removeEventListener(NAME_SAVED, heard);
  }, [onSaved]);
  if (later) return null;
  return (
    <aside className="name-ask" aria-label="이름 적기">
      <p>{NAME_WHY}</p>
      <NameForm current="" />
      <button type="button" className="is-quiet" onClick={() => setLater(true)}>나중에</button>
    </aside>
  );
}
