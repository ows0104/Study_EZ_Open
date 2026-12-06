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
  /** 단계 번호(강의 패널의 예습 → 복습 → 족보). 자료가 없는 칸에서는 안 준다. */
  step?: number;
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
  const other = summary.otherItems + summary.unknownItems;
  return (
    <section className={`panel-group is-jokbo${step ? " is-step" : ""}`}>
      <h3 className="panel-group-head">
        {step ? <i className="panel-step-num" aria-hidden="true">{step}</i> : null}
        <span>족보</span>
        {step ? <span className="panel-step-when">시험 전</span> : null}
        {summary.audience === "admin" ? <em className="jokbo-admin-tag">관리자만</em> : null}
        <span className="panel-group-state">{summary.items}문제</span>
      </h3>
      <div className="step-row">
        <Link className="action-button is-quiz is-jokbo" to={jokboHref(eventId)}>
          ▶ 족보 퀴즈
        </Link>
        {/* 같은 교수·다른 교수는 따로 한 줄이었다. 단추 옆 조용한 글로 옮겼다. */}
        <span className="step-note">같은 교수 <b>{summary.sameItems}</b> · 다른 교수 <b>{other}</b></span>
      </div>
    </section>
  );
}
