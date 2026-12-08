import { useEffect, useState } from "react";
import { api } from "../api";
import { usePreference } from "../preferences";
import type { JokboNotes as JokboNotesData } from "../types/jokbo";
import type { RootWrongNotes } from "../types/rootLearning";
import { JokboNotes, keptEntries } from "../wrongnotes/JokboNotes";
import { QuizNotes } from "../wrongnotes/QuizNotes";
import { SOURCES, SourceSwitch, type Source } from "../wrongnotes/parts";
import { scopedPath, useNoteBlock } from "../wrongnotes/useNoteBlock";
import { BlockPicker } from "../bank/BlockPicker";
import "../bank/main-quiz.css";
import "./jokbo.css";
import "../wrongnotes/wrong-notes.css";

const JOKBO_NOTES = "/api/jokbo/wrong-notes";
const QUIZ_NOTES = "/api/root-learning/wrong-notes";

/**
 * 오답노트(좌측 메뉴). 2026-12-08 개편(docs/changes/2026-12-08-wrong-notes-redesign): 족보와 퀴즈(복습 퀴즈) 두 탭.
 *
 * 제목 옆 블럭 드롭다운(2026-12-08-wrongnote-block)은 강의 목록과 같은 블럭이다. 들어올 때는 이번 블럭 오답만 읽고,
 * 다른 블럭은 고를 때 읽는다(지난 블럭까지 전부 읽어 느리고 헷갈렸다).
 * 맨 위 같은 크기의 스위치로 하나씩 본다(마지막에 본 쪽을 계정에 기억). 그 아래 한 줄에 강의 체크 드롭다운·별표만·
 * 전체 정답 보기가 있고, 목록은 강의별로 묶여 접힌다. 카드 오른쪽 위 X로 빼고(처음 한 번만 알림), 제목 줄의
 * 「퀴즈로 풀기」가 지금 걸러 보이는 오답을 진입 화면(교수·중요도·순서·모드 고르기)으로 넘긴다.
 * 탭의 내용은 `wrongnotes/JokboNotes.tsx`·`QuizNotes.tsx`.
 */
type Loaded<T> = { path: string | null; data: T | null; error: string };

/**
 * `path`가 바뀔 때마다(블럭을 고를 때) 새로 읽는다. 앞 블럭의 값은 새 블럭에 쓰지 않는다.
 * `undefined`는 아직 물을 곳을 모름(시간표 기다림), `null`은 물을 것이 없음(빈 목록).
 */
function useLoad<T>(path: string | null | undefined, empty: T): { data: T | null; error: string } {
  const [state, setState] = useState<Loaded<T>>({ path: null, data: null, error: "" });
  useEffect(() => {
    if (!path) return;
    let alive = true;
    api<T>(path)
      .then(data => { if (alive) setState({ path, data, error: "" }); })
      .catch((cause: unknown) => { if (alive) setState({ path, data: null, error: (cause as Error).message }); });
    return () => { alive = false; };
  }, [path]);
  if (path === null) return { data: empty, error: "" };
  if (path === undefined || state.path !== path) return { data: null, error: "" };
  return state;
}

const NO_JOKBO: JokboNotesData = { items: [], missing: 0 };
const NO_QUIZ: RootWrongNotes = { lectures: [], items: [], stars: true };

export function WrongNotePage() {
  const [source, setSource] = usePreference<Source>("studyez:wrongnote-source", "jokbo", SOURCES);
  // 블럭(2026-12-08-wrongnote-block): 들어올 때는 이번 블럭만 읽고, 다른 블럭은 고를 때 읽는다.
  const block = useNoteBlock();
  const scope = block.scope;
  const jokboPath = scope && scopedPath(JOKBO_NOTES, "event", scope === "all" ? "all" : scope.events);
  const quizPath = scope && scopedPath(QUIZ_NOTES, "lecture", scope === "all" ? "all" : scope.lectures);
  // 두 목록을 같이 받는다: 스위치의 수가 처음부터 둘 다 보인다. 한쪽을 못 읽어도 다른 쪽은 그대로 쓴다.
  const jokbo = useLoad<JokboNotesData>(scope ? jokboPath : undefined, NO_JOKBO);
  const quiz = useLoad<RootWrongNotes>(scope ? quizPath : undefined, NO_QUIZ);
  useEffect(() => { document.title = "오답노트 · Study_EZ"; }, []);

  const counts: Record<Source, number | null> = {
    jokbo: jokbo.data ? keptEntries(jokbo.data).length : jokbo.error ? 0 : null,
    quiz: quiz.data ? quiz.data.items.length : quiz.error ? 0 : null,
  };
  const switcher = <SourceSwitch source={source} counts={counts} onChange={setSource} />;
  const picker = block.picking ? <BlockPicker className="wn-block" blocks={block.blocks} value={block.course}
    current={block.current} next={block.next} onChange={block.setCourse} /> : null;
  const now = source === "jokbo" ? jokbo : quiz;
  const events = scope && scope !== "all" ? scope.events : null;

  return (
    <main className="main-quiz-learning jokbo-learning jokbo-notes wn">
      {source === "jokbo" && jokbo.data ? <JokboNotes key={jokboPath ?? "none"} data={jokbo.data} path={jokboPath} events={events}
          switcher={switcher} picker={picker} />
        : source === "quiz" && quiz.data ? <QuizNotes key={quizPath ?? "none"} data={quiz.data} switcher={switcher} picker={picker} />
        : <>
          <header className="page-head mq-head wn-head"><div className="wn-title"><h1>오답노트</h1>{picker}</div></header>
          {switcher}
          {now.error ? <p className="notice is-error">{now.error}</p> : <p className="event-panel-loading">불러오는 중…</p>}
        </>}
    </main>
  );
}
