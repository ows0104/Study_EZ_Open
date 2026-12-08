import { useEffect, useState } from "react";
import { api } from "../api";
import type { Cohort } from "../types/account";

/** 내 학번을 저장하고 화면을 통째로 다시 연다. 받아 둔 시간표·강의·기록이 전부 앞 학번의 것이기 때문이다. */
export async function moveToCohort(cohort: string): Promise<void> {
  await api("/api/me/cohort", { method: "PUT", body: JSON.stringify({ cohort }) });
  window.location.reload();
}

/**
 * 학번 고르기. 설정 화면과 승인 대기 화면이 같이 쓴다.
 *
 * **학번이 하나뿐이면 고르기를 그리지 않는다.** 고를 것이 없고, 승인하는 사람의 학번으로 들어오면 된다.
 * 설정 줄(row)에서는 그때도 지금 학번 이름만 보인다.
 *
 * 학번은 본인이 바꾼다(2026-12-07 결정). 바꿔도 승인은 그대로이고, 앞 학번의 기록은 지워지지 않는다 —
 * 그 학번에서만 보일 뿐이다. 그래서 막는 경고는 두지 않고 한 줄로 알리기만 한다.
 */
export function CohortPicker({ current, heading, row }: {
  current: Cohort | null; heading?: string;
  /** 설정의 한 줄(이름 왼쪽, 고르기 오른쪽). 부연 문장은 두지 않는다(2026-12-08-settings-hub). */
  row?: boolean;
}) {
  const [cohorts, setCohorts] = useState<Cohort[] | null>(null);
  const [chosen, setChosen] = useState(current?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Cohort[]>("/api/cohorts").then(setCohorts).catch(() => setCohorts([]));
  }, []);

  // 설정 줄은 고를 것이 없어도 지금 학번을 보인다(사용자 2026-12-08 「일반에 학번 정보도」).
  if (!cohorts || cohorts.length < 2) {
    return row && current ? <div className="set-row"><span className="set-label">학번</span><span className="set-value">{current.label}</span></div> : null;
  }

  async function save() {
    setBusy(true);
    setError("");
    try {
      await moveToCohort(chosen);
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  const control = (
    <div className="cohort-picker-row">
      <select aria-label="학번" value={chosen} disabled={busy} onChange={(event) => setChosen(event.target.value)}>
        {current ? null : <option value="">학번을 고르세요</option>}
        {cohorts.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
      </select>
      <button type="button" disabled={busy || !chosen || chosen === current?.id} onClick={() => void save()}>
        {current ? "학번 바꾸기" : "이 학번으로"}
      </button>
    </div>
  );
  if (row) return <>
    <div className="set-row"><span className="set-label">학번</span>{control}</div>
    {error ? <p className="set-error" role="alert">{error}</p> : null}
  </>;

  return (
    <section className="settings-section cohort-picker">
      {heading ? <h2>{heading}</h2> : null}
      <div className="cohort-picker-row">
        <select aria-label="학번" value={chosen} disabled={busy} onChange={(event) => setChosen(event.target.value)}>
          {current ? null : <option value="">학번을 고르세요</option>}
          {cohorts.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
        </select>
        <button type="button" disabled={busy || !chosen || chosen === current?.id} onClick={() => void save()}>
          {current ? "학번 바꾸기" : "이 학번으로"}
        </button>
      </div>
      <p className="page-sub">
        {current
          ? "시간표·강의·학습 기록은 학번마다 따로입니다. 바꾸면 그 학번의 것이 보이고, 지금 학번의 기록은 돌아오면 그대로 있습니다."
          : "고른 학번의 운영자가 승인하면 그 학번의 시간표와 강의가 열립니다."}
      </p>
      {error ? <p className="notice is-error">{error}</p> : null}
    </section>
  );
}
