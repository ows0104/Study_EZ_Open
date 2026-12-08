import type { RootFrame, RootView } from '../types/rootLearning';

/**
 * 평가·보류·제외가 저장되면 서버가 보일 다음 자리. 미리 받은 문항으로 바로 그린다(RootLearning·RootBatch).
 *
 * 서버(`routes/root_learning.act`)는 앞으로 넘어갈 때 제외한 문항의 과제를 건너뛴다. `skip`은 이 화면이 문항을
 * 미리 받은 뒤 제외한 문항 ID다 — 그 뒤에 받은 문항은 서버가 이미 막힘으로 표시한다.
 * 제외도 이 길로 그린다(2026-12-05-exclude-instant): 전에는 저장과 회차 읽기를 기다려 누를 때마다 멈칫했다.
 * null: 미리 받은 문항이 없거나 막혀 있다. 저장을 확인한 뒤 서버 기록을 받아 그린다.
 */
export function moveAhead(current: RootView, frame: (position: number) => RootFrame | undefined,
                          skip: ReadonlySet<string>): RootView | null {
  const moved = { ...current, version: current.version + 1, canUndo: true, blocked: null };
  for (let position = current.position + 1; position < current.count; position++) {
    const next = frame(position);
    if (!next) return null;
    if (next.task && skip.has(next.task.question.question_id)) continue;
    // 막힌 과제(제외 등)는 서버가 건너뛸 수 있다 — 서버 기록을 받아 그린다.
    if (next.blocked) return null;
    return { ...moved, position, task: next.task ? { id: next.task.id, question: next.task.question, answer: null, response: null,
      attempted: null, helped: current.mapSeen || next.task.helped, prerequisite: next.task.prerequisite,
      // 별표 값도 옮긴다 — 빠지면 RootSolve가 「옛 서버」로 보고 단추를 숨긴다(2026-12-09-star-bar-pc: 새로고침 뒤 첫 문제만 별표).
      starred: next.task.starred } : null };
  }
  return { ...moved, position: current.count, finished: true, task: null };
}

/** 제외라면 그 문항까지 건너뛸 목록. 지금 문항이 없으면 제외를 그릴 수 없다. */
export function skipAfter(current: RootView, kind: string, skip: ReadonlySet<string>): ReadonlySet<string> | null {
  if (kind !== 'exclude') return skip;
  if (!current.task) return null;
  return new Set([...skip, current.task.question.question_id]);
}
