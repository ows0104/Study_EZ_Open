import { splitStemList } from "./stemList";

/**
 * 족보 문항 본문. 본문에 붙은 가·나·다 보기는 한 줄씩, 표지 뒤로 들여 감기게 그린다(2026-12-09-jokbo-stem-list).
 * 보기가 없으면 전과 같은 한 문단이다.
 */
export function JokboStem({ text }: { text: string }) {
  const split = splitStemList(text);
  if (!split) return <p className="jokbo-stem">{text}</p>;
  return (
    <>
      {split.lead ? <p className="jokbo-stem">{split.lead}</p> : null}
      <ol className={`jokbo-stem-list${split.lead ? "" : " is-first"}`}>
        {split.items.map((it, i) => (
          <li key={i} className={it.head ? "has-head" : undefined}>
            {it.head ? <em>{it.head}</em> : null}
            <b>{it.mark}</b><span>{it.text}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
