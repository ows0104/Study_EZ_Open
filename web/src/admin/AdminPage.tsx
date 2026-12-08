import { useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api } from "../api";
import type { AdminOverview } from "../types/admin";
import type { AppUser } from "../types/account";
import { useMe } from "../useMe";
import { CohortsTab } from "./CohortsTab";
import { FeedbackTab } from "./FeedbackTab";
import { LectureTab } from "./LectureTab";
import { UsageTab } from "./UsageTab";
import { UsersTab } from "./UsersTab";

/**
 * 관리 화면의 겉틀.
 *
 * **이용현황이 첫 화면이고, 탭은 자기 것만 연 때에 읽는다**(2026-12-05 관리자 지시 —
 * 「너무 무거워… 이용현황 말고는 거의 안 써」). 그 전에는 어느 탭을 열든 강의 전체
 * 목록(overview, 평균 5초·855KB)을 먼저 읽고 그게 끝나야 탭이 떴다. 이용현황은 그
 * 목록을 쓰지 않는데도 그 뒤에 줄을 섰다.
 *
 *     이용     누가 무엇을 많이 했나 — 첫 화면
 *     계정     신청이 들어온 계정 — 승인
 *     강의     매칭 · 과목 이름 잇기 · 편별 자료 체크리스트
 *     피드백함  플랫폼 관리자만(학번으로 안 갈린다)
 *     학번     학번이 둘 이상이거나 플랫폼 관리자일 때 — 자동 출제 스위치, 학번 열기·러너 토큰
 *
 * **보이는 것은 전부 내 학번의 것이다**(서버가 거른다). 플랫폼 관리자도 다른 학번은 학번 탭에서 옮겨 가서 본다.
 *
 * 퀴즈(일감 판)·카드 검토·Quiz Bank 신고·Main 문항 검토 탭은 같은 날 관리자가 골라
 * 지웠다. 서버 경로는 그대로 있다 — 러너와 다른 화면이 쓴다.
 *
 * 겉틀이 읽는 것은 계정 목록 하나다(0.2초). 승인을 기다리는 사람 수는 다른 탭에
 * 있어도 보여야 하는 남은 일이라 탭 이름 옆에 선다. 0이면 안 그린다.
 */
const tabClass = ({ isActive }: { isActive: boolean }) => (isActive ? "is-active" : "");

export function AdminPage() {
  const [users, setUsers] = useState<AppUser[] | null>(null);
  const me = useMe();
  const platform = Boolean(me?.isAdmin);
  const showCohorts = platform || Boolean(me?.multiCohort);

  // 폴링하지 않는다. 승인을 누른 뒤에만 다시 읽는다.
  const loadUsers = useCallback(() => {
    api<AppUser[]>("/api/admin/users")
      .then(setUsers)
      .catch(() => {});
  }, []);
  useEffect(loadUsers, [loadUsers]);

  const waitingUsers = (users ?? []).filter((row) => !row.isApproved).length;

  return (
    <div className="admin">
      <h1>관리{me?.multiCohort && me.cohort ? <small className="admin-cohort"> · {me.cohort.label}</small> : null}</h1>
      <nav className="admin-tabs" aria-label="관리 화면">
        <NavLink to="/admin" end className={tabClass} title="누가 무엇을 많이 했나">이용</NavLink>
        <NavLink to="/admin/users" className={tabClass} title="승인을 기다리는 신청">
          계정
          {waitingUsers ? <span className="admin-tab-count">{waitingUsers}</span> : null}
        </NavLink>
        <NavLink to="/admin/lectures" className={tabClass} title="매칭 확인 · 자료 체크리스트">강의</NavLink>
        {platform ? <NavLink to="/admin/feedback" className={tabClass}>피드백함</NavLink> : null}
        {showCohorts ? <NavLink to="/admin/cohorts" className={tabClass} title="자동 출제 · 학번 열기 · 러너 토큰">학번</NavLink> : null}
      </nav>

      <Routes>
        <Route index element={<UsageTab />} />
        <Route path="users" element={<UsersTab users={users} onChanged={loadUsers} />} />
        <Route path="lectures" element={<LecturesRoute />} />
        {platform ? <Route path="feedback" element={<FeedbackTab />} /> : null}
        {showCohorts ? <Route path="cohorts" element={<CohortsTab platform={platform} />} /> : null}
        {/* 지운 탭과 옛 주소(`/admin/usage` 등)는 첫 화면으로. 빈 화면을 주지 않는다. */}
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </div>
  );
}

/** 강의 전체 목록은 무겁다. 이 탭을 열 때만 읽는다. */
function LecturesRoute() {
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<AdminOverview>("/api/admin/overview")
      .then((next) => { setOverview(next); setError(""); })
      .catch((cause: Error) => setError(cause.message));
  }, []);
  useEffect(load, [load]);

  if (error && !overview) return <p className="notice is-error">{error}</p>;
  if (!overview) return <p className="notice">강의 목록을 불러오는 중…</p>;
  return <LectureTab overview={overview} onChanged={load} />;
}
