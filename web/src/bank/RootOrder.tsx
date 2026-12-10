/**
 * 순서 맞추기(2026-11-18 사용자 「순서 맞추기 화면」, docs/changes/2026-11-18-ordering-screen).
 * 순서가 곧 내용인 나열 문항(예: 「폭스바이러스의 복제주기 단계는?」)을 「모두 고르기」 대신 단계를 차례로 눌러 푼다.
 * 단계 번호는 섞인 자리 그대로 고정이라 숫자 키로 누를 수 있다. 놓은 단계를 다시 누르면 그 단계만 빠진다.
 * 답을 본 뒤에는 자리마다 내 순서와 정답 순서를 나란히 보인다. 평가는 지금처럼 네 버튼이다(자동 채점 없음).
 *
 * 순서대로 고르기(2026-12-10 사용자 「집합과 순서쌍의 답안이 차이가 있게」→「순서형이랑 같이」, docs/changes/2026-12-10-ordered-pick):
 * `slots`(자리 이름)가 있으면 발문이 여러 대상을 각각 묻는 문항이다. 선지에는 오답이 섞여 있고 자리마다 하나씩 고른다.
 * 맞는 선지라도 다른 자리에 놓으면 틀린다. 자리는 `slots` 수만큼만 찬다.
 */
type Item = { id: string; text: string };

export function orderScore(placed: string[], correct: string[]) {
  return { right: correct.filter((id, i) => placed[i] === id).length, total: correct.length };
}

export function RootOrder({ items, placed, correct, disabled, onToggle, pickKeys, slots, notes }: {
  items: Item[]; placed: string[];
  /** 올바른 순서(ID). 답을 본 뒤에만 있다. */
  correct?: string[];
  /** 순서대로 고르기의 자리 이름. 없으면 순서 맞추기. */
  slots?: string[];
  /** 순서대로 고르기에서 내가 놓은 오답이 왜 틀렸나. 답을 본 뒤에만 있다. */
  notes?: Record<string, { why: string; source: string }>;
  disabled: boolean; onToggle: (id: string) => void;
  /** n번 선지를 부르는 단축키의 `aria-keyshortcuts` 값(사용자가 바꾼 키, 2026-12-03). 없으면 번호 그대로. */
  pickKeys?: (n: number) => string | undefined;
}) {
  const byId = new Map(items.map(item => [item.id, item]));
  const picking = Boolean(slots?.length);
  if (correct?.length) {
    const score = orderScore(placed, correct);
    return (
      <div className="mq-order is-answered">
        <p className={`bank-choice-score ${score.right === score.total ? "is-correct" : "is-wrong"}`} role="status">
          <strong>{picking
            ? score.right === score.total ? "모두 맞혔어요!" : placed.length ? "자리가 다른 답이 있어요." : "고른 답이 없어요."
            : score.right === score.total ? "순서를 모두 맞혔어요!" : placed.length ? "순서가 달라요." : "놓은 단계가 없어요."}</strong>
          <span>맞은 자리 {score.right} / 전체 {score.total}</span>
        </p>
        <ol className="mq-order-compare" aria-label={picking ? "자리별 내 답과 정답" : "자리별 내 순서와 정답 순서"}>
          {correct.map((id, i) => {
            const mine = placed[i];
            const state = !mine ? "is-empty" : mine === id ? "is-correct" : "is-wrong";
            return (
              <li key={id} className={state}>
                <span className="mq-order-mark" aria-hidden="true">{state === "is-correct" ? "✓" : state === "is-wrong" ? "✕" : "—"}</span>
                <span className="mq-order-right"><b>{picking ? slots![i] : i + 1}</b> {byId.get(id)?.text}</span>
                {picking
                  ? <span className="mq-order-mine">{mine ? state === "is-correct" ? "내 답도 같음" : `내 답: ${byId.get(mine)?.text ?? ""}` : "내 답: 비어 있음"}
                    {state === "is-wrong" && notes?.[mine]?.why ? <span className="mq-order-why"> — {notes[mine].why}</span> : null}</span>
                  : <span className="mq-order-mine">{mine ? state === "is-correct" ? "내 순서도 같음" : `내 순서: ${byId.get(mine)?.text ?? ""}` : "내 순서: 비어 있음"}</span>}
              </li>
            );
          })}
        </ol>
      </div>
    );
  }
  return (
    <div className="mq-order">
      <p className="bank-note">{picking
        ? placed.length < slots!.length ? `「${slots![placed.length]}」의 답을 고르세요. 고른 선지를 다시 누르면 빠집니다.` : "자리를 모두 채웠습니다. 고른 선지를 다시 누르면 빠집니다."
        : "단계를 일어나는 순서대로 누르세요. 놓은 단계를 다시 누르면 빠집니다."}</p>
      <ul className="bank-options mq-order-pool">
        {items.map((item, index) => {
          const at = placed.indexOf(item.id);
          return (
            <li key={item.id}>
              <button type="button" className={`bank-option${at >= 0 ? " is-picked" : ""}`} disabled={disabled}
                aria-pressed={at >= 0} aria-keyshortcuts={index >= 9 ? undefined : pickKeys ? pickKeys(index + 1) : String(index + 1)} onClick={() => onToggle(item.id)}>
                <b>{index + 1}</b> {item.text}
                {at >= 0 ? <span className="mq-order-at">{picking ? slots![at] : `${at + 1}번째`}</span> : null}
              </button>
            </li>
          );
        })}
      </ul>
      <div className="mq-order-placed" aria-live="polite">
        <span className="mq-order-label">{picking ? "내 답" : "내 순서"}</span>
        {picking ? (
          <ul className="mq-order-slots">{slots!.map((name, i) => (
            <li key={name} className={placed[i] ? "" : "is-empty"}><b>{name}</b> {placed[i] ? byId.get(placed[i])?.text : "—"}</li>))}</ul>
        ) : placed.length ? (
          <ol>{placed.map(id => <li key={id}>{byId.get(id)?.text}</li>)}</ol>
        ) : <span className="bank-note">아직 놓은 단계가 없습니다.</span>}
        {placed.length ? <kbd title={picking ? "마지막 답 빼기" : "마지막 단계 빼기"}>Backspace</kbd> : null}
      </div>
    </div>
  );
}
