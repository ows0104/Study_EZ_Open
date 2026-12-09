/**
 * 「내 메모」의 마크다운 해석(docs/changes/2026-12-09-quiz-memo, 사용자 「메모가 md파일을 표시할 수 있게」).
 *
 * 글 → 나무(Block[])까지만 한다. 그리기는 MemoText.tsx — HTML 문자열을 만들지 않으므로 메모 속 태그는 글자로만 보인다.
 * 지원: 제목(#), 굵게·기울임·취소선, `코드`, 코드 블록(```), 목록(-, 1.)과 들여쓴 하위 목록, 할 일([ ]), 인용(>), 가로줄, 표, 링크.
 * 마크다운을 모르고 쓴 옛 메모가 달라 보이지 않게, 문단 안의 줄바꿈은 그대로 줄바꿈이다.
 * 이 파일은 React를 모른다(web/tests/memo-markdown.test.cjs가 그대로 읽는다).
 */
export type Inline =
  | { t: 'text'; v: string }
  | { t: 'code'; v: string }
  | { t: 'strong' | 'em' | 'del'; c: Inline[] }
  | { t: 'link'; href: string; c: Inline[] };
export type ListItem = { checked: boolean | null; blocks: Block[] };
export type Block =
  | { t: 'heading'; level: number; c: Inline[] }
  | { t: 'paragraph'; lines: Inline[][] }
  | { t: 'code'; v: string }
  | { t: 'quote'; blocks: Block[] }
  | { t: 'list'; ordered: boolean; start: number; items: ListItem[] }
  | { t: 'table'; head: Inline[][]; align: ('left' | 'center' | 'right' | null)[]; rows: Inline[][][] }
  | { t: 'hr' };

const MAX_DEPTH = 6;
const SAFE_URL = /^(https?:\/\/|mailto:)[^\s<>"]+$/i;

// ───────────────────────────────────────────────────────── 줄 안

const INLINE = new RegExp([
  '\\\\([\\\\`*_{}\\[\\]()#+\\-.!|~>])',                  // 1 \로 막은 기호
  '(`+)([\\s\\S]*?[^`])\\2(?!`)',                          // 2·3 `코드`
  '!?\\[([^\\]\\n]*)\\]\\(\\s*<?([^\\s)>]+)>?(?:\\s+"[^"\\n]*")?\\s*\\)', // 4·5 [글](주소), ![글](주소)
  '<((?:https?:\\/\\/|mailto:)[^\\s<>]+)>',                 // 6 <주소>
  '(https?:\\/\\/[^\\s<>]+)',                               // 7 맨 주소
  '\\*\\*(?=\\S)([\\s\\S]*?\\S)\\*\\*',                     // 8 **굵게**
  '(?<![A-Za-z0-9])__(?=\\S)([\\s\\S]*?\\S)__(?![A-Za-z0-9])', // 9 __굵게__
  '~~(?=\\S)([\\s\\S]*?\\S)~~',                             // 10 ~~취소선~~
  '\\*(?=[^\\s*])([^*\\n]*?[^\\s*])\\*(?!\\*)',             // 11 *기울임*
  '(?<![A-Za-z0-9_])_(?=[^\\s_])([^_\\n]*?[^\\s_])_(?![A-Za-z0-9_])', // 12 _기울임_
].join('|'), 'g');

function push(out: Inline[], text: string) {
  if (!text) return;
  const last = out[out.length - 1];
  if (last && last.t === 'text') last.v += text; else out.push({ t: 'text', v: text });
}

export function parseInline(source: string, depth = 0): Inline[] {
  const out: Inline[] = [];
  if (depth > MAX_DEPTH) { push(out, source); return out; }
  const pattern = new RegExp(INLINE.source, 'g');
  let at = 0;
  for (let m = pattern.exec(source); m; m = pattern.exec(source)) {
    push(out, source.slice(at, m.index));
    at = m.index + m[0].length;
    if (m[1] !== undefined) push(out, m[1]);
    else if (m[2] !== undefined) out.push({ t: 'code', v: m[3].replace(/^ (.*\S.*) $/s, '$1') });
    else if (m[5] !== undefined) {
      if (SAFE_URL.test(m[5])) out.push({ t: 'link', href: m[5], c: m[4] ? parseInline(m[4], depth + 1) : [{ t: 'text', v: m[5] }] });
      else push(out, m[0]);
    } else if (m[6] !== undefined) out.push({ t: 'link', href: m[6], c: [{ t: 'text', v: m[6] }] });
    else if (m[7] !== undefined) {
      // 문장 끝의 마침표·괄호는 주소가 아니다.
      const url = m[7].replace(/[.,;:!?)\]'"]+$/, '');
      out.push({ t: 'link', href: url, c: [{ t: 'text', v: url }] });
      at -= m[7].length - url.length;
      pattern.lastIndex = at;
    } else if (m[8] !== undefined || m[9] !== undefined) out.push({ t: 'strong', c: parseInline(m[8] ?? m[9], depth + 1) });
    else if (m[10] !== undefined) out.push({ t: 'del', c: parseInline(m[10], depth + 1) });
    else out.push({ t: 'em', c: parseInline(m[11] ?? m[12], depth + 1) });
  }
  push(out, source.slice(at));
  return out;
}

// ───────────────────────────────────────────────────────── 줄 묶음

const FENCE = /^ {0,3}(`{3,}|~{3,})(.*)$/;
const HEADING = /^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$/;
const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const QUOTE = /^ {0,3}>[ \t]?/;
const ITEM = /^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+(.*)|[ \t]*)$/;
const TABLE_RULE = /^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$/;
const blank = (line: string) => !line.trim();
const indentOf = (line: string) => line.length - line.trimStart().length;

function cells(line: string): string[] {
  const body = line.trim().replace(/^\|/, '').replace(/(?<!\\)\|$/, '');
  return body.split(/(?<!\\)\|/).map(cell => cell.trim().replace(/\\\|/g, '|'));
}

/** 이 줄에서 문단이 끊기는가(다른 묶음의 시작). */
function startsBlock(lines: string[], i: number): boolean {
  const line = lines[i];
  return FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line)
    || (ITEM.test(line) && indentOf(line) <= 3)
    || (line.includes('|') && i + 1 < lines.length && TABLE_RULE.test(lines[i + 1]) && lines[i + 1].includes('-'));
}

function parseList(lines: string[], from: number, depth: number): { block: Block; next: number } {
  const first = ITEM.exec(lines[from])!;
  const base = first[1].length;
  const ordered = /\d/.test(first[2]);
  const kind = ordered ? first[2].slice(-1) : first[2];
  const items: ListItem[] = [];
  let i = from;
  while (i < lines.length) {
    const m = ITEM.exec(lines[i]);
    if (!m || m[1].length < base || m[1].length > base + 1) break;
    if (/\d/.test(m[2]) !== ordered || (ordered ? m[2].slice(-1) : m[2]) !== kind) break;
    let content = m[3] ?? '';
    const task = /^\[([ xX])\][ \t]+(.*)$/.exec(content);
    if (task) content = task[2];
    const own = [content];
    i += 1;
    // 이 항목에 딸린 줄: 표시보다 깊게 들여쓴 줄, 그리고 그런 줄이 뒤따르는 빈 줄.
    while (i < lines.length) {
      if (blank(lines[i])) {
        let j = i;
        while (j < lines.length && blank(lines[j])) j += 1;
        if (j >= lines.length || indentOf(lines[j]) < base + 2) break;
        own.push('');
        i += 1;
        continue;
      }
      if (indentOf(lines[i]) < base + 2) break;
      own.push(lines[i]);
      i += 1;
    }
    const cut = Math.min(...own.slice(1).filter(line => !blank(line)).map(indentOf), Infinity);
    const body = own.map((line, index) => (index && cut !== Infinity ? line.slice(Math.min(cut, indentOf(line))) : line));
    items.push({ checked: task ? task[1] !== ' ' : null, blocks: parseBlocks(body, depth + 1) });
    // 항목 사이의 빈 줄은 건너뛴다(뒤에 같은 목록의 항목이 이어질 때만).
    let j = i;
    while (j < lines.length && blank(lines[j])) j += 1;
    if (j > i && j < lines.length && ITEM.test(lines[j]) && indentOf(lines[j]) >= base && indentOf(lines[j]) <= base + 1) i = j;
  }
  return { block: { t: 'list', ordered, start: ordered ? Number(first[2].slice(0, -1)) : 1, items }, next: i };
}

function parseBlocks(lines: string[], depth: number): Block[] {
  const out: Block[] = [];
  let i = 0;
  const paragraph = (rows: string[]) => out.push({ t: 'paragraph', lines: rows.map(row => parseInline(row.trim())) });
  if (depth > MAX_DEPTH) { if (lines.some(line => !blank(line))) paragraph(lines.filter(line => !blank(line))); return out; }
  while (i < lines.length) {
    const line = lines[i];
    if (blank(line)) { i += 1; continue; }
    let m: RegExpExecArray | null;
    if ((m = FENCE.exec(line))) {
      const mark = m[1];
      const body: string[] = [];
      i += 1;
      while (i < lines.length) {
        const close = /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(lines[i]);
        if (close && close[1][0] === mark[0] && close[1].length >= mark.length) { i += 1; break; }
        body.push(lines[i]);
        i += 1;
      }
      out.push({ t: 'code', v: body.join('\n') });
    } else if ((m = HEADING.exec(line))) {
      out.push({ t: 'heading', level: m[1].length, c: parseInline(m[2]) });
      i += 1;
    } else if (RULE.test(line)) {
      out.push({ t: 'hr' });
      i += 1;
    } else if (QUOTE.test(line)) {
      const body: string[] = [];
      while (i < lines.length && QUOTE.test(lines[i])) { body.push(lines[i].replace(QUOTE, '')); i += 1; }
      out.push({ t: 'quote', blocks: parseBlocks(body, depth + 1) });
    } else if (ITEM.test(line) && indentOf(line) <= 3) {
      const got = parseList(lines, i, depth);
      out.push(got.block);
      i = got.next;
    } else if (line.includes('|') && i + 1 < lines.length && TABLE_RULE.test(lines[i + 1]) && lines[i + 1].includes('-')) {
      const head = cells(line);
      const align = cells(lines[i + 1]).map(cell => (
        cell.startsWith(':') && cell.endsWith(':') ? 'center' : cell.endsWith(':') ? 'right' : cell.startsWith(':') ? 'left' : null));
      const rows: Inline[][][] = [];
      i += 2;
      while (i < lines.length && !blank(lines[i]) && lines[i].includes('|')) {
        const row = cells(lines[i]);
        rows.push(head.map((_, column) => parseInline(row[column] ?? '')));
        i += 1;
      }
      out.push({ t: 'table', head: head.map(cell => parseInline(cell)), align: head.map((_, column) => align[column] ?? null), rows });
    } else {
      const rows = [line];
      i += 1;
      while (i < lines.length && !blank(lines[i]) && !startsBlock(lines, i)) { rows.push(lines[i]); i += 1; }
      paragraph(rows);
    }
  }
  return out;
}

export function parseMemo(text: string): Block[] {
  return parseBlocks(text.replace(/\r\n?/g, '\n').replace(/\t/g, '    ').split('\n'), 0);
}
