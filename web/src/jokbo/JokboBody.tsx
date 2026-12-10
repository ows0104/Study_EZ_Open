import type { JokboItem } from "../types/jokbo";
import type { Verdict } from "./selection";
import { useFigureFix } from "./figures";
import { JokboStem } from "./JokboStem";
import { useState } from "react";
import { useMe } from "../useMe";
import { JokboFixForm, useFixedItem } from "./JokboFix";

/**
 * 족보 문항 한 개의 본문 — 공통 지문·문제·그림·선지, 펴면 정답·선지별 해설·해설.
 * 풀이 카드, 끝 화면의 넣은 문제, 오답노트 카드가 같이 쓴다(2026-11-14).
 *
 * 읽기 쉬움이 먼저다: 폭은 바깥(`jokbo.css`)이 좁히고, 선지는 번호 뒤 글이 한 덩어리로
 * 들여 감기도록 번호와 글을 나눠 둔다.
 */
export function JokboBody({ item: given, picked, revealed, verdict, changed, onPick, pickKeys, eagerImages, part, fixPath }: {
  item: JokboItem;
  picked: number[];
  revealed: boolean;
  /** 이번에 고른 결과. 없으면 판정 없이 정답만 보인다. */
  verdict?: Verdict | null;
  changed?: Set<number>;
  onPick?: (n: number) => void;
  /** n번 선지를 부르는 단축키의 `aria-keyshortcuts` 값(사용자가 바꾼 키, 2026-12-03). 없으면 번호 그대로. */
  pickKeys?: (n: number) => string | undefined;
  eagerImages?: boolean;
  /**
   * 한쪽만 그린다 — question: 지문·문제·그림·선지(펴면 선지별 해설), answer: 판정·정답·해설.
   * 풀이 카드가 두 묶음을 설정한 차례로 세울 때 쓴다(2026-12-09-quiz-memo). 없으면 둘 다 이 순서로.
   */
  part?: "question" | "answer";
  /** 이 문항의 교정 주소. 주면 관리자에게 답 아래 「문항 수정」이 보인다(2026-12-10-jokbo-site-fix). */
  fixPath?: string;
}) {
  const item = useFixedItem(fixPath, given);
  const canFix = Boolean(useMe()?.canManage) && Boolean(fixPath);
  const [fixing, setFixing] = useState(false);
  // 그림 서명 주소가 만료되면 새 주소로(2026-12-01-jokbo-resume). 오답노트처럼 context가 없으면 받은 주소 그대로.
  const fix = useFigureFix();
  const x = item.explanation;
  // 선지 없는 서술·계산 문항은 「주관식」(2026-12-08). 채점은 안 하지만 답안지 답이 없는 게 아니다 —
  // 답은 answerText, 없으면 해설 첫 줄(「답안지 답: …」 또는 「답안지에 답이 없다.」)이 말한다.
  const subjective = item.choices.length === 0 && item.answerStatus === "missing";
  const word = verdict === "correct" ? "맞음" : verdict === "wrong" ? "틀림"
    : subjective && (revealed || verdict === "ungraded") ? "주관식"
    : verdict === "ungraded" || (revealed && item.answerStatus === "missing") ? "답안지에 답 없음" : null;
  const key = item.answerStatus === "all-correct" ? "전원 정답"
    : subjective ? (item.answerText ? `답안지 답 ${item.answerText}` : "")
    : item.answerStatus === "missing" ? (x?.proposedAnswers?.length ? `추정 ${x.proposedAnswers.join(", ")}` : "")
    : `정답 ${item.answers.join(item.answerMode === "all_of" ? " + " : " 또는 ")}`;
  return (
    <>
      {part === "answer" ? null : <>
      {item.sharedPrompt ? <p className="jokbo-shared">{item.sharedPrompt}</p> : null}
      <JokboStem text={item.stem} />
      {item.figures?.length ? (
        <div className="jokbo-figures">
          {item.figures.map(f => (f.url
            ? <img key={f.file} src={fix ? fix.src(f.file, f.url) : f.url} alt="" width={f.w} height={f.h}
                loading={eagerImages ? "eager" : "lazy"} onError={fix ? () => fix.failed(f.file) : undefined} />
            : null))}
        </div>
      ) : null}
      <ul className="bank-options jokbo-options">
        {item.choices.map((choice, i) => {
          const n = i + 1;
          const selected = picked.includes(n);
          const right = item.answerStatus === "all-correct" || item.answers.includes(n);
          const cls = !revealed ? (selected ? " is-picked" : "")
            : item.answerStatus === "missing" ? (selected ? " is-picked" : "")
            : right ? (selected ? " is-correct" : " is-missed") : selected ? " is-wrong" : "";
          const note = revealed ? x?.choiceNotes?.[i] : undefined;
          return (
            <li key={n}>
              <button type="button" className={`bank-option${cls}${changed?.has(i) ? " is-changed" : ""}`}
                disabled={revealed || !onPick} aria-pressed={selected}
                aria-keyshortcuts={!onPick || n > 9 ? undefined : pickKeys ? pickKeys(n) : String(n)} onClick={() => onPick?.(n)}>
                <b>{n}</b><span>{choice}</span>
              </button>
              {note ? <p className="jokbo-choice-note">{note}</p> : null}
            </li>
          );
        })}
      </ul>
      </>}

      {revealed && part !== "question" ? (
        <div className="jokbo-answer">
          <p className={`jokbo-verdict is-${verdict ?? "none"}`}>
            {word ? <strong>{word}</strong> : null}
            {key ? <span>{key}</span> : null}
          </p>
          {item.keyConflict && item.mergedFrom ? (
            <p className="jokbo-caution">해마다 답안지 답이 다름: {item.yearLabel} {item.answers.join(",")}
              {item.mergedFrom.map(m => ` · ${m.yearLabel} ${m.answers.join(",") || "–"}`).join("")}</p>
          ) : null}
          {x?.caution ? <p className="jokbo-caution">{x.caution}</p> : null}
          {x ? <p className="jokbo-explain">{x.text}</p> : null}
          {item.correctionNote ? (
            <p className="jokbo-correction">교정: {item.correctionNote}
              {item.originalAnswers ? ` (원래 답안지 답 ${item.originalAnswers.join(", ") || "없음"})` : ""}</p>
          ) : null}
          {x ? (
            <p className="jokbo-basis">
              {x.basis.kind === "notes" ? `필기${x.basis.pages?.length ? ` p.${x.basis.pages.join(", ")}` : ""}` : "일반 지식"}
              {" · "}{[item, ...(item.mergedFrom ?? [])].map(c => `${c.yearLabel} ${c.number}번`).join(" · ")}
            </p>
          ) : null}
          {canFix && fixPath ? (fixing
            ? <JokboFixForm key={item.id} item={item} path={fixPath} onClose={() => setFixing(false)} />
            : <button type="button" className="is-quiet jokbo-fix-open" onClick={() => setFixing(true)}>문항 수정</button>) : null}
        </div>
      ) : null}
    </>
  );
}
