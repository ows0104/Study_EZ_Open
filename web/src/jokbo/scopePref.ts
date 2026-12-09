import { usePreference } from "../preferences";
import type { JokboOrder, JokboScope } from "./selection";

/**
 * 족보 시작 화면의 「같은 교수만 / 다른 교수까지」·「최신 해부터 / 오래된 해부터」는 계정마다 하나다
 * (2026-12-09 사용자 「이 선택이 사용자별 유지가 안되는거 같아」, docs/changes/2026-12-09-jokbo-scope-pref).
 * 전에는 이 브라우저에 강의마다 따로 남아서 새 강의·다른 기기에서는 기본값으로 돌아갔다.
 * 같은 교수 문항이 없는 강의는 그 화면에서만 「다른 교수까지」로 보이고 설정은 그대로 둔다.
 */
export const JOKBO_SCOPE_KEY = "studyez:jokbo-scope";
export const JOKBO_ORDER_KEY = "studyez:jokbo-order";

const SCOPES = ["same", "more"] as const;
const ORDERS = ["new", "old"] as const;

export const useJokboScope = () => usePreference<JokboScope>(JOKBO_SCOPE_KEY, "same", SCOPES);
export const useJokboOrder = () => usePreference<JokboOrder>(JOKBO_ORDER_KEY, "new", ORDERS);
