import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Session } from "@supabase/auth-js";
import { LOCAL_TEST_TOKEN } from "./localTest";
import { auth } from "./supabase";
import { Link } from "react-router-dom";
import { api } from "./api";
import { NAME_MAX, NameForm, saveName } from "./settings/NameField";
import { CohortPicker } from "./settings/CohortPicker";
import type { Cohort, Me } from "./types/account";

type AuthState = {
  session: Session | null;
  loading: boolean;
  /** 재설정 메일의 링크로 들어왔다. 새 비밀번호를 정하는 화면을 먼저 보인다. */
  recovering: boolean;
  endRecovery: () => void;
  email: string;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState>({
  session: null,
  loading: true,
  recovering: false,
  endRecovery: () => {},
  email: "",
  signOut: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [recovering, setRecovering] = useState(false);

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
    const { data } = auth.onAuthStateChange((event, next) => {
      setSession(next);
      if (event === "PASSWORD_RECOVERY") setRecovering(true);
      if (event === "SIGNED_OUT") setRecovering(false);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      session,
      loading,
      recovering,
      endRecovery: () => setRecovering(false),
      email: session?.user.email ?? "",
      signOut: async () => {
        await auth?.signOut();
      },
    }),
    [session, loading, recovering],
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
export function forgetSignupCopy(session: Session, complete: boolean): void {
  const copy = session.user.user_metadata ?? {};
  if (!complete || (!copy.name && !copy.cohort)) return;
  void auth?.updateUser({ data: { name: null, cohort: null } }).catch(() => {});
}

/** 가입 폼에서 적었는데 계정에 아직 없는 값. 없으면 null. */
export function signupCopy(session: Session, me: Me): { name?: string; cohort?: string } | null {
  const copy = session.user.user_metadata ?? {};
  const name = !me.name && typeof copy.name === "string" && copy.name.trim() ? copy.name.trim() : undefined;
  const cohort = !me.cohort && typeof copy.cohort === "string" && copy.cohort ? copy.cohort : undefined;
  return name || cohort ? { name, cohort } : null;
}

/**
 * 가입 폼에서 적은 이름·학번이 계정에 안 옮겨져 있으면 여기서 옮긴다(2026-12-30-require-name-cohort).
 * 서버가 첫 로그인 때 옮기지만(server/app/signup.py), 그 전에 계정 줄이 서 있었거나 토큰에 값이 안 실린 경우에도
 * **같은 것을 두 번 적게 하지 않으려고** 둔다. 못 옮긴 값은 화면이 다시 묻는다.
 */
export async function adoptSignupCopy(session: Session, me: Me): Promise<Me> {
  const copy = signupCopy(session, me);
  if (!copy) return me;
  let next = me;
  if (copy.name) {
    try {
      next = { ...next, name: await saveName(copy.name) };
    } catch { /* 못 쓰는 이름이면 화면이 묻는다 */ }
  }
  if (copy.cohort) {
    try {
      const saved = await api<{ cohort: Cohort }>("/api/me/cohort", { method: "PUT", body: JSON.stringify({ cohort: copy.cohort }) });
      next = { ...next, cohort: saved.cohort };
    } catch { /* 없어진 학번이면 화면이 묻는다 */ }
  }
  return next;
}

type Mode = "signin" | "signup" | "reset";

/** Supabase가 영어로 주는 오류를 화면의 말로 바꾼다. 모르는 것은 원문을 그대로 보인다. */
function explain(cause: unknown): string {
  const { code = "", message = "" } = (cause ?? {}) as { code?: string; message?: string };
  const has = (pattern: RegExp) => pattern.test(code) || pattern.test(message);
  if (has(/invalid_credentials|Invalid login credentials/i)) return "이메일 또는 비밀번호가 맞지 않습니다.";
  if (has(/email_not_confirmed|Email not confirmed/i))
    return "메일 확인이 아직 끝나지 않았습니다. 가입 확인 메일의 링크를 누른 뒤 로그인해 주세요.";
  if (has(/user_already_exists|already registered/i)) return "이미 가입된 이메일입니다. 로그인해 주세요.";
  if (has(/rate_limit|security purposes|too many/i)) return "요청이 잠시 막혔습니다. 조금 뒤에 다시 해 주세요.";
  if (has(/weak_password|Password should be/i)) return "비밀번호는 8자 이상으로 정해 주세요.";
  if (has(/same_password|should be different/i)) return "전에 쓰던 것과 다른 비밀번호로 정해 주세요.";
  if (has(/email_address_invalid|validate email|invalid format/i)) return "이메일 주소를 다시 확인해 주세요.";
  if (has(/Failed to fetch|NetworkError|Load failed/i))
    return "서버에 연결하지 못했습니다. 인터넷 연결을 확인하고 다시 해 주세요.";
  return message || "요청이 실패했습니다. 조금 뒤에 다시 해 주세요.";
}

/** 로그인 전 화면들의 틀: 로고, 카드 하나, 아래 안내 두 줄. 로그인·가입·재설정·새 비밀번호·승인 대기가 같이 쓴다. */
function Gate({ children }: { children: ReactNode }) {
  return (
    <main className="gate">
      <header className="gate-brand">
        <img src="/icon-192.png" alt="" width={56} height={56} />
        <h1>Study_EZ</h1>
      </header>
      <section className="gate-card">{children}</section>
      <p className="gate-fineprint">
        강의 자료는 로그인하고 승인받은 사람에게만 열립니다.
        <br />
        <Link to="/privacy">개인정보처리방침</Link>
      </p>
    </main>
  );
}

const STEPS = ["정보 입력", "메일 확인", "운영자 승인"];

/** 가입이 어디까지 왔는지. 가입하고도 자료가 안 열리는 까닭(메일 확인·승인)을 처음부터 보인다. */
function Steps({ now }: { now: number }) {
  return (
    <ol className="gate-steps" aria-label="가입 순서">
      {STEPS.map((label, index) => (
        <li key={label} className={index < now ? "is-done" : index === now ? "is-now" : undefined}
          aria-current={index === now ? "step" : undefined}>
          <i aria-hidden="true">{index < now ? "✓" : index + 1}</i>
          {label}
        </li>
      ))}
    </ol>
  );
}

function PasswordField({ value, onChange, fresh, aside }: {
  value: string; onChange: (value: string) => void;
  /** 새로 정하는 비밀번호인가(가입·재설정). 길이 안내가 붙고 브라우저가 새 비밀번호로 저장한다. */
  fresh?: boolean; aside?: ReactNode;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div className="gate-field">
      <div className="gate-label-row">
        <label htmlFor="password">비밀번호</label>
        {aside}
      </div>
      <div className="gate-password">
        <input id="password" type={shown ? "text" : "password"} value={value} required minLength={8}
          placeholder={fresh ? "8자 이상" : undefined} autoComplete={fresh ? "new-password" : "current-password"}
          onChange={(event) => onChange(event.target.value)} />
        <button type="button" aria-pressed={shown} onClick={() => setShown(!shown)}>{shown ? "숨기기" : "보기"}</button>
      </div>
    </div>
  );
}

/**
 * 로그인·가입·비밀번호 재설정 화면.
 *
 * 이메일과 비밀번호다. 매직링크가 화면은 더 단순하지만 **로그인할 때마다 메일이
 * 한 통씩 나간다.** Supabase 기본 발송은 시간당 몇 통이 한계라 한 학년이 쓰는
 * 사이트에서는 첫날에 막힌다. 비밀번호 방식은 가입과 재설정 때만 메일을 쓴다.
 *
 * 비번 해시도 재설정 흐름도 Supabase가 한다 — 인증을 자체 구현하지 않는다는
 * 원칙은 그대로다.
 *
 * 모양(2026-12-29 사용자 「비직관적이고, 불친절하고 안 예뻐. 대대적으로 고쳐봐」): 로그인/가입은 위의 탭으로 오가고,
 * 가입은 세 단계(정보 입력 → 메일 확인 → 운영자 승인)를 처음부터 보인다. 메일을 보낸 뒤에는 폼 대신 「메일을 확인해 주세요」가 선다.
 */
export function LoginPage() {
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [cohort, setCohort] = useState("");
  // null은 아직 받는 중. 못 받으면 빈 목록이고, 그때는 가입을 받지 않는다 — 학번 없이는 가입할 수 없다(2026-12-30-require-name-cohort).
  const [cohorts, setCohorts] = useState<Cohort[] | null>(null);
  const [busy, setBusy] = useState(false);
  // 메일을 보냈으면 폼을 내리고 다음에 할 일을 보인다.
  const [sent, setSent] = useState<"signup" | "reset" | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (mode !== "signup" || cohorts) return;
    api<Cohort[]>("/api/cohorts").then(setCohorts).catch(() => setCohorts([]));
  }, [mode, cohorts]);

  if (!auth) {
    return (
      <Gate>
        <h2 className="gate-title">로그인 설정이 없습니다</h2>
        <p className="gate-lead">
          <code>VITE_SUPABASE_URL</code>과 <code>VITE_SUPABASE_ANON_KEY</code>를 채워 주세요.
        </p>
      </Gate>
    );
  }

  function go(next: Mode) {
    setMode(next);
    setSent(null);
    setError("");
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "reset") {
        const { error: failed } = await auth!.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/`,
        });
        if (failed) throw failed;
        setSent("reset");
      } else if (mode === "signin") {
        const { error: failed } = await auth!.signInWithPassword({ email, password });
        if (failed) throw failed;
      } else {
        const { data, error: failed } = await auth!.signUp({
          email,
          password,
          // 첫 로그인 때 서버가 계정으로 옮긴다(server/app/signup.py). 확인 메일을 다른 기기에서 열어도 따라간다.
          options: { data: { name: name.trim(), cohort } },
        });
        if (failed) throw failed;
        // 이미 있는 이메일이면 Supabase는 오류 대신 identities가 빈 가짜 계정을 돌려준다. 메일은 안 나간다.
        if (data.user && data.user.identities?.length === 0) throw { code: "user_already_exists" };
        // 확인 메일이 켜져 있으면 세션이 바로 나오지 않는다. 세션이 나오면 화면이 승인 대기로 넘어간다.
        if (!data.session) setSent("signup");
      }
    } catch (cause) {
      setError(explain(cause));
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <Gate>
        {sent === "signup" ? <Steps now={1} /> : null}
        <div className="gate-done">
          <h2 className="gate-title">메일을 확인해 주세요</h2>
          <p>
            <strong>{email}</strong> 으로
            <br />
            {sent === "signup" ? "가입 확인 메일을 보냈습니다." : "비밀번호 재설정 메일을 보냈습니다."}
          </p>
          <p>
            {sent === "signup"
              ? "메일의 링크를 누르면 메일 확인이 끝납니다. 그 뒤 운영자가 승인하면 자료가 열립니다."
              : "메일의 링크를 누르면 새 비밀번호를 정할 수 있습니다."}
          </p>
          <p className="gate-hint">메일이 안 보이면 스팸함도 확인해 주세요.</p>
        </div>
        <button type="button" className="gate-secondary" onClick={() => go("signin")}>로그인 화면으로</button>
      </Gate>
    );
  }

  return (
    <Gate>
      {mode === "reset" ? (
        <>
          <h2 className="gate-title">비밀번호 재설정</h2>
          <p className="gate-lead">가입한 이메일을 적으면 새 비밀번호를 정하는 링크를 보내 드립니다.</p>
        </>
      ) : (
        <div className="gate-tabs" role="tablist" aria-label="로그인 또는 가입">
          {(["signin", "signup"] as const).map((next) => (
            <button key={next} type="button" role="tab" aria-selected={mode === next} onClick={() => go(next)}>
              {next === "signin" ? "로그인" : "가입"}
            </button>
          ))}
        </div>
      )}
      {mode === "signup" ? <Steps now={0} /> : null}

      <form onSubmit={submit}>
        <div className="gate-field">
          <label htmlFor="email">이메일</label>
          <input id="email" type="email" value={email} required autoComplete="email" placeholder="name@example.com"
            onChange={(event) => setEmail(event.target.value)} />
        </div>

        {mode === "reset" ? null : (
          <PasswordField value={password} onChange={setPassword} fresh={mode === "signup"}
            aside={mode === "signin"
              ? <button type="button" className="gate-link" onClick={() => go("reset")}>비밀번호를 잊으셨나요?</button>
              : null} />
        )}

        {mode === "signup" ? (
          <>
            <div className="gate-field">
              <label htmlFor="name">이름</label>
              <input id="name" value={name} required pattern=".*\S.*" title="이름을 적어 주세요." maxLength={NAME_MAX}
                autoComplete="name" aria-describedby="name-why" onChange={(event) => setName(event.target.value)} />
              <p id="name-why" className="gate-hint">계정이 누구 것인지 확인하는 데에만 씁니다.</p>
            </div>
            <div className="gate-field">
              <label htmlFor="cohort">학번</label>
              <select id="cohort" value={cohort} required disabled={!cohorts?.length} onChange={(event) => setCohort(event.target.value)}>
                <option value="">{cohorts ? "학번을 고르세요" : "불러오는 중…"}</option>
                {cohorts?.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
              </select>
              {cohorts?.length === 0 ? (
                <p className="gate-hint" role="alert">
                  학번 목록을 불러오지 못했습니다. 학번을 골라야 가입할 수 있습니다.{" "}
                  <button type="button" className="gate-link" onClick={() => setCohorts(null)}>다시 불러오기</button>
                </p>
              ) : null}
            </div>
          </>
        ) : null}

        {error ? <p className="gate-error" role="alert">{error}</p> : null}

        <button type="submit" className="gate-primary" disabled={busy || (mode === "signup" && !cohorts?.length)}>
          {busy ? "잠시만요…" : mode === "signin" ? "로그인" : mode === "signup" ? "가입하기" : "재설정 메일 보내기"}
        </button>
      </form>

      <p className="gate-switch">
        {mode === "signin" ? <>처음이신가요? <button type="button" className="gate-link" onClick={() => go("signup")}>가입하기</button></>
          : mode === "signup" ? <>이미 계정이 있나요? <button type="button" className="gate-link" onClick={() => go("signin")}>로그인</button></>
          : <button type="button" className="gate-link" onClick={() => go("signin")}>← 로그인으로 돌아가기</button>}
      </p>
    </Gate>
  );
}

/**
 * 재설정 메일의 링크로 들어온 사람이 새 비밀번호를 정한다.
 * 전에는 이 화면이 없어 링크를 눌러도 로그인만 되고 비밀번호는 그대로였다(2026-12-29).
 */
export function NewPassword({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const { error: failed } = await auth!.updateUser({ password });
      if (failed) throw failed;
      onDone();
    } catch (cause) {
      setError(explain(cause));
      setBusy(false);
    }
  }

  return (
    <Gate>
      <h2 className="gate-title">새 비밀번호 정하기</h2>
      <p className="gate-lead">앞으로 로그인할 때 쓸 비밀번호를 정해 주세요.</p>
      <form onSubmit={submit}>
        <PasswordField value={password} onChange={setPassword} fresh />
        {error ? <p className="gate-error" role="alert">{error}</p> : null}
        <button type="submit" className="gate-primary" disabled={busy}>{busy ? "잠시만요…" : "비밀번호 바꾸기"}</button>
      </form>
      <p className="gate-switch">
        <button type="button" className="gate-link" onClick={onDone}>지금은 바꾸지 않기</button>
      </p>
    </Gate>
  );
}

/**
 * 이름과 학번. 둘 다 적혀 있으면 적힌 값을 보이기만 하고(가입 폼에서 이미 적었다 — 두 번 묻지 않는다),
 * 빈 것이 있거나 「고치기」를 누르면 칸을 연다.
 */
function ProfileFields({ name, cohort, onNamed, approved }: {
  name: string; cohort: Cohort | null; onNamed: (name: string) => void; approved?: boolean;
}) {
  const [editing, setEditing] = useState(false);
  if (name && cohort && !editing) {
    return (
      <>
        <dl className="gate-facts">
          <div><dt>이름</dt><dd>{name}</dd></div>
          <div><dt>학번</dt><dd>{cohort.label}</dd></div>
        </dl>
        <p className="gate-switch">
          <button type="button" className="gate-link" onClick={() => setEditing(true)}>이름·학번 고치기</button>
        </p>
      </>
    );
  }
  return (
    <>
      <div className="gate-field">
        <span className="gate-label">이름</span>
        <NameForm current={name} onSaved={onNamed} autoFocus={!name} />
      </div>
      <CohortPicker current={cohort} heading="학번" must approved={approved} />
    </>
  );
}

/** 가입은 됐지만 아직 승인 전. 서버가 403 `pending_approval`을 줄 때 나온다. */
export function PendingApproval({ email, name, cohort, onNamed, onSignOut }: {
  email: string; name: string; cohort: Cohort | null; onNamed: (name: string) => void; onSignOut: () => void;
}) {
  const complete = Boolean(name && cohort);
  return (
    <Gate>
      <Steps now={2} />
      <div className="gate-done">
        <h2 className="gate-title">{complete ? "승인을 기다리고 있습니다" : "이름과 학번을 적어 주세요"}</h2>
        <p>
          <strong>{email}</strong> 으로 가입되었습니다.
          <br />
          {complete ? "운영자가 승인하면 자료가 열립니다." : "둘 다 적어야 운영자가 승인할 수 있습니다. 계정이 누구 것인지 확인하는 데에만 씁니다."}
        </p>
      </div>
      <ProfileFields name={name} cohort={cohort} onNamed={onNamed} />
      {complete
        ? <button type="button" className="gate-secondary" onClick={() => window.location.reload()}>승인됐는지 다시 확인</button>
        : null}
      <p className="gate-switch">
        <button type="button" className="gate-link" onClick={onSignOut}>로그아웃</button>
      </p>
    </Gate>
  );
}

/**
 * 승인은 됐는데 이름이나 학번이 빈 계정(이름 칸이 생기기 전에 가입한 사람). 적기 전에는 자료 화면으로 안 보낸다 —
 * 서버도 403 `profile_incomplete`로 막는다(사용자 2026-12-30 「완전히 강제」).
 */
export function ProfileRequired({ email, name, cohort, onNamed, onSignOut }: {
  email: string; name: string; cohort: Cohort | null; onNamed: (name: string) => void; onSignOut: () => void;
}) {
  return (
    <Gate>
      <div className="gate-done">
        <h2 className="gate-title">이름과 학번을 적어 주세요</h2>
        <p>
          <strong>{email}</strong>
          <br />
          적으면 바로 이어서 쓸 수 있습니다. 계정이 누구 것인지 확인하는 데에만 씁니다.
        </p>
      </div>
      <ProfileFields name={name} cohort={cohort} onNamed={onNamed} approved />
      <p className="gate-switch">
        <button type="button" className="gate-link" onClick={onSignOut}>로그아웃</button>
      </p>
    </Gate>
  );
}
