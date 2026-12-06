import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { UsageActivityCatalog, UsageActivityDefinition, UsageActivityMetric, UsageBoard, UsageDetail, UsageRow, UsageFileRequest } from "../types/account";

const FILES: Record<string, string> = {
  notes_prev: "작년 필기", notes_current: "올해 필기", pre_apkg: "예습덱", main_apkg: "복습덱", jokbo: "족보",
};
const NO_RECORD = <span className="usage-empty">기록 없음</span>;

type Sort = "count" | "people";

/** 한 행동을 이 기간에 한 사람들. 많이 한 사람이 먼저다. */
type Tally = { action: UsageActivityDefinition; total: number; doers: { row: UsageRow; count: number }[] };

/**
 * **어떤 행동을 많이 했는가가 먼저 온다**(2026-12-05 관리자 지시 — 「사람들이 어떤 행동을
 * 많이 했는지를 보고 싶어」). 그 전에는 사람마다 한 줄에 서른 가지 행동이 글로 늘어서
 * 있어서, 무엇이 많이 쓰이는지는 줄을 다 읽고 머리로 더해야 나왔다.
 *
 *     위   많이 한 행동 — 행동마다 막대 하나. 누르면 누가 했는지
 *     아래 사람별 — 사람마다 가장 많이 한 행동 셋. 누르면 전부와 강의별 내역
 *
 * 행동마다 세는 단위가 다르다(강의·문항·작업). 막대는 그 수를 그대로 견주므로 단위를
 * 수 옆에 늘 적는다. 단위가 달라 견주기 어려우면 「사람 수 순」으로 바꿔 본다.
 * 이 수들을 학습량으로 합산하지 않는다.
 */
export function UsageTab() {
  const [board, setBoard] = useState<UsageBoard | null>(null);
  const [picked, setPicked] = useState("block");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [sort, setSort] = useState<Sort>("count");
  const [skipAdmins, setSkipAdmins] = useState(false);
  const [openAction, setOpenAction] = useState("");
  const [openId, setOpenId] = useState("");
  const [detail, setDetail] = useState<UsageDetail | null>(null);
  const [detailError, setDetailError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setError("");
    setLoading(true);
    // 기간을 바꾸는 동안 앞 기간의 표를 그대로 둔다(흐리게). 지우면 화면이 7초쯤 빈다.
    api<UsageBoard>(`/api/admin/usage?window=${picked}`)
      .then((data) => { if (!cancelled) setBoard(data); })
      .catch((cause: Error) => { if (!cancelled) setError(cause.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [picked]);

  useEffect(() => {
    let cancelled = false;
    setDetail(null);
    setDetailError("");
    if (openId) {
      api<UsageDetail>(`/api/admin/usage/${openId}`)
        .then((data) => { if (!cancelled) setDetail(data); })
        .catch((cause: Error) => { if (!cancelled) setDetailError(cause.message); });
    }
    return () => { cancelled = true; };
  }, [openId]);

  const users = useMemo(
    () => (board?.users ?? []).filter((row) => !skipAdmins || !row.isAdmin), [board, skipAdmins]);
  const tallies = useMemo(() => tally(board, users, sort), [board, users, sort]);
  const done = tallies.filter((item) => item.total > 0);
  const unused = tallies.filter((item) => item.total === 0);
  const top = Math.max(1, ...done.map((item) => (sort === "count" ? item.total : item.doers.length)));
  const active = users.filter(hasActivity).length;
  const stale = Boolean(board) && loading;

  return (
    <section className={`admin-usage${stale ? " is-stale" : ""}`}>
      <nav className="admin-window" aria-label="기간">
        {(board?.windows ?? [{ key: "block", label: "이번 블럭" }]).map((choice) => (
          <button key={choice.key} className={choice.key === picked ? "is-active" : ""}
            onClick={() => setPicked(choice.key)}>{choice.label}</button>
        ))}
        <label className="usage-check">
          <input type="checkbox" checked={skipAdmins} onChange={(event) => setSkipAdmins(event.target.checked)} />
          관리자 빼고 보기
        </label>
      </nav>
      {error ? <p className="notice is-error">{error}</p> : null}
      {!board && !error ? <p className="notice">불러오는 중…</p> : null}
      {board ? <>
        <p className="admin-summary">
          {board.window.label} · {dateSpan(board.window.from, board.window.to)} · 쓴 사람 <strong>{active}명</strong> / {users.length}명
          {stale ? " · 바꾼 기간을 불러오는 중…" : ""}
        </p>

        <div className="usage-head">
          <h2 className="admin-section">많이 한 행동</h2>
          <span className="admin-window" role="group" aria-label="순서">
            <button className={sort === "count" ? "is-active" : ""} onClick={() => setSort("count")}>횟수 순</button>
            <button className={sort === "people" ? "is-active" : ""} onClick={() => setSort("people")}>사람 수 순</button>
          </span>
        </div>
        {done.length ? <ol className="usage-rank">
          {done.map((item) => {
            const isOpen = openAction === item.action.key;
            const size = sort === "count" ? item.total : item.doers.length;
            return <li key={item.action.key}>
              <button className="usage-rank-row" aria-expanded={isOpen}
                onClick={() => setOpenAction(isOpen ? "" : item.action.key)}>
                <span className="usage-rank-label">{item.action.label}</span>
                <span className="usage-bar"><i style={{ width: `${Math.max(1, (size / top) * 100)}%` }} /></span>
                <span className="usage-rank-num"><b>{item.total.toLocaleString("ko-KR")}</b>{item.action.summaryUnit}</span>
                <span className="usage-rank-people">{item.doers.length}명</span>
              </button>
              {isOpen ? <ul className="usage-doers">
                {item.doers.map(({ row, count }) => <li key={row.id}>
                  <span className="usage-rank-label">{row.email || row.id}</span>
                  <span className="usage-bar is-soft"><i style={{ width: `${Math.max(1, (count / item.doers[0].count) * 100)}%` }} /></span>
                  <span className="usage-rank-num"><b>{count.toLocaleString("ko-KR")}</b>{item.action.summaryUnit}</span>
                </li>)}
              </ul> : null}
            </li>;
          })}
        </ol> : <p className="notice">이 기간에 남은 행동 기록이 없습니다.</p>}
        {unused.length ? <details className="usage-fold">
          <summary>이 기간에 아무도 안 한 행동 {unused.length}가지</summary>
          <p>{unused.map((item) => item.action.label).join(" · ")}</p>
        </details> : null}

        <h2 className="admin-section">사람별</h2>
        <div className="usage-scroll">
          <table className="admin-table usage-people">
            <thead><tr><th>이메일</th><th>마지막 활동</th><th>이 기간에 많이 한 행동</th></tr></thead>
            <tbody>{users.map((row) => <UserRows key={row.id} row={row} now={new Date(board.now)} catalog={board}
              isOpen={openId === row.id} detail={openId === row.id && detail?.user.id === row.id ? detail : null}
              detailError={openId === row.id ? detailError : ""}
              onToggle={() => setOpenId((current) => current === row.id ? "" : row.id)} />)}</tbody>
          </table>
        </div>

        <details className="usage-fold">
          <summary>숫자 읽는 법</summary>
          <p>
            대화 만들기·링크 저장, 링크 열기, 자료 첨부·받기는 해당 기간에 마지막 기록이 있는 <b>강의 수</b>, 퀴즈는 웹에서 평가한 <b>문항 수</b>입니다.
            자료 첨부·받기는 자료를 받은 목적별로 셉니다. ‘예습/복습 대화 만들기 — 첨부’는 대화 만들기를 눌러 필기·족보를 확장에 넘긴 강의이며,
            같은 강의가 여러 목적에 들어갈 수 있습니다. 이메일을 누르면 전체 기간의 횟수와 시각이 보입니다.
          </p>
          <p>
            대화 만들기는 버튼을 누른 시도, 링크 저장은 현재 남아 있는 주소입니다. 외부 AI의 생성 완료·열람 완료를 뜻하지 않습니다. 링크 열기는 사이트에서 누른 기록만 남으며,
            외부 AI에서 읽거나 안키에서 푼 내용은 알 수 없습니다. 예습 링크 기록의 최초 시각: {dateOnly(board.opensSince)}.
            공통 예습 대화 만들기·복습 대화 만들기·복습 링크 열기는 2026-11-18 이후 기록만 있습니다. 관리자가 만든 공통 대화는 만든 사람의 개인 예습 링크로도 저장됩니다.
            자료 요청은 전송·첨부 완료를 뜻하지 않습니다. 목적을 모르는 것은 2026-11-02 목적 구분 전의 요청뿐이며 ‘목적 기록 전 요청’으로 따로 보입니다.
          </p>
        </details>
      </> : null}
    </section>
  );
}

function amount(metric: UsageActivityMetric | undefined): number {
  return metric?.count ?? 0;
}

function hasActivity(row: UsageRow): boolean {
  return Object.values(row.activities).some((metric) => metric.count > 0 || (metric.grades ?? 0) > 0);
}

/** 행동마다 합계와 한 사람들. 행동 목록은 API가 준다 — 여기에 따로 적지 않는다. */
function tally(board: UsageBoard | null, users: UsageRow[], sort: Sort): Tally[] {
  if (!board) return [];
  const out = board.activityCatalog.map((action) => {
    const doers = users.map((row) => ({ row, count: amount(row.activities[action.key]) }))
      .filter((entry) => entry.count > 0).sort((a, b) => b.count - a.count);
    return { action, total: doers.reduce((sum, entry) => sum + entry.count, 0), doers };
  });
  return out.sort((a, b) => sort === "count"
    ? b.total - a.total || b.doers.length - a.doers.length
    : b.doers.length - a.doers.length || b.total - a.total);
}

/** 괄호 안 단서는 순위 표와 「숫자 읽는 법」에 있다. 한 줄 요약에서는 이름만 쓴다. */
function shortLabel(label: string): string {
  return label.replace(/\s*\([^)]*\)\s*$/, "").replace(/\s+—\s+.*$/, "");
}

function UserRows({ row, now, isOpen, detail, detailError, onToggle, catalog }: {
  row: UsageRow; now: Date; catalog: UsageBoard; isOpen: boolean; detail: UsageDetail | null; detailError: string; onToggle: () => void;
}) {
  const mine = catalog.activityCatalog
    .map((action) => ({ action, count: amount(row.activities[action.key]) }))
    .filter((entry) => entry.count > 0).sort((a, b) => b.count - a.count);
  return <>
    <tr className={row.lastAt ? "" : "is-idle"}>
      <td><button className="admin-usage-name" onClick={onToggle} aria-expanded={isOpen}>
        {isOpen ? "▾" : "▸"} {row.email || row.id}
      </button>{row.isAdmin ? <span className="tag is-ok">관리자</span> : null}
        {!row.hasAccess ? <span className="tag">승인 대기</span> : null}</td>
      <td>{row.lastAt ? <>{since(row.lastAt, now)}<When at={row.lastAt} /></> : NO_RECORD}</td>
      <td>{mine.length ? <>
        {mine.slice(0, 3).map(({ action, count }) => <span className="usage-chip" key={action.key}>
          {shortLabel(action.label)} <b>{count.toLocaleString("ko-KR")}</b>{action.summaryUnit}
        </span>)}
        {mine.length > 3 ? <span className="usage-empty">외 {mine.length - 3}가지</span> : null}
      </> : NO_RECORD}</td>
    </tr>
    {isOpen ? <tr className="admin-usage-detail"><td colSpan={3}>
      {mine.length ? <ul className="usage-doers is-own">
        {mine.map(({ action, count }) => <li key={action.key}>
          <span className="usage-rank-label">{action.label}</span>
          <span className="usage-bar is-soft"><i style={{ width: `${Math.max(1, (count / mine[0].count) * 100)}%` }} /></span>
          <span className="usage-rank-num"><b>{count.toLocaleString("ko-KR")}</b>{action.summaryUnit}</span>
        </li>)}
      </ul> : null}
      {detailError ? <p className="notice is-error">{detailError}</p> : null}
      {!detail && !detailError ? <p className="notice">강의별 내역을 불러오는 중…</p> : null}
      {detail ? <>
        <p className="admin-summary">아래는 전체 기간 · 시각은 한국 시간 · 현재 저장된 개인 예습 대화 {row.previews}개 · 예습 프롬프트 {detail.user.previewPrompt ? <q>{detail.user.previewPrompt}</q> : "기본 문구"}</p>
        {detail.lectures.length ? <div className="usage-scroll"><LectureTable detail={detail} /></div> : <p className="notice">아직 강의별 활동 기록이 없습니다.</p>}
      </> : null}
    </td></tr> : null}
  </>;
}

/** Column labels, action names, units and future actions all come from the API. */
function ActionCells({ catalog, activities, files, detail = false }: {
  catalog: UsageActivityCatalog; activities: Record<string, UsageActivityMetric>;
  files?: UsageFileRequest[]; detail?: boolean;
}) {
  return <>{catalog.activityGroups.map((group) => {
    const definitions = catalog.activityCatalog.filter((action) => action.group === group.key
      && ((activities[action.key]?.count ?? 0) > 0 || (activities[action.key]?.grades ?? 0) > 0));
    return <td key={group.key}>{definitions.length ? definitions.map((action) => {
      const metric = activities[action.key];
      const requests = detail && action.filePurpose ? files?.filter((file) => file.purpose === action.filePurpose) : undefined;
      return requests ? requests.map((request) => <div className={`usage-action usage-${request.purpose}`} key={`${action.key}/${request.kind}`}>
        <b>{action.label}</b><div>{fileLabel(request.kind)} · {request.count}회</div>
        <When at={request.lastAt} firstAt={request.firstAt} />
      </div>) : <div className="usage-action" key={action.key}>
        {action.label} <b>{metric.count}{detail ? action.detailUnit : action.summaryUnit}</b>
        {detail && metric.grades ? <small>평가 {metric.grades}회</small> : null}
        {detail ? <When at={metric.lastAt} /> : null}
      </div>;
    }) : NO_RECORD}</td>;
  })}</>;
}

function LectureTable({ detail }: { detail: UsageDetail }) {
  return <table className="admin-table usage-lectures">
    <thead><tr><th>강의</th>{detail.activityGroups.map((group) => <th key={group.key}>{group.label}</th>)}</tr></thead>
    <tbody>{detail.lectures.map((row) => <tr key={`${row.subject}/${row.runId}`}>
      <td>{row.title || row.runId}<small>{row.subject} · {row.date ?? row.runId}</small></td>
      <ActionCells catalog={detail} activities={row.activities} files={row.fileRequests} detail />
    </tr>)}</tbody>
  </table>;
}

function fileLabel(kind: string): string {
  return FILES[kind] ?? (kind.startsWith("bank_") ? "복습 카드 Anki덱" : kind);
}

function When({ at, firstAt }: { at: string | null; firstAt?: string }) {
  if (!at) return null;
  return <small className="usage-time"><time dateTime={at} title={`${firstAt ? `첫 요청 ${fullStamp(firstAt)} / 마지막 ` : ""}${fullStamp(at)} (한국 시간)`}>
    {new Date(at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit", hour12: false })}
  </time></small>;
}

function fullStamp(at: string): string {
  return new Date(at).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", hour12: false });
}

function dateOnly(at: string | null): string {
  return at ? new Date(at).toLocaleDateString("ko-KR", { timeZone: "Asia/Seoul" }) : "아직 없음";
}

function dateSpan(from: string | null, to: string | null): string {
  if (!from) return "전체 기간";
  return `${dateOnly(from)}부터 ${to ? `${dateOnly(to)} 직전까지` : "지금까지"}`;
}

function since(at: string, now: Date): string {
  const hours = (now.getTime() - new Date(at).getTime()) / 3_600_000;
  if (hours < 1) return "방금";
  if (hours < 24) return `${Math.floor(hours)}시간 전`;
  if (hours < 24 * 14) return `${Math.floor(hours / 24)}일 전`;
  return dateOnly(at);
}
