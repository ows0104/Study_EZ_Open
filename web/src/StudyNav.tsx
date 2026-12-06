import { Link, useLocation, useNavigate } from "react-router-dom";
import { FeedbackButton } from "./feedback/FeedbackButton";
import { FullscreenButton } from "./FullscreenButton";

/** 학습 화면에서도 같은 탭의 방문 기록과 캘린더를 자유롭게 오간다. */
export function StudyNav() {
  const location = useLocation();
  const navigate = useNavigate();
  return <header className="study-nav">
    <nav aria-label="학습 화면 이동">
      <button className="is-quiet" onClick={() => location.key === "default" ? navigate("/") : navigate(-1)}>← 뒤로</button>
      <Link to="/today">오늘</Link>
      <Link to="/calendar">캘린더</Link>
      <Link to="/study">강의 목록</Link>
    </nav>
    <div className="study-nav-tools">
      <FullscreenButton />
      <FeedbackButton />
    </div>
  </header>;
}
