/**
 * 족보 본문에 붙어 있는 보기(가. 나. 다. / (가) (나) / ㄱ. ㄴ. / a. b.)를 찾아 나눈다(2026-12-09-jokbo-stem-list).
 *
 * 족보 PDF에서 읽은 본문은 줄바꿈이 빠져 「…고르시오. 가. … 나. … 다. …」처럼 한 문단이다.
 * 데이터는 원문 그대로 두고, 화면에서만 보기마다 한 줄씩 그려 번호 뒤로 들여 감기게 한다.
 *
 * 잘못 자르지 않으려고 보기로 보는 조건을 좁게 둔다:
 * - 표지는 본문 처음이나 공백 바로 뒤에서만(「증가.」「있다.」의 끝 글자는 표지가 아니다).
 * - 첫 표지(가·ㄱ·a)부터 차례대로 둘 이상 이어져야 한다. 같은 꼴((가)면 끝까지 (가) 꼴)만 잇는다.
 * - 로마자는 표지 뒤에 공백이나 한글이 와야 한다(「e.g.」 같은 것을 피하려고).
 * - 같은 표지가 빈칸만 두고 두 번 나오면 뒤의 것이 표지다(줄 끝에서 끊긴 「…연구이 다. 다. 대부분이」).
 * - 두 번째 묶음(A 그룹 가·나·다 뒤의 B 그룹 a·b·c) 바로 앞의 「B 그룹:」「[B그룹]」은 앞 보기 끝에서 떼어 묶음 제목으로 둔다.
 */
export type StemItem = { mark: string; text: string; head?: string };
export type StemSplit = { lead: string; items: StemItem[] };

const FAMILIES: { letters: string; latin?: boolean }[] = [
  { letters: "가나다라마바사아자차카타파하" },
  { letters: "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ" },
  { letters: "abcdefghij", latin: true },
];
const FORMS: { pattern: (c: string) => string; key: string }[] = [
  { key: "dot", pattern: c => `${c}\\.` },
  { key: "close", pattern: c => `${c}\\)` },
  { key: "paren", pattern: c => `\\(${c}\\)` },
];

type Mark = { at: number; mark: string; index: number };

function chain(text: string, letters: string, latin: boolean, form: (c: string) => string): Mark[] {
  const re = new RegExp(`(^|\\s)(${form(`([${letters}])`)})(?=${latin ? "\\s|[가-힣]" :"\\s|[^\\s.)]"})`, "g");
  const marks: Mark[] = [];
  for (let m = re.exec(text); m; m = re.exec(text)) {
    marks.push({ at: m.index + m[1].length, mark: m[2], index: letters.indexOf(m[3]) });
  }
  // 첫 표지마다 거기서부터 차례대로 이어 보고, 둘 이상 이어지는 첫 사슬을 쓴다.
  for (let s = 0; s < marks.length; s++) {
    if (marks[s].index !== 0) continue;
    const out = [marks[s]];
    for (let k = s + 1; k < marks.length; k++) {
      const last = out[out.length - 1];
      if (marks[k].index === last.index && !text.slice(last.at + last.mark.length, marks[k].at).trim()) {
        out[out.length - 1] = marks[k];
      } else if (marks[k].index === out.length) out.push(marks[k]);
    }
    if (out.length >= 2) return out;
  }
  return [];
}

const GROUP_HEAD = /\s+(\[[^\]\n]{1,12}\]|[A-Z]\s?그룹\s?:?)$/;

/** 보기가 없으면 null — 본문을 그대로 그린다. */
export function splitStemList(text: string): StemSplit | null {
  const cuts = new Map<number, { mark: string; first: boolean }>();
  for (const f of FAMILIES) {
    for (const form of FORMS) {
      chain(text, f.letters, Boolean(f.latin), form.pattern).forEach((m, i) => {
        if (!cuts.has(m.at)) cuts.set(m.at, { mark: m.mark, first: i === 0 });
      });
    }
  }
  if (!cuts.size) return null;
  const at = [...cuts.keys()].sort((a, b) => a - b);
  const items: StemItem[] = at.map((start, i) => {
    const mark = cuts.get(start)!.mark;
    return { mark, text: text.slice(start + mark.length, at[i + 1] ?? text.length).trim() };
  });
  for (let i = 1; i < items.length; i++) {
    if (!cuts.get(at[i])!.first) continue;
    const m = items[i - 1].text.match(GROUP_HEAD);
    if (m && m.index) {
      items[i - 1].text = items[i - 1].text.slice(0, m.index).trim();
      items[i].head = m[1];
    }
  }
  return { lead: text.slice(0, at[0]).trim(), items };
}
