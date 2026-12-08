import { useEffect, useMemo, useState } from "react";
import { OTHER_BLOCK, blocksOf, nextBlockOf, type Block } from "../bank/BlockPicker";
import { lectureRows } from "../bank/StudyOverview";
import { currentStudyBlock, studyBlockKey, studyBlockNames, studyCourseOf } from "../bank/studyBlocks";
import { useStudyCourse } from "../bank/useStudyCourse";
import { loadTimetable } from "../firstScreen";
import type { TimetableEvent } from "../types/lectures";

/**
 * 오답노트의 블럭(docs/changes/2026-12-08-wrongnote-block). 강의 목록과 같은 블럭·같은 기본 블럭이다.
 *
 * `scope`는 고른 블럭의 시간표 칸(족보)과 강의(`과목/runId`, 퀴즈). 오답노트는 이것만 서버에 묻는다 —
 * 들어올 때는 이번 블럭만, 다른 블럭은 고를 때 읽는다. 시간표를 못 읽으면 `scope`가 `all`(예전처럼 전부)이다.
 */
export type NoteScope = "all" | { events: string[]; lectures: string[] };

const NONE: TimetableEvent[] = [];

export function useNoteBlock() {
  const [events, setEvents] = useState<TimetableEvent[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    loadTimetable()
      .then(got => { if (alive) setEvents(got.events); })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, []);

  const list = events ?? NONE;
  const rows = useMemo(() => lectureRows(list), [list]);
  const [course, setCourse] = useStudyCourse(list);
  // useStudyCourse가 고른 기본 블럭과 같은 규칙(강의 목록과 같다).
  const automatic = useMemo(() => currentStudyBlock(list), [list, course]);
  const blocks: Block[] = useMemo(() => blocksOf(rows), [rows]);
  const next = nextBlockOf(blocks, automatic);

  const scope = useMemo<NoteScope | null>(() => {
    if (failed) return "all";
    if (!events) return null;
    // 칸은 시간표에서 바로 고른다: 강의 줄은 같은 강의가 붙은 칸(1·2시간째)을 하나로 합쳐 칸 ID가 하나만 남는다.
    // 블럭 이름은 lectureRows와 같은 규칙이고, 칸도 lectureRows가 싣는 것(강의가 붙었거나 수업·실습)만.
    const names = studyBlockNames(events);
    const ids = events.filter(e => (e.lectures.length || e.category === "lecture" || e.category === "practice")
      && (names.get(studyBlockKey(studyCourseOf(e, events))) || OTHER_BLOCK) === course).map(e => e.id);
    const lectures = rows.filter(r => r.course === course && r.runId).map(r => `${r.subject}/${r.runId}`);
    return { events: [...new Set(ids)], lectures: [...new Set(lectures)] };
  }, [failed, events, rows, course]);

  return { scope, blocks, course, current: automatic, next, setCourse, picking: Boolean(events && blocks.length) };
}

/** 서버 경로. `null`이면 물을 것이 없다(이 블럭에 칸·강의가 없음). */
export function scopedPath(base: string, name: "event" | "lecture", values: string[] | "all"): string | null {
  if (values === "all") return base;
  if (!values.length) return null;
  return `${base}?${new URLSearchParams(values.map(v => [name, v]))}`;
}
