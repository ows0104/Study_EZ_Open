import { Link } from "react-router-dom";
import { jokboHref } from "../links";
import { useJokboSummary } from "./jokboSummaries";

/**
 * 강의 패널의 「족보」 칸(2026-11-13 사용자 지시).
 *
 * **시간표 칸에 붙는다.** 올해 필기가 아직 없어 강의(Lecture)가 없는 칸에서도 족보는 있다.
 *
 * 2026-12-09(jokbo-panel-instant, 사용자 「족보가 일시적으로 없었다가 생겨… 붙어있지 않다면 비활성화」):
 * 요약은 캘린더가 미리 받아 둔 것(`jokboSummaries.ts`)으로 처음부터 그린다. 강의 단계 줄(`step`)에서는
 * 칸이 늘 서고, 족보가 없거나 아직 모르면 「▶ 풀기」가 비활성이다. 자료가 없는 칸(시험·행사 등)에서는
 * 족보가 있을 때만 선다.
 */
export function JokboAction({ eventId, step }: {
  eventId: string;
  /**
   * 강의 패널의 단계 줄에 맞춰 선다. 수업 바로 뒤, 복습 앞의 2번 묶음이다
   * (2026-12-06 사용자: 예습 대화 → 예습 퀴즈 → 수업 → 족보 → 복습 퀴즈 → 복습 대화).
   */
  step?: boolean;
}) {
  const summary = useJokboSummary(eventId);

  if (!summary && !step) return null;
  return (
    <section className={`panel-group is-jokbo${step ? " is-step" : ""}`}>
      <h3 className="panel-group-head">
        <span>족보</span>
        {summary?.audience === "admin" ? <em className="jokbo-admin-tag">관리자만</em> : null}
        {step || !summary ? null : <span className="panel-group-state">{summary.items}문제</span>}
      </h3>
      <div className="step-row">
        {summary ? (
          <Link className="action-button is-quiz is-jokbo" to={jokboHref(eventId)}>
            {step ? "▶ 풀기" : "▶ 족보 퀴즈"}
          </Link>
        ) : (
          <span className="action-button is-quiz is-jokbo is-disabled" aria-disabled="true"
            title={summary === null ? "이 강의에 붙은 족보가 없습니다." : "족보를 확인하는 중…"}>▶ 풀기</span>
        )}
      </div>
    </section>
  );
}
