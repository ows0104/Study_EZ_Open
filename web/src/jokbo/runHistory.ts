import { useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { RUN_STATE } from "./resume";

/**
 * 풀이 중 표시(history state). 풀이를 시작하면 붙이고 시작 화면으로 나가면 뗀다.
 * 새로고침 뒤 이 표시가 있으면 저장된 판으로 바로 돌아간다. 다른 화면의 「이어풀기」도 이 표시를 달고 온다.
 */
export function useRunHistory() {
  const navigate = useNavigate();
  const location = useLocation();
  const pending = useRef(Boolean((location.state as Record<string, unknown> | null)?.[RUN_STATE]));
  const here = { pathname: location.pathname, search: location.search };
  return {
    /** 처음 한 번만 참: 이 화면이 풀이 중 표시를 달고 열렸다. */
    wanted: () => { const got = pending.current; pending.current = false; return got; },
    mark: () => { pending.current = false; navigate(here, { replace: true, state: { [RUN_STATE]: true } }); },
    clear: () => navigate(here, { replace: true, state: null }),
  };
}
