import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { useFlagPreference } from "../preferences";
import { Toggle } from "../Toggle";
import type { UsageActivityCatalog, UsageActivityMetric, UsageBoard, UsageDetail, UsageRow, UsageFileRequest, UsageTimeline } from "../types/account";

const FILES: Record<string, string> = {
  notes_prev: "작년 필기", notes_current: "올해 필기", pre_apkg: "예습덱", main_apkg: "복습덱", jokbo: "족보",
};
const NO_RECORD = <span className="usage-empty">기록 없음</span>;

/**
 * **이 사람이 언제 무엇을 했는가**(2026-12-06 관리자 지시 — 「이 사람이 (어느 시간에) 무슨 행동을
 * 했는지가 궁금」). 줄은 사람과 마지막 활동뿐이고, 누르면 고른 기간의 행동이 날짜·시각 순으로 선다.
 *
 * 그 전 이틀은 「많이 한 행동」을 수와 막대로 보였다(12-05 순위 막대, 12-06 사람별 칩·막대). 같은 날
 * 「없어도 될 것 같아 · 그래프도 빼도 될듯」으로 걷었다. 전체 기간의 강의별 누계는 접어 두고 펼 때만 받는다.
 */
export function UsageTab() {
  const [board, setBoard] = useState<UsageBoard | null>(null);
  const [picked, setPicked] = useState("block");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [skipAdmins, setSkipAdmins] = useFlagPreference("studyez:usage-skip-admins");
  const [openId, setOpenId] = useState("");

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

  const users = useMemo(
    () => (board?.users ?? []).filter((row) => !skipAdmins || !row.isAdmin), [board, skipAdmins]);
  const active = users.filter(hasActivity).length;
  const stale = Boolean(board) && loading;

  return (
    <section className={`admin-usage${stale ? " is-stale" : ""}`}>
      <nav className="admin-window" aria-label="기간">
        {(board?.windows ?? [{ key: "block", label: "이번 블럭" }]).map((choice) => (
          <button key={choice.key} className={choice.key === picked ? "is-active" : ""}
            onClick={() => setPicked(choice.key)}>{choice.label}</button>
        ))}
        <Toggle className="usage-check" checked={skipAdmins} onChange={setSkipAdmins}>관리자 빼고 보기</Toggle>
      </nav>
      {error ? <p className="notice is-error">{error}</p> : null}
      {!board && !error ? <p className="notice">불러오는 중…</p> : null}
      {board ? <>
        <p className="admin-summary">
          {board.window.label} · {dateSpan(board.window.from, board.window.to)} · 쓴 사람 <strong>{active}명</strong> / {users.length}명
          {stale ? " · 바꾼 기간을 불러오는 중…" : ""}
        </p>

        <div className="usage-scroll">
          <table className="admin-table usage-people">
            <thead><tr><th>이메일</th><th>마지막 활동</th></tr></thead>
            <tbody>{users.map((row) => <UserRows key={row.id} row={row} now={new Date(board.now)} catalog={board}
              isOpen={openId === row.id} window={board.window.key}
              onToggle={() => setOpenId((current) => current === row.id ? "" : row.id)} />)}</tbody>
          </table>
        </div>

        <details className="usage-fold">
          <summary>기록 읽는 법</summary>
          <p>
            이메일을 누르면 고른 기간에 그 사람이 한 행동이 시각 순으로 보입니다. 30분 넘게 조용하면 줄을 가릅니다.
            Main Quiz·연결 학습·제보·회독·예습/복습 퀴즈 평가는 한 번이 한 건입니다. 족보 문항·링크 열기·대화 만들기·링크 저장·메모·자료 요청은
            <b> 마지막 시각만</b> 남아, 여러 번 했어도 마지막 한 번만 섭니다. 아래는 접어 둔 「강의별 누계」의 숫자 설명입니다.
          </p>
          <p>
            대화 만들기·링크 저장, 링크 열기, 자료 첨부·받기는 해당 기간에 마지막 기록이 있는 <b>강의 수</b>, 퀴즈는 웹에서 평가한 <b>문항 수</b>입니다.
            자료 첨부·받기는 자료를 받은 목적별로 셉니다. ‘예습/복습 대화 만들기 — 첨부’는 대화 만들기를 눌러 필기·족보를 확장에 넘긴 강의이며,
            같은 강의가 여러 목적에 들어갈 수 있습니다.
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

function hasActivity(row: UsageRow): boolean {
  return Object.values(row.activities).some((metric) => metric.count > 0 || (metric.grades ?? 0) > 0);
}

/** 괄호 안 단서는 「강의별 누계」와 「기록 읽는 법」에 있다. 시간순 줄에서는 이름만 쓴다. */
function shortLabel(label: string): string {
  return label.replace(/\s*\([^)]*\)\s*$/, "").replace(/\s+—\s+.*$/, "");
}

function UserRows({ row, now, isOpen, window, onToggle, catalog }: {
  row: UsageRow; now: Date; catalog: UsageBoard; isOpen: boolean; window: string; onToggle: () => void;
}) {
  return <>
    <tr className={row.lastAt ? "" : "is-idle"}>
      <td><button className="admin-usage-name" onClick={onToggle} aria-expanded={isOpen}>
        {isOpen ? "▾" : "▸"} {row.email || row.id}
      </button>{row.isAdmin ? <span className="tag is-ok">관리자</span> : null}
        {!row.hasAccess ? <span className="tag">승인 대기</span> : null}</td>
      <td>{row.lastAt ? <>{since(row.lastAt, now)}<When at={row.lastAt} /></> : NO_RECORD}</td>
    </tr>
    {isOpen ? <tr className="admin-usage-detail"><td colSpan={2}>
      <Timeline userId={row.id} window={window} catalog={catalog} />
      <LectureFold row={row} />
    </td></tr> : null}
  </>;
}

/** 고른 기간의 행동을 날짜 → 시각 순으로. 한 번 앉아서 한 일이 한 줄이다(서버가 30분 간격으로 가른다). */
function Timeline({ userId, window, catalog }: { userId: string; window: string; catalog: UsageBoard }) {
  const [line, setLine] = useState<UsageTimeline | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let cancelled = false;
    setLine(null);
    setError("");
    api<UsageTimeline>(`/api/admin/usage/${userId}/timeline?window=${window}`)
      .then((data) => { if (!cancelled) setLine(data); })
      .catch((cause: Error) => { if (!cancelled) setError(cause.message); });
    return () => { cancelled = true; };
  }, [userId, window]);

  if (error) return <p className="notice is-error">{error}</p>;
  if (!line) return <p className="notice">행동 기록을 불러오는 중…</p>;
  if (!line.sessions.length) return <p className="notice">{line.window.label} 동안 남은 행동 기록이 없습니다.</p>;

  const labels = new Map(catalog.activityCatalog.map((action) => [action.key, shortLabel(action.label)]));
  const days: { day: string; sessions: UsageTimeline["sessions"] }[] = [];
  for (const session of line.sessions) {
    const day = dayLabel(session.from);
    if (days[days.length - 1]?.day !== day) days.push({ day, sessions: [] });
    days[days.length - 1].sessions.push(session);
  }
  return <div className="usage-line">
    {days.map(({ day, sessions }) => <section key={day}>
      <h4>{day}</h4>
      <ul>{sessions.map((session) => <li key={session.from}>
        <time dateTime={session.from} title={`${fullStamp(session.from)} ~ ${fullStamp(session.to)} (한국 시간)`}>
          {clock(session.from)}{clock(session.to) !== clock(session.from) ? `–${clock(session.to)}` : ""}
        </time>
        <div>{byLecture(session.items).map((lecture) => <p key={`${lecture.subject}/${lecture.runId}`}>
          <b>{lecture.title || lecture.runId}</b> <small>{lecture.subject}</small>
          {lecture.items.map((item) => <span className="usage-did" key={item.action}>
            {labels.get(item.action) ?? item.action}
            {item.notes.length ? ` (${item.notes.map(fileLabel).join("·")})` : ""}
            {item.count > 1 ? <b> {item.count.toLocaleString("ko-KR")}</b> : null}
          </span>)}
        </p>)}</div>
      </li>)}</ul>
    </section>)}
  </div>;
}

function byLecture(items: UsageTimeline["sessions"][number]["items"]) {
  const lectures: { subject: string; runId: string; title: string; items: typeof items }[] = [];
  for (const item of items) {
    let lecture = lectures.find((entry) => entry.subject === item.subject && entry.runId === item.runId);
    if (!lecture) lectures.push(lecture = { subject: item.subject, runId: item.runId, title: item.title, items: [] });
    lecture.items.push(item);
  }
  return lectures;
}

/** 전체 기간의 강의별 누계. 무거운 조회라 펼 때 한 번만 받는다. */
function LectureFold({ row }: { row: UsageRow }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<UsageDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open || detail) return;
    let cancelled = false;
    api<UsageDetail>(`/api/admin/usage/${row.id}`)
      .then((data) => { if (!cancelled) setDetail(data); })
      .catch((cause: Error) => { if (!cancelled) setError(cause.message); });
    return () => { cancelled = true; };
  }, [open, detail, row.id]);
  return <details className="usage-fold" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>강의별 누계 (전체 기간)</summary>
    {error ? <p className="notice is-error">{error}</p> : null}
    {open && !detail && !error ? <p className="notice">강의별 내역을 불러오는 중…</p> : null}
    {detail ? <>
      <p className="admin-summary">시각은 한국 시간 · 현재 저장된 개인 예습 대화 {row.previews}개 · 예습 프롬프트 {detail.user.previewPrompt ? <q>{detail.user.previewPrompt}</q> : "기본 문구"}</p>
      {detail.lectures.length ? <div className="usage-scroll"><LectureTable detail={detail} /></div> : <p className="notice">아직 강의별 활동 기록이 없습니다.</p>}
    </> : null}
  </details>;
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

function clock(at: string): string {
  return new Date(at).toLocaleTimeString("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hour12: false });
}

function dayLabel(at: string): string {
  return new Date(at).toLocaleDateString("ko-KR", { timeZone: "Asia/Seoul", month: "long", day: "numeric", weekday: "short" });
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
