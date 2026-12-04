import type { JokboDoc, JokboItem } from "../types/jokbo";

/**
 * 족보 진입 화면의 고르기(2026-11-13 사용자 지시).
 *
 * 「같은 교수만」 · 「다른 교수까지」. 「다른 교수까지」를 고르면 같은 교수가 아닌
 * 연도가 「2020 석승혁」처럼 하나씩 버튼으로 서고, 「전체」가 그 전부를 켜고 끈다.
 * 같은 교수 기출도 해가 둘 이상이면 연도 버튼으로 고른다(2026-12-03 사용자 「같은 교수여도 연도 선택해서 풀도록」).
 * 고른 같은 교수 연도는 「같은 교수만」·「다른 교수까지」 둘 다에 들어간다.
 */
export type JokboScope = "same" | "more";

/** 한 해의 한 출제 구획. 버튼 하나다. */
export type OtherYear = {
  key: string;
  label: string;
  year: string;
  professors: string[];
  itemIds: string[];
};

export function sameItemIds(doc: JokboDoc): string[] {
  return doc.sections.filter(s => s.kind === "same").flatMap(s => s.itemIds);
}

export function otherYears(doc: JokboDoc): OtherYear[] {
  return yearButtons(doc, false);
}

/** 같은 교수 연도 버튼. 교수가 화면 머리에 있으니 이름은 연도만(같은 해에 둘이면 교수도). */
export function sameYears(doc: JokboDoc): OtherYear[] {
  const ys = yearButtons(doc, true);
  const count = new Map<string, number>();
  for (const y of ys) count.set(y.year, (count.get(y.year) ?? 0) + 1);
  return ys.map(y => (count.get(y.year)! > 1 ? y : { ...y, label: y.year }));
}

function yearButtons(doc: JokboDoc, same: boolean): OtherYear[] {
  const byId = new Map(doc.items.map(it => [it.id, it]));
  const out: OtherYear[] = [];
  for (const section of doc.sections) {
    if ((section.kind === "same") !== same) continue;
    for (const year of section.years) {
      // 합친 문제는 나온 해 어느 버튼에서든 들어간다.
      const ids = section.itemIds.filter(id => yearsOf(byId.get(id)).includes(year));
      if (!ids.length) continue;
      const who = section.professors.length ? section.professors.join(", ") : "교수 미상";
      const key = `${year}|${section.professors.join(",")}`;
      out.push({ key: same ? `same|${key}` : key, label: `${year} ${who}`, year, professors: section.professors, itemIds: ids });
    }
  }
  // 최신 연도부터. 같은 해에 교수가 둘이면 원래 구획 순서.
  return out.map((y, i) => ({ y, i })).sort((a, b) => b.y.year.localeCompare(a.y.year) || a.i - b.i).map(({ y }) => y);
}

/** 고른 같은 교수 연도의 문항. `sameOn`이 없거나 연도를 다 켰으면 같은 교수 문항 전부(문서 순서). */
function pickedSameIds(doc: JokboDoc, sameOn?: Set<string>): string[] {
  const all = sameItemIds(doc);
  if (!sameOn) return all;
  const ys = sameYears(doc);
  if (ys.every(y => sameOn.has(y.key))) return all;
  const on = new Set(ys.filter(y => sameOn.has(y.key)).flatMap(y => y.itemIds));
  return all.filter(id => on.has(id));
}

export function yearsOf(item: JokboItem | undefined): string[] {
  return item ? (item.years?.length ? item.years : [item.yearLabel]) : [];
}

/**
 * 고른 범위의 문항. 고른 같은 교수 연도(`sameOn`, 없으면 전부) → 고른 다른 교수 연도(최신부터) 순서.
 * 합친 문제는 한 번만. 변형 묶음은 처음 나온 자리에 모아 이어서 낸다(바뀐 선지를 견주게).
 *
 * `order = "old"`(2026-11-26 사용자 「오래된 해부터」): 교수 구분 없이 대표 연도 오름차순. 같은 해는 위 순서 그대로.
 */
export function pickItems(doc: JokboDoc, scope: JokboScope, years: Set<string>, order: JokboOrder = "new", sameOn?: Set<string>): JokboItem[] {
  const byId = new Map(doc.items.map(it => [it.id, it]));
  const ids = pickedSameIds(doc, sameOn);
  if (scope === "more") for (const y of otherYears(doc)) if (years.has(y.key)) ids.push(...y.itemIds);
  const picked = [...new Set(ids)].map(id => byId.get(id)).filter((it): it is JokboItem => Boolean(it));
  if (order === "old") {
    const ranked = picked.map((it, i) => ({ it, i })).sort((a, b) => a.it.year - b.it.year || a.i - b.i).map(({ it }) => it);
    return groupVariants(ranked);
  }
  return groupVariants(picked);
}

/** 진입 화면의 순서. `new`가 기본(같은 교수 → 다른 교수, 각각 최신부터). */
export type JokboOrder = "new" | "old";

export function groupVariants(items: JokboItem[]): JokboItem[] {
  const out: JokboItem[] = [];
  const placed = new Set<string>();
  for (const it of items) {
    if (placed.has(it.id)) continue;
    const group = it.variantGroup ? items.filter(x => x.variantGroup === it.variantGroup) : [it];
    for (const g of group) { out.push(g); placed.add(g.id); }
  }
  return out;
}

function norm(text: string): string {
  return text.replace(/\s+/g, "").toLowerCase();
}

/** 앞서 푼 변형과 견주어 바뀐 선지(0부터). 앞선 변형이 없으면 빈 배열. */
export function changedChoices(item: JokboItem, previous: JokboItem | undefined): number[] {
  if (!previous || !item.variantGroup || previous.variantGroup !== item.variantGroup) return [];
  const before = new Set(previous.choices.map(norm));
  return item.choices.flatMap((c, i) => (before.has(norm(c)) ? [] : [i]));
}

/** 같은 교수 문항이 없으면(교수가 바뀐 강의·CBL) 처음부터 「다른 교수까지」·전체다. */
export function defaultScope(doc: JokboDoc): JokboScope {
  return sameItemIds(doc).length ? "same" : "more";
}

export type Verdict = "correct" | "wrong" | "ungraded";

/**
 * 고른 선지의 채점. `answers`는 1부터 센다.
 * one_of 는 인정 답 중 하나만 맞으면, all_of 는 인정 답 전부를 정확히 골라야 맞다.
 * 전원 정답은 무엇이든 맞고, 답안지에 답이 없으면 채점하지 않는다.
 */
export function grade(item: JokboItem, picked: number[]): Verdict {
  if (item.answerStatus === "missing") return "ungraded";
  if (item.answerStatus === "all-correct") return picked.length ? "correct" : "wrong";
  const set = new Set(picked);
  if (item.answerMode === "all_of") {
    return set.size === item.answers.length && item.answers.every(a => set.has(a)) ? "correct" : "wrong";
  }
  return picked.length === 1 && item.answers.includes(picked[0]) ? "correct" : "wrong";
}

/** 몇 개를 골라야 확인할 수 있나. one_of 는 1, all_of 는 인정 답 수. */
export function needed(item: JokboItem): number {
  return item.answerMode === "all_of" && item.answers.length > 1 ? item.answers.length : 1;
}

/** 그 문항의 출제 교수(구획에서). */
export function professorsOf(doc: JokboDoc, itemId: string): { kind: string; professors: string[] } {
  const s = doc.sections.find(sec => sec.itemIds.includes(itemId));
  return { kind: s?.kind ?? "unknown", professors: s?.professors ?? [] };
}
