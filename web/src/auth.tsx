import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Session } from "@supabase/auth-js";
import { LOCAL_TEST_TOKEN } from "./localTest";
import { auth } from "./supabase";
import { Link } from "react-router-dom";
import { api } from "./api";
import { NAME_MAX, NAME_WHY, NameForm } from "./settings/NameField";
import { CohortPicker } from "./settings/CohortPicker";
import type { Cohort } from "./types/account";

type AuthState = {
  session: Session | null;
  loading: boolean;
  email: string;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState>({
  session: null,
  loading: true,
  email: "",
  signOut: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (LOCAL_TEST_TOKEN) {
      // 서버가 local-test 모드일 때만 통하는 갈래다. 배포에서는 이 값이 없다.
      setSession({ user: { email: "local-test" } } as Session);
      setLoading(false);
      return;
    }
    if (!auth) {
      setLoading(false);
      return;
    }
    auth.getSession().then(({ data }) => {
      setSession(data.session);
      setLoading(false);
    });
    const { data } = auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      session,
      loading,
      email: session?.user.email ?? "",
      signOut: async () => {
        await auth?.signOut();
      },
    }),
    [session, loading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

/**
 * 가입 폼의 이름·학번이 계정으로 옮겨졌으면 Supabase 쪽 사본을 지운다(2026-12-29-signup-form).
 * 남겨 두면 회원 탈퇴 때 이름이 다 지워지지 않는다. 실패하면 다음에 열 때 다시 한다.
 */
export function forgetSignupCopy(session: Session, savedName: string): void {
  if (!savedName || !session.user.user_metadata?.name) return;
  void auth?.updateUser({ data: { name: null, cohort: null } }).catch(() => {});
}

type Mode = "signin" | "signup" | "reset";

const LABELS: Record<Mode, string> = {
  signin: "로그인",
  signup: "가입",
  reset: "비밀번호 재설정",
};

/**
 * 로그인 화면.
 *
 * 이메일과 비밀번호다. 매직링크가 화면은 더 단순하지만 **로그인할 때마다 메일이
 * 한 통씩 나간다.** Supabase 기본 발송은 시간당 몇 통이 한계라 한 학년이 쓰는
 * 사이트에서는 첫날에 막힌다. 비밀번호 방식은 가입과 재설정 때만 메일을 쓴다.
 *
 * 비번 해시도 재설정 흐름도 Supabase가 한다 — 인증을 자체 구현하지 않는다는
 * 원칙은 그대로다.
 */
export function LoginPage() {
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [cohort, setCohort] = useState("");
  // null은 아직 받는 중. 못 받으면 빈 목록이고, 그때는 학번 없이 가입시킨다(승인하는 사람이 자기 학번으로 들인다).
  const [cohorts, setCohorts] = useState<Cohort[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (mode !== "signup" || cohorts) return;
    api<Cohort[]>("/api/cohorts").then(setCohorts).catch(() => setCohorts([]));
  }, [mode, cohorts]);

  if (!auth) {
    return (
      <main className="gate">
        <h1>Study_EZ</h1>
        <p className="gate-note">
          로그인 설정이 없습니다. <code>VITE_SUPABASE_URL</code>과 <code>VITE_SUPABASE_ANON_KEY</code>를
          채워 주세요.
        </p>
      </main>
    );
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (mode === "reset") {
        const { error: failed } = await auth!.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/`,
        });
        if (failed) throw failed;
        setMessage("재설정 메일을 보냈습니다. 메일의 링크로 새 비밀번호를 정해 주세요.");
      } else if (mode === "signin") {
        const { error: failed } = await auth!.signInWithPassword({ email, password });
        if (failed) throw failed;
      } else {
        const { data, error: failed } = await auth!.signUp({
          email,
          password,
          // 첫 로그인 때 서버가 계정으로 옮긴다(server/app/signup.py). 확인 메일을 다른 기기에서 열어도 따라간다.
          options: { data: { name: name.trim(), ...(cohort ? { cohort } : {}) } },
        });
        if (failed) throw failed;
        // 확인 메일이 켜져 있으면 세션이 바로 나오지 않는다.
        setMessage(
          data.session
            ? "가입했습니다. 관리자 승인을 기다려 주세요."
            : "가입 확인 메일을 보냈습니다. 링크를 누른 뒤 로그인해 주세요.",
        );
      }
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="gate">
      <h1>Study_EZ</h1>
      <form onSubmit={submit}>
        <label htmlFor="email">이메일</label>
        <input
          id="email"
          type="email"
          value={email}
          required
          autoComplete="email"
          onChange={(event) => setEmail(event.target.value)}
        />

        {mode === "reset" ? null : (
          <>
            <label htmlFor="password">비밀번호</label>
            <input
              id="password"
              type="password"
              value={password}
              required
              minLength={8}
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              onChange={(event) => setPassword(event.target.value)}
            />
          </>
        )}

        {mode === "signup" ? (
          <>
            <label htmlFor="name">이름</label>
            <input
              id="name"
              value={name}
              required
              pattern=".*\S.*"
              title="이름을 적어 주세요."
              maxLength={NAME_MAX}
              autoComplete="name"
              aria-describedby="name-why"
              onChange={(event) => setName(event.target.value)}
            />
            <p id="name-why" className="gate-hint">계정이 누구 것인지 확인하는 데에만 씁니다.</p>
            {cohorts?.length === 0 ? null : (
              <>
                <label htmlFor="cohort">학번</label>
                <select id="cohort" value={cohort} required onChange={(event) => setCohort(event.target.value)}>
                  <option value="">{cohorts ? "학번을 고르세요" : "불러오는 중…"}</option>
                  {cohorts?.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
                </select>
              </>
            )}
          </>
        ) : null}

        <button type="submit" disabled={busy}>
          {busy ? "잠시만요…" : LABELS[mode]}
        </button>

        {error ? <p className="gate-error">{error}</p> : null}
        {message ? <p className="gate-note">{message}</p> : null}
      </form>

      <div className="gate-switch">
        {(["signin", "signup", "reset"] as Mode[])
          .filter((next) => next !== mode)
          .map((next) => (
            <button
              key={next}
              className="is-quiet"
              onClick={() => {
                setMode(next);
                setError("");
                setMessage("");
              }}
            >
              {LABELS[next]}
            </button>
          ))}
      </div>

      <p className="gate-fineprint">
        강의 자료는 로그인하고 승인받은 사람에게만 열립니다. <Link to="/privacy">개인정보처리방침</Link>
      </p>
    </main>
  );
}

/** 가입은 됐지만 아직 승인 전. 서버가 403 `pending_approval`을 줄 때 나온다. */
export function PendingApproval({ email, name, cohort, onNamed, onSignOut }: {
  email: string; name: string; cohort: Cohort | null; onNamed: (name: string) => void; onSignOut: () => void;
}) {
  return (
    <main className="gate">
      <h1>Study_EZ</h1>
      <p className="gate-note">
        <strong>{email}</strong> 으로 가입되었습니다.
        <br />
        {name ? "관리자 승인 뒤에 자료가 보입니다." : NAME_WHY}
      </p>
      {/* 새로 가입한 사람은 가입 폼에서 이미 적었다. 그 전에 가입했거나 값이 안 넘어온 사람이 여기서 적는다.
          이름은 운영자만 본다. 이메일만으로는 누구인지 알 수 없어서 받는다(2026-12-17-signup-name). */}
      <NameForm current={name} onSaved={onNamed} autoFocus={!name} />
      {/* 학번이 둘 이상이면 여기서 고른다. 고른 학번의 운영자 목록에 이 계정이 뜬다. */}
      <CohortPicker current={cohort} />
      <button className="is-quiet" onClick={onSignOut}>
        로그아웃
      </button>
    </main>
  );
}
