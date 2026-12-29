import { useState, type FormEvent } from "react";
import { api } from "../api";
import { rememberName } from "../firstScreen";

/** 서버(`server/app/models/accounts.py`의 NAME_MAX)와 같은 길이. */
export const NAME_MAX = 40;

/** 내 이름을 저장한다. 서버가 다듬은 값(앞뒤 공백 제거)을 돌려준다. */
export async function saveName(name: string): Promise<string> {
  const saved = await api<{ name: string }>("/api/me/name", { method: "PUT", body: JSON.stringify({ name }) });
  rememberName(saved.name);
  return saved.name;
}

/**
 * 이름 한 칸과 저장 단추(2026-12-17-signup-name). 승인 대기 화면·이름과 학번 적기 화면·설정의 계정 줄이 같이 쓴다.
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
