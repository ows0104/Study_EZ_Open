import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, type Location } from "react-router-dom";
import { api } from "./api";
import { AuthProvider, LoginPage, NewPassword, PendingApproval, ProfileRequired, adoptSignupCopy, forgetSignupCopy, signupCopy, useAuth } from "./auth";
import { CalendarPage } from "./calendar/CalendarPage";
import { getMe, resetFirstScreen, startFirstScreen } from "./firstScreen";
import { seenNotice } from "./notices/seen";
import { Sidebar } from "./shell/Sidebar";
import { CALENDAR_PATH, TODAY_PATH, readStartScreen, rootTarget } from "./today/startScreen";
import { StudyNav } from "./StudyNav";
import { StudyChrome, isMainQuizPath } from "./shell/studyChrome";
import { useScreenTitle } from "./pageTitle";
import { FloatingNotes } from "./notes/FloatingNotes";
import { LinkReceiver } from "./bridge/LinkReceiver";
import { NoteLecture } from "./notes/noteLecture";
import { SETTINGS_PATH, setSettingsOpen, settingsState } from "./settings/layer";
import type { Me } from "./types/account";
import type { Notice } from "./types/notices";

/**
 * 캘린더만 첫 번들에 둔다.
 *
 * 나머지 넷은 착륙 화면이 아니다 — 관리는 관리자만, 개인정보처리방침은 심사팀과
 * 가끔 누르는 사람만, 강의 상세와 Pre-Quiz는 캘린더에서 같은 탭으로 연다. 앱 코드
 * 전체가 40KB뿐이라 여기서 빠지는 것은 20KB 남짓이고, **이 조각들이 따로 오는
 * 값은 왕복 한 번이다.** 지금 그 왕복이 비싼 곳(LAX)에서 오고 있어서 이득이 크지
 * 않다 — PoP가 제자리로 오면 그대로 이득만 남는다.
 */
const LecturePage = lazy(() => import("./lecture/LecturePage").then((m) => ({ default: m.LecturePage })));
const QuizPage = lazy(() => import("./lecture/QuizPage").then((m) => ({ default: m.QuizPage })));
// Quiz Bank 풀이 화면. 같은 탭에서 강의·캘린더와 오간다.
const BankStudyPage = lazy(() => import("./bank/BankStudy").then((m) => ({ default: m.BankStudyPage })));
const JokboPage = lazy(() => import("./jokbo/JokboPage").then((m) => ({ default: m.JokboPage })));
const WrongNotePage = lazy(() => import("./jokbo/WrongNotePage").then((m) => ({ default: m.WrongNotePage })));
const RootLearningPage = lazy(() => import("./bank/RootLearning").then((m) => ({ default: m.RootLearningPage })));
const ConnectionLearningPage = lazy(() => import("./bank/ConnectionLearning").then((m) => ({ default: m.ConnectionLearningPage })));
const BankCatalogPage = lazy(() => import("./bank/BankCatalog").then((m) => ({ default: m.BankCatalogPage })));
const RootQuestionListPage = lazy(() => import("./bank/RootQuestionList").then((m) => ({ default: m.RootQuestionListPage })));
const BankBatchPage = lazy(() => import("./bank/BankBatch").then((m) => ({ default: m.BankBatchPage })));
const JokboMixPage = lazy(() => import("./jokbo/JokboMix").then((m) => ({ default: m.JokboMixPage })));
const RootBatchPage = lazy(() => import("./bank/RootBatch").then((m) => ({ default: m.RootBatchPage })));
const AdminPage = lazy(() => import("./admin/AdminPage").then((m) => ({ default: m.AdminPage })));
const PrivacyPage = lazy(() => import("./PrivacyPage").then((m) => ({ default: m.PrivacyPage })));
// 공지·이용방법(2026-10-04). 둘 다 가끔 여는 글이라 첫 번들에 안 싣는다.
const NoticesPage = lazy(() => import("./notices/NoticesPage").then((m) => ({ default: m.NoticesPage })));
const GuidePage = lazy(() => import("./notices/GuidePage").then((m) => ({ default: m.GuidePage })));
const SettingsPage = lazy(() => import("./settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const NotesPage = lazy(() => import("./notes/NotesPage").then((m) => ({ default: m.NotesPage })));
// 「오늘」(2026-12-06-today-home)은 기본 시작 화면이다. 첫 번들에는 안 싣고, 그리로 갈 방문이면 조각을 계정 확인과 같이 미리 받는다.
const loadToday = () => import("./today/TodayPage").then((m) => ({ default: m.TodayPage }));
const TodayPage = lazy(loadToday);
/** 이 주소가 여는 시작 화면. `/`는 고른 시작 화면으로, 옛 캘린더 주소(`/?date=…`)는 캘린더로 간다. */
const landing = (pathname: string, search: string) => (pathname === "/" ? rootTarget(search, readStartScreen()) : pathname);
if (landing(location.pathname, location.search) === TODAY_PATH) void loadToday().catch(() => {});

/** `/` → 고른 시작 화면. 방문 기록에 `/`를 남기지 않아 뒤로 가기가 제자리에서 돌지 않는다. */
function StartRedirect() {
  const { search } = useLocation();
  return <Navigate to={rootTarget(search, readStartScreen())} replace />;
}

const Loading = <p className="notice">불러오는 중…</p>;

function Shell() {
  const { loading, session, email, signOut, recovering, endRecovery } = useAuth();
  const location = useLocation();
  const [me, setMe] = useState<Me | null>(null);
  const [meError, setMeError] = useState("");
  // 이 브라우저가 아직 안 본 공지가 있는가 — 좌측 메뉴 「공지사항」 옆의 점.
  const [unseenNotice, setUnseenNotice] = useState(false);
  const onNoticeSeen = useCallback(() => setUnseenNotice(false), []);
  // Main-Quiz 화면이 지금 문항을 푸는가. 시작 화면은 홈처럼 좌측 메뉴 안에 둔다.
  const [quizSolving, setQuizSolving] = useState(false);
  // 퀴즈 화면이 알린 지금 강의명. 플로팅 노트의 「＋강의명」이 쓴다.
  const [noteLecture, setNoteLecture] = useState<string | null>(null);

  // 설정 겹층(2026-12-08-settings-hub, settings/layer.ts). 설정이 떠 있으면 아래 화면은 설정을 연 주소 그대로 남고,
  // 설정 창이 그 위에 뜬다(2026-12-08-settings-layout-fold).
  // 같은 기록 자리면 같은 location 객체를 넘긴다 — 아래 화면의 `[location]` 효과가 열고 닫을 때 다시 돌지 않게.
  const onSettings = location.pathname === SETTINGS_PATH;
  const settingsFrom = onSettings ? settingsState(location).settingsFrom ?? null : null;
  const lastView = useRef<Location | null>(null);
  const wanted = onSettings ? settingsFrom : location;
  const view = wanted && lastView.current && lastView.current.key === wanted.key
    && lastView.current.pathname === wanted.pathname && lastView.current.search === wanted.search ? lastView.current : wanted;
  lastView.current = view;
  useEffect(() => { setSettingsOpen(onSettings); }, [onSettings]);

  useEffect(() => {
    if (!session) {
      // 같은 탭에서 다음 사람이 로그인할 수 있다. 앞사람 것을 들고 있지 않는다.
      resetFirstScreen();
      setMe(null);
      return;
    }
    // `me`만 기다리지 않는다 — 시간표도 여기서 같이 나간다. 아래에서 `me`가
    // 올 때까지 캘린더를 마운트하지 않으므로, 미리 안 띄우면 두 왕복이 줄을 선다.
    // 「오늘」과 캘린더는 둘 다 시간표로 선다.
    const first = landing(location.pathname, location.search).split("?")[0];
    startFirstScreen(first === TODAY_PATH || first === CALENDAR_PATH);
    getMe()
      .then(setMe)
      .catch((cause: Error) => setMeError(cause.message));
  }, [session]);

  // 가입 폼에서 적은 이름·학번이 계정에 아직 없으면 옮긴다. 옮기는 동안은 빈 칸을 보이지 않는다(두 번 적게 하지 않는다).
  const [adoptedFor, setAdoptedFor] = useState("");
  const adopting = Boolean(session && me && adoptedFor !== me.id && signupCopy(session, me));
  useEffect(() => {
    if (!session || !me || !adopting) return;
    let live = true;
    void adoptSignupCopy(session, me).then((next) => {
      if (!live) return;
      setAdoptedFor(me.id);
      setMe(next);
    });
    return () => { live = false; };
  }, [session, me, adopting]);
  const complete = Boolean(me?.name && me?.cohort);
  useEffect(() => { if (session) forgetSignupCopy(session, complete); }, [session, complete]);

  // **첫 화면을 기다리게 하지 않는다.** 캘린더가 `me` 와 시간표를 받고 선 뒤에
  // 따로 묻는다. 실패해도 점이 안 찍힐 뿐이다.
  const approved = Boolean(me?.isApproved);
  useEffect(() => {
    if (!approved) return;
    api<Notice[]>("/api/notices")
      .then((rows) => setUnseenNotice(rows.some((row) => row.id > seenNotice())))
      .catch(() => {});
  }, [approved]);

  // 탭 제목은 보이는 화면(설정이 떠 있으면 그 아래 화면)의 주소를 따른다. 화면이 서기 전(로그인·승인 대기)에는 사이트 이름만.
  useScreenTitle(approved || location.pathname === "/privacy" ? (view ?? location).pathname : null);

  // 개인정보처리방침은 로그인이나 관리자 승인 없이 심사팀과 사용자 모두가
  // 항상 열 수 있어야 한다. Hook 호출 뒤에 갈라야 경로 전환 때 호출 순서도 같다.
  if (location.pathname === "/privacy")
    return (
      <Suspense fallback={Loading}>
        <PrivacyPage />
      </Suspense>
    );

  if (loading) return Loading;
  // 개인정보처리방침을 제외한 자료 화면은 로그인 뒤에만 열린다.
  if (!session) return <LoginPage />;
  // 재설정 메일의 링크로 들어왔으면 새 비밀번호부터 정한다.
  if (recovering) return <NewPassword onDone={endRecovery} />;
  if (meError) return <p className="notice is-error">{meError}</p>;
  if (!me || adopting) return Loading;
  // 가입은 됐지만 아직 승인 전. 자료를 부르는 화면으로 보내지 않는다.
  const profile = { email: me.email || email, name: me.name || "", cohort: me.cohort,
    onNamed: (name: string) => setMe({ ...me, name }), onSignOut: signOut };
  if (!me.isApproved) return <PendingApproval {...profile} />;
  // 승인된 사람도 이름·학번이 비어 있으면 적은 뒤에 쓴다. 서버도 같은 것을 막는다(403 profile_incomplete).
  if (!complete) return <ProfileRequired {...profile} />;

  // 학습 화면은 넓은 본문과 간단한 이동 메뉴를 사용한다.
  // 틀은 보이는 화면(설정이 떠 있으면 그 아래 화면)을 따른다 — 설정 창이 열리고 닫혀도 아래 화면 모양이 바뀌지 않는다.
  const path = (view ?? location).pathname;
  const mainQuiz = isMainQuizPath(path);
  const bare = (mainQuiz && quizSolving) || (!mainQuiz && (
    path.startsWith("/lectures/") ||
    path.startsWith("/mainquiz/") ||
    path.startsWith("/legacy-mainquiz/") ||
    path.startsWith("/bank/")));
  // 캘린더는 격자다. 읽기 좋은 폭으로 가둘 이유가 없고, 패널이 340px을 가져가는
  // 만큼 가로가 곧 요일 칸의 폭이 된다. 글을 읽는 화면들만 좁게 둔다.
  const wide = path === CALENDAR_PATH || path === "/study";
  // **푸는 창은 글 읽는 폭이 아니다.** 안키의 복습 화면처럼 창 전체를 카드로
  // 쓴다 — 문항·답·슬라이드가 다 이 폭을 쓰고, 답 버튼은 아래에 못 박힌다.
  // 문항 중앙값 43자·답 63자라 넓혀도 대개 한두 줄이고, 슬라이드는 원본이
  // 1152~1536px이라 700px 안에서는 절반으로 누웠다.
  const solving = bare && !path.startsWith("/lectures/");

  // 2026-11 개편: 상단 머리줄 대신 좌측 메뉴. 풀이 화면(bare)은 좌측 메뉴 없이 간단한 이동 줄만 둔다.
  return (
    <div className={`app-shell${bare ? " is-bare" : ""}`}>
      {bare ? null : (
        <Sidebar email={me.email || email} cohort={me.multiCohort ? me.cohort?.label : undefined} isAdmin={me.canManage} unseenNotice={unseenNotice} onSignOut={signOut} />
      )}
      <div className="app-column">
      {bare ? <StudyNav /> : null}
      {/* 이름 칸이 생기기 전에 가입한 사람에게 한 번 묻는다. 막지 않는다(2026-12-17-signup-name). 풀이 화면에서는 안 띄운다. */}
        <main
        className={`app-main${bare ? " is-bare" : ""}${wide ? " is-wide" : ""}${
          solving ? " is-solving" : ""
        }${path === "/notes" ? " is-notes" : ""
        }`}
      >
        <StudyChrome.Provider value={setQuizSolving}>
        <NoteLecture.Provider value={setNoteLecture}>
        {/* 확장이 보내는 대화 링크는 어느 화면에서 만들었든 여기 한 곳에서 저장한다(2026-12-08-one-link-receiver). */}
        <LinkReceiver />
        <div className="route-layer" inert={onSettings}>
        <Suspense fallback={Loading}>
          {/* location을 늘 넘긴다 — 넘길 때와 안 넘길 때 react-router가 감싸는 모양이 달라 아래 화면이 새로 마운트된다. */}
          <Routes location={view ?? location}>
            <Route path="/" element={<StartRedirect />} />
            <Route path={TODAY_PATH} element={<TodayPage />} />
            <Route path={CALENDAR_PATH} element={<CalendarPage />} />
            <Route path="/study" element={<BankBatchPage />} />
            {/* Main-Quiz 모아풀기(2026-11-18): 강의 목록에서 고른 강의를 섞어 푼다. */}
            <Route path="/study/mix" element={<RootBatchPage />} />
            {/* 족보 모아풀기(2026-11-18): 강의 목록에서 고른 강의들의 족보를 한 판으로. */}
            <Route path="/study/jokbo-mix" element={<JokboMixPage />} />
            <Route path="/mastery" element={<Navigate to="/study" replace />} />
            <Route path="/lectures/:subject/:runId" element={<LecturePage />} />
            {/* 예습·복습은 같은 탭 안에서 서로 다른 주소로 이동한다. */}
            <Route path="/notices" element={<NoticesPage isAdmin={me.canManage} canWriteEveryCohort={me.isAdmin && me.multiCohort}
              canEditEveryCohort={me.isAdmin} onSeen={onNoticeSeen} />} />
            <Route path="/guide" element={<GuidePage />} />
            <Route path="/notes" element={<NotesPage />} />
            <Route path="/wrong-notes" element={<WrongNotePage />} />
            {/* 바로 들어온 설정(열던 화면 없음)은 아래 화면이 없다. */}
            <Route path={SETTINGS_PATH} element={null} />
            <Route path="/prequiz/:subject/:runId" element={<QuizPage kind="pre" />} />
            <Route path="/mainquiz/:subject/:runId" element={<BankStudyPage />} />
            <Route path="/jokbo/:eventId" element={<JokboPage />} />
            <Route path="/legacy-mainquiz/:subject/:runId" element={<QuizPage kind="main" />} />
            <Route path="/bank/:subject/:runId" element={<BankStudyPage />} />
            <Route path="/bank/:subject/:runId/roots" element={<RootLearningPage />} />
            <Route path="/bank/:subject/:runId/roots/questions" element={<RootQuestionListPage />} />
            <Route path="/bank/:subject/:runId/connections" element={<ConnectionLearningPage />} />
            <Route path="/bank/:subject/:runId/all" element={<BankCatalogPage />} />
            {/* 관리 화면은 탭을 갈래로 들고 있다(`/admin/match` 등). 그 갈래는
                안에서 고르므로 여기서는 통째로 넘긴다. */}
            <Route
              path="/admin/*"
              element={me.canManage ? <AdminPage /> : <p className="notice">관리자만 쓸 수 있습니다.</p>}
            />
            <Route path="*" element={<p className="notice">없는 화면입니다.</p>} />
          </Routes>
        </Suspense>
        </div>
        {onSettings ? (
          <Suspense fallback={Loading}>
            <SettingsPage email={me.email || email} onSignOut={signOut} hasFrom={Boolean(settingsFrom)} />
          </Suspense>
        ) : null}
        </NoteLecture.Provider>
        </StudyChrome.Provider>
        </main>
        <FloatingNotes userId={me.id} lecture={noteLecture} />
      </div>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Shell />
      </BrowserRouter>
    </AuthProvider>
  );
}
