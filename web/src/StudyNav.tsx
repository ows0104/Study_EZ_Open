import { Link, useLocation, useNavigate } from "react-router-dom";
import { FeedbackButton } from "./feedback/FeedbackButton";
import { FullscreenButton } from "./FullscreenButton";
import { settingsTarget } from "./settings/layer";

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
      {/* 설정은 이 화면을 숨겨 둔 채 위에 뜨고, 설정의 뒤로가기로 지금 문항 그대로 돌아온다(settings/layer.ts). */}
      <button className="is-quiet" onClick={() => { const t = settingsTarget(location); navigate(t.to, t.options); }}>설정</button>
    </nav>
    <div className="study-nav-tools">
      <FullscreenButton />
      <FeedbackButton />
    </div>
  </header>;
}
