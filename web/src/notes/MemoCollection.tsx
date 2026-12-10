import { useEffect, useState } from 'react';
import { api } from '../api';
import { MemoText } from '../bank/MemoText';
import { Icon } from '../shell/icons';
import { formatUpdated } from './NoteEditor';
import '../bank/main-quiz.css';

/**
 * 자유 노트의 「메모 모음」(docs/changes/2026-12-10-memo-collection, 사용자 「족보/퀴즈 메모에 한 메모가 자유메모(전체)에서
 * 모아서 볼 수 있는 게시글이 자동으로 생겼으면 … 대제목으로 각 단원(강의록)의 제목 … 중제목으로 퀴즈인지 족보 메모인지 …
 * 메모 내용은 각 항목 아래에 추가한 순서대로」).
 *
 * 저장하는 글이 아니다 — 열 때마다 퀴즈·족보의 「내 메모」를 서버가 모아 준다. 그래서 메모를 고치면 따라 바뀌고,
 * 여기서는 고치지 않는다(고치는 곳은 그 문제의 답 화면). 메모는 문제에서 보이는 대로 마크다운으로 그린다.
 */
export type MemoEntry = { id: string; question: string; text: string; at: string };
export type MemoLecture = { key: string; title: string; date: string; quiz: MemoEntry[]; jokbo: MemoEntry[] };
export type MemoCollectionData = { updatedAt: string; lectures: MemoLecture[] };

export const MEMO_COLLECTION_TITLE = '메모 모음';
const PATH = '/api/me/memo-collection';

/** 목록의 「메모 모음」 줄과 본문이 같이 쓴다. 메모가 하나도 없으면 lectures가 비어 줄을 그리지 않는다. */
export function useMemoCollection(userId: string) {
  const [data, setData] = useState<MemoCollectionData | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!userId) return;
    let alive = true;
    api<MemoCollectionData>(PATH)
      .then((got) => { if (alive) { setData(got); setError(''); } })
      .catch((cause) => { if (alive) setError((cause as Error).message); });
    return () => { alive = false; };
  }, [userId]);
  return { data, error };
}

function Entries({ entries }: { entries: MemoEntry[] }) {
  return (
    <ol className="memo-collection-list">
      {entries.map((entry) => (
        <li key={entry.id}>
          {entry.question ? <p className="memo-collection-question">{entry.question}</p> : null}
          <MemoText text={entry.text} />
        </li>
      ))}
    </ol>
  );
}

export function MemoCollection({ data }: { data: MemoCollectionData }) {
  return (
    <div className="nb-editor memo-collection">
      <div className="nb-title">{MEMO_COLLECTION_TITLE}</div>
      <dl className="nb-props">
        <div>
          <dt><Icon.calendar /> 수정</dt>
          <dd className="nb-prop-text">{formatUpdated(data.updatedAt)}</dd>
        </div>
      </dl>
      {data.lectures.map((lecture) => (
        <section key={lecture.key} className="memo-collection-lecture">
          <h2 className="nb-text is-h1">{lecture.title}</h2>
          {lecture.quiz.length ? <>
            <h3 className="nb-text is-h2">퀴즈 메모</h3>
            <Entries entries={lecture.quiz} />
          </> : null}
          {lecture.jokbo.length ? <>
            <h3 className="nb-text is-h2">족보 메모</h3>
            <Entries entries={lecture.jokbo} />
          </> : null}
        </section>
      ))}
    </div>
  );
}
