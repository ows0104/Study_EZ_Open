import { SOLVE_LABEL, SOLVE_OPTIONAL, saveSolveOrder, showSolveBlock, useSolveOrder } from "../bank/solveOrder";
import { Grip, PinButton, useSortable } from "./Sortable";

/**
 * 설정 「순서」의 복습 퀴즈 칸(docs/changes/2026-12-09-quiz-memo): 문제 · 정답·해설 · 메모 · 근거 슬라이드.
 * 손잡이로 차례를 바꾸고, 메모와 근거 슬라이드는 핀으로 보임을 고른다. 문제와 정답·해설은 늘 보여 핀이 없다.
 */
export function SolveBlocks() {
  const state = useSolveOrder();
  const sort = useSortable(state.order, saveSolveOrder);
  return <div className="set-list">{state.order.map(id => {
    const optional = SOLVE_OPTIONAL.includes(id);
    return <div key={id} ref={sort.itemRef(id)} style={sort.itemStyle(id)}
      className={`set-row is-order${!optional || state.pinned[id] ? "" : " is-off"}${sort.dragging === id ? " is-dragging" : ""}`}>
      <span className="set-label"><Grip {...sort.handle(id, SOLVE_LABEL[id])} />{SOLVE_LABEL[id]}</span>
      {optional ? <PinButton name={SOLVE_LABEL[id]} pinned={state.pinned[id]} onChange={next => showSolveBlock(id, next)} /> : null}
    </div>;
  })}</div>;
}
