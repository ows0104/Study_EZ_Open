import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { moveToCohort } from "../settings/CohortPicker";
import type { AdminCohort } from "../types/account";

/**
 * 학번.
 *
 * 운영자에게는 자기 학번 한 줄이 오고, 여기서 하는 일은 **자동 Main-Quiz 스위치** 하나다 —
 * 새 필기가 올라오면 출제를 스스로 요청할지. 새 학번은 꺼진 채 시작한다.
 *
 * 플랫폼 관리자에게는 모든 학번이 온다. 학번을 열고, 이름을 바꾸고, 러너 토큰을 내고,
 * 「이 학번 보기」로 내 계정의 학번을 옮겨 그 학번의 관리 화면을 본다(보는 학번을 따로 두지 않는다).
 *
 * **러너 토큰은 낸 그 자리에서 한 번만 보인다.** 서버에는 해시만 남는다. 다시 내면 앞의 토큰은 죽고,
 * 그 학번의 러너는 새 토큰을 프로필의 토큰 파일에 넣을 때까지 멈춘다.
 */
export function CohortsTab({ platform }: { platform: boolean }) {
  const [rows, setRows] = useState<AdminCohort[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [issued, setIssued] = useState<{ id: string; token: string } | null>(null);
  const [newId, setNewId] = useState("");
  const [newLabel, setNewLabel] = useState("");

  const load = useCallback(() => {
    api<AdminCohort[]>("/api/admin/cohorts")
      .then((next) => { setRows(next); })
      .catch((cause: Error) => setError(cause.message));
  }, []);
  useEffect(load, [load]);

  async function run(key: string, work: () => Promise<void>) {
    setBusy(key);
    setError("");
    try {
      await work();
      load();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy("");
    }
  }

  const setAuto = (row: AdminCohort) => run(row.id, async () => {
    await api(`/api/admin/cohorts/${row.id}/auto-main-quiz`, { method: "PUT", body: JSON.stringify({ on: !row.autoMainQuiz }) });
  });

  const rename = (row: AdminCohort) => {
    const label = window.prompt("화면에 보일 학번 이름", row.label)?.trim();
    if (!label || label === row.label) return;
    void run(row.id, async () => {
      await api(`/api/admin/cohorts/${row.id}`, { method: "PUT", body: JSON.stringify({ label }) });
    });
  };

  const issue = (row: AdminCohort) => {
    if (row.runnerToken === "issued" && !window.confirm(
      `「${row.label}」의 러너 토큰을 다시 냅니다. 지금 토큰은 바로 죽고, 그 학번의 러너는 새 토큰을 넣을 때까지 멈춥니다.`)) return;
    void run(row.id, async () => {
      const made = await api<{ id: string; token: string }>(`/api/admin/cohorts/${row.id}/runner-token`, { method: "POST" });
      setIssued({ id: made.id, token: made.token });
    });
  };

  const add = () => {
    const id = newId.trim();
    const label = newLabel.trim() || id;
    if (!window.confirm(`학번 「${label}」(키 ${id})을 엽니다. 키는 나중에 바꿀 수 없고 학번은 지울 수 없습니다.`)) return;
    void run("new", async () => {
      await api("/api/admin/cohorts", { method: "POST", body: JSON.stringify({ id, label }) });
      setNewId("");
      setNewLabel("");
    });
  };

  if (!rows) return error ? <p className="notice is-error">{error}</p> : <p className="notice">불러오는 중…</p>;

  return (
    <section className="admin-cohorts">
      {error ? <p className="notice is-error">{error}</p> : null}
      {issued ? (
        <div className="notice">
          <p>
            <strong>{rows.find((row) => row.id === issued.id)?.label ?? issued.id}</strong>의 러너 토큰입니다.
            {" "}<strong>지금 한 번만 보입니다.</strong> 그 학번 러너의 토큰 파일(runner-profile.json의 tokenFile)에 넣으세요.
          </p>
          <p><code style={{ wordBreak: "break-all" }}>{issued.token}</code></p>
          <button type="button" onClick={() => void navigator.clipboard.writeText(issued.token)}>복사</button>
          {" "}
          <button type="button" className="is-quiet" onClick={() => setIssued(null)}>넣었습니다 — 닫기</button>
        </div>
      ) : null}
      <table className="admin-table">
        <thead>
          <tr>
            <th>학번</th>
            <th>사람</th>
            <th>운영자</th>
            <th title="새 필기가 올라오면 Main-Quiz 출제를 스스로 요청한다">자동 Main-Quiz</th>
            <th>러너</th>
            {platform ? <th /> : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td>
                {row.label} <small>{row.id}</small>
                {row.mine ? <span className="tag is-ok">지금 보는 학번</span> : null}
              </td>
              <td>{row.people}명</td>
              <td>{row.operators.length ? row.operators.join(", ") : <small>없음</small>}</td>
              <td>
                <button type="button" disabled={busy === row.id} aria-pressed={row.autoMainQuiz} onClick={() => void setAuto(row)}>
                  {row.autoMainQuiz ? "켜짐 — 끄기" : "꺼짐 — 켜기"}
                </button>
              </td>
              <td>
                {row.runnerToken === "environment" ? "서버 설정의 토큰"
                  : row.runnerToken === "issued" ? "토큰 발급됨" : "토큰 없음"}
                <br />
                <small>{row.runnerSeenAt ? `마지막 응답 ${seenLabel(row.runnerSeenAt)}` : "응답한 적 없음"}</small>
              </td>
              {platform ? (
                <td className="admin-cohorts-actions">
                  {row.mine ? null : (
                    <button type="button" disabled={Boolean(busy)} title="내 계정의 학번을 이 학번으로 옮긴다"
                      onClick={() => void run(row.id, () => moveToCohort(row.id))}>
                      이 학번 보기
                    </button>
                  )}
                  <button type="button" className="is-quiet" disabled={busy === row.id} onClick={() => rename(row)}>이름</button>
                  {row.runnerToken === "environment" ? null : (
                    <button type="button" className="is-quiet" disabled={busy === row.id} onClick={() => issue(row)}>
                      {row.runnerToken === "issued" ? "토큰 다시 내기" : "러너 토큰 내기"}
                    </button>
                  )}
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>

      {platform ? (
        <form className="notice-editor-row" onSubmit={(event) => { event.preventDefault(); add(); }}>
          <input value={newId} onChange={(event) => setNewId(event.target.value)} placeholder="키 (영문·숫자 16자까지)"
            aria-label="새 학번 키" maxLength={16} pattern="[A-Za-z0-9]{1,16}" />
          <input value={newLabel} onChange={(event) => setNewLabel(event.target.value)} placeholder="화면에 보일 이름"
            aria-label="새 학번 이름" maxLength={64} />
          <button type="submit" disabled={busy === "new" || !/^[A-Za-z0-9]{1,16}$/.test(newId.trim())}>학번 열기</button>
        </form>
      ) : null}
      {platform ? (
        <p className="page-sub">
          학번을 연 뒤 할 일: 러너 토큰 내기 → 그 학번 러너의 프로필에 넣기 → 시간표 넣기(서버 명령) →
          「이 학번 보기」로 옮겨 가서 계정 탭에서 운영자 세우기.
        </p>
      ) : null}
    </section>
  );
}

function seenLabel(iso: string): string {
  const when = new Date(iso);
  return Number.isNaN(when.getTime()) ? iso : when.toLocaleString("ko-KR", { dateStyle: "short", timeStyle: "short" });
}
