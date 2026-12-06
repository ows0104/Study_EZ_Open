import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import { jokboHref } from "../links";
import type { JokboSummary } from "../types/jokbo";

/**
 * 강의 패널의 「족보」 칸(2026-11-13 사용자 지시).
 *
 * **시간표 칸에 붙는다.** 올해 필기가 아직 없어 강의(Lecture)가 없는 칸에서도 족보는 있다.
 * 족보가 없는 칸(404)에서는 칸 자체를 그리지 않는다.
 */
export function JokboAction({ eventId, step }: {
  eventId: string;
  /**
   * 강의 패널의 단계 줄에 맞춰 선다. **번호는 없다** — 복습 퀴즈와 족보 사이에는 순서가 없다
   * (2026-12-06 사용자 「족보와 복습 퀴즈는 순서가 없긴해. 나는 족보를 먼저 풀어」).
   */
  step?: boolean;
}) {
  const [summary, setSummary] = useState<JokboSummary | null>(null);

  useEffect(() => {
    let alive = true;
    setSummary(null);
    api<JokboSummary>(`/api/jokbo/events/${encodeURIComponent(eventId)}/summary`)
      .then(got => { if (alive) setSummary(got); })
      .catch((cause: unknown) => {
        // 없음(404)은 조용히 — 족보가 없는 칸이 대부분이다.
        if (!(cause instanceof ApiError && cause.status === 404)) console.warn("jokbo summary", cause);
      });
    return () => { alive = false; };
  }, [eventId]);

  if (!summary) return null;
  return (
    <section className={`panel-group is-jokbo${step ? " is-step is-side" : ""}`}>
      <h3 className="panel-group-head">
        {step ? <i className="panel-step-num" aria-hidden="true" /> : null}
        <span>족보</span>
        {step ? <span className="panel-step-when">언제든</span> : null}
        {summary.audience === "admin" ? <em className="jokbo-admin-tag">관리자만</em> : null}
        <span className="panel-group-state">{summary.items}문제</span>
      </h3>
      <div className="step-row">
        <Link className="action-button is-quiz is-jokbo" to={jokboHref(eventId)}>
          ▶ 족보 퀴즈
        </Link>
      </div>
    </section>
  );
}
