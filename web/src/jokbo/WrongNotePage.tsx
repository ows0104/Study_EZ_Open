import { useEffect, useState } from "react";
import { api } from "../api";
import { usePreference } from "../preferences";
import type { JokboNotes as JokboNotesData } from "../types/jokbo";
import type { RootWrongNotes } from "../types/rootLearning";
import { JokboNotes, keptEntries } from "../wrongnotes/JokboNotes";
import { QuizNotes } from "../wrongnotes/QuizNotes";
import { SOURCES, SourceSwitch, type Source } from "../wrongnotes/parts";
import "../bank/main-quiz.css";
import "./jokbo.css";
import "../wrongnotes/wrong-notes.css";

/**
 * 오답노트(좌측 메뉴). 2026-12-08 개편(docs/changes/2026-12-08-wrong-notes-redesign): 족보와 퀴즈(복습 퀴즈) 두 탭.
 *
 * 맨 위 같은 크기의 스위치로 하나씩 본다(마지막에 본 쪽을 이 기기에 기억). 그 아래 한 줄에 강의 체크 드롭다운·별표만·
 * 전체 정답 보기가 있고, 목록은 강의별로 묶여 접힌다. 카드 오른쪽 위 X로 빼고(처음 한 번만 알림), 제목 줄의
 * 「퀴즈로 풀기」가 지금 걸러 보이는 오답을 진입 화면(교수·중요도·순서·모드 고르기)으로 넘긴다.
 * 탭의 내용은 `wrongnotes/JokboNotes.tsx`·`QuizNotes.tsx`.
 */
type Loaded<T> = { data: T | null; error: string };

function useLoad<T>(path: string): Loaded<T> {
  const [state, setState] = useState<Loaded<T>>({ data: null, error: "" });
  useEffect(() => {
    let alive = true;
    api<T>(path)
      .then(data => { if (alive) setState({ data, error: "" }); })
      .catch((cause: unknown) => { if (alive) setState({ data: null, error: (cause as Error).message }); });
    return () => { alive = false; };
  }, [path]);
  return state;
}

export function WrongNotePage() {
  const [source, setSource] = usePreference<Source>("studyez-wrongnote-source", "jokbo", SOURCES);
  // 두 목록을 같이 받는다: 스위치의 수가 처음부터 둘 다 보인다. 한쪽을 못 읽어도 다른 쪽은 그대로 쓴다.
  const jokbo = useLoad<JokboNotesData>("/api/jokbo/wrong-notes");
  const quiz = useLoad<RootWrongNotes>("/api/root-learning/wrong-notes");
  useEffect(() => { document.title = "오답노트 · Study_EZ"; }, []);

  const counts: Record<Source, number | null> = {
    jokbo: jokbo.data ? keptEntries(jokbo.data).length : jokbo.error ? 0 : null,
    quiz: quiz.data ? quiz.data.items.length : quiz.error ? 0 : null,
  };
  const switcher = <SourceSwitch source={source} counts={counts} onChange={setSource} />;
  const now = source === "jokbo" ? jokbo : quiz;

  return (
    <main className="main-quiz-learning jokbo-learning jokbo-notes wn">
      {source === "jokbo" && jokbo.data ? <JokboNotes data={jokbo.data} switcher={switcher} />
        : source === "quiz" && quiz.data ? <QuizNotes data={quiz.data} switcher={switcher} />
        : <>
          <header className="page-head mq-head wn-head"><div><h1>오답노트</h1></div></header>
          {switcher}
          {now.error ? <p className="notice is-error">{now.error}</p> : <p className="event-panel-loading">불러오는 중…</p>}
        </>}
    </main>
  );
}
