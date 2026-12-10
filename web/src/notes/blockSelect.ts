import type { NoteBlock, NoteBlockType } from '../types/notes';
import { depth, MAX_INDENT, MAX_TABLE_COLS, MAX_TABLE_ROWS, subtreeEnd } from './blockTree';

/**
 * 자유 노트 여러 블록 선택(2026-12-10 사용자 「여러 블럭을 한꺼번에 드래그할 수가 없어」).
 * 블록마다 편집 칸이 따로라 브라우저 글 선택은 한 칸을 넘지 못한다. 그래서 칸 밖으로 끌면 블록 단위로 고른다.
 * 고른 블록은 md 글(다른 곳에 붙일 때)과 블록 그대로(이 편집기에 붙일 때) 두 가지로 복사한다.
 * DOM 없이 계산한다.
 */

/** 이 편집기끼리 복사·붙여넣기할 때 쓰는 클립보드 형식. 색·토글·콜아웃까지 그대로 옮긴다. */
export const BLOCKS_MIME = 'application/x-studyez-note-blocks';

type Tree = Pick<NoteBlock, 'id' | 'type' | 'indent' | 'open'>;

/** anchor~focus 블록과 마지막 블록의 하위까지(접힌 토글 안 포함). [시작, 끝) 위치. */
export function pickedRange(blocks: Tree[], anchorId: string, focusId: string): [number, number] | null {
  const a = blocks.findIndex((b) => b.id === anchorId);
  const f = blocks.findIndex((b) => b.id === focusId);
  if (a < 0 || f < 0) return null;
  const start = Math.min(a, f);
  let end = subtreeEnd(blocks, Math.max(a, f));
  // 앞쪽 블록의 하위가 더 길게 이어지면 그것도 함께(하위만 떼어 두지 않는다).
  for (let i = start; i < end; i++) end = Math.max(end, subtreeEnd(blocks, i));
  return [start, end];
}

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };

const decode = (s: string) => s.replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (m, e: string) => {
  if (e[0] === '#') {
    const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
    return Number.isFinite(n) ? String.fromCodePoint(n) : m;
  }
  return ENTITIES[e.toLowerCase()] ?? m;
});

/** 저장된 블록 HTML → 한 줄 md(굵게·기울임·취소선·코드만 남긴다). 코드 블록은 줄바꿈을 살린다. */
export function htmlToMd(html: string, keepLines = false): string {
  const marked = html
    .replace(/<br\s*\/?>/gi, keepLines ? '\n' : ' ')
    .replace(/<\/(div|p)>\s*<(div|p)[^>]*>/gi, keepLines ? '\n' : ' ')
    .replace(/<(b|strong)(\s[^>]*)?>/gi, '**').replace(/<\/(b|strong)>/gi, '**')
    .replace(/<(i|em)(\s[^>]*)?>/gi, '*').replace(/<\/(i|em)>/gi, '*')
    .replace(/<(s|strike|del)(\s[^>]*)?>/gi, '~~').replace(/<\/(s|strike|del)>/gi, '~~')
    .replace(/<code(\s[^>]*)?>/gi, '`').replace(/<\/code>/gi, '`')
    .replace(/<[^>]+>/g, '');
  const text = decode(marked).replace(/​/g, '');
  return keepLines ? text : text.replace(/\s*\n\s*/g, ' ');
}

const cellMd = (html: string) => htmlToMd(html).replace(/\|/g, '\\|').trim();

/** 고른 블록 → md 글. 붙여넣기 해석(parsePaste)이 같은 블록으로 되돌릴 수 있는 모양으로 쓴다. */
export function blocksToMarkdown(blocks: NoteBlock[]): string {
  const base = blocks.length ? Math.min(...blocks.map(depth)) : 0;
  const counters: number[] = [];
  const out: string[] = [];
  for (const b of blocks) {
    const d = depth(b) - base;
    const pad = '  '.repeat(d);
    counters.length = d + 1;
    if (b.type !== 'number') counters[d] = 0;
    const text = b.type === 'code' ? htmlToMd(b.html, true) : htmlToMd(b.html);
    switch (b.type) {
      case 'h1': out.push(`${pad}# ${text}`); break;
      case 'h2': out.push(`${pad}## ${text}`); break;
      case 'h3': out.push(`${pad}### ${text}`); break;
      case 'bullet':
      case 'toggle': out.push(`${pad}- ${text}`); break;
      case 'number':
        counters[d] = (counters[d] ?? 0) + 1;
        out.push(`${pad}${counters[d]}. ${text}`);
        break;
      case 'todo': out.push(`${pad}- [${b.checked ? 'x' : ' '}] ${text}`); break;
      case 'quote':
      case 'callout': out.push(`${pad}> ${text}`); break;
      case 'code': out.push(`${pad}\`\`\``, ...text.split('\n').map((l) => pad + l), `${pad}\`\`\``); break;
      case 'divider': out.push(`${pad}---`); break;
      case 'image': break;
      case 'table': {
        const rows = b.rows?.length ? b.rows : [['']];
        const line = (r: string[]) => `${pad}| ${r.map(cellMd).join(' | ')} |`;
        out.push(line(rows[0]), `${pad}|${rows[0].map(() => ' --- ').join('|')}|`, ...rows.slice(1).map(line));
        break;
      }
      default: out.push(text ? pad + text : '');
    }
  }
  return out.join('\n');
}

const TYPES = new Set<NoteBlockType>(['text', 'h1', 'h2', 'h3', 'bullet', 'number', 'todo', 'quote', 'callout', 'code', 'divider', 'image', 'toggle', 'table']);

/** 클립보드에 싣는 블록(id는 붙일 때 새로 만든다). 사진은 어느 노트의 사진인지 함께 싣는다. */
export function encodeBlocks(noteId: string, blocks: NoteBlock[]): string {
  // 저장되는 칸만 싣는다(편집기 내부의 rev 등은 뺀다).
  const pick = ({ type, html, checked, image, indent, open, rows, header }: NoteBlock) => ({ type, html, checked, image, indent, open, rows, header });
  return JSON.stringify({ v: 1, noteId, blocks: blocks.map(pick) });
}

/**
 * 클립보드 블록을 읽는다. 모양이 틀리면 null(그때는 md 글로 붙인다).
 * 사진은 그 노트에 묶여 있어 다른 노트에 붙이면 빼고, 들여쓰기는 첫 블록을 `indent`에 맞춘다.
 * HTML은 그릴 때 sanitizeNoteHtml을 거친다.
 */
export function decodeBlocks(text: string, noteId: string, indent: number): Omit<NoteBlock, 'id'>[] | null {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return null;
  }
  const raw = (data as { v?: unknown; noteId?: unknown; blocks?: unknown })?.blocks;
  if ((data as { v?: unknown }).v !== 1 || !Array.isArray(raw)) return null;
  const sameNote = (data as { noteId?: unknown }).noteId === noteId;
  const out: Omit<NoteBlock, 'id'>[] = [];
  for (const item of raw) {
    const b = item as Partial<NoteBlock>;
    if (!b || typeof b !== 'object' || !TYPES.has(b.type as NoteBlockType)) return null;
    const type = b.type as NoteBlockType;
    if (type === 'image' && (!sameNote || typeof b.image !== 'string')) continue;
    const block: Omit<NoteBlock, 'id'> = { type, html: typeof b.html === 'string' ? b.html : '' };
    if (typeof b.indent === 'number') block.indent = b.indent;
    if (type === 'todo') block.checked = !!b.checked;
    if (type === 'toggle') block.open = b.open !== false;
    if (type === 'image') block.image = b.image;
    if (type === 'table') {
      const rows = Array.isArray(b.rows) ? b.rows.filter(Array.isArray).slice(0, MAX_TABLE_ROWS)
        .map((r) => r.slice(0, MAX_TABLE_COLS).map((c) => (typeof c === 'string' ? c : ''))) : [];
      if (!rows.length) continue;
      const cols = Math.max(1, ...rows.map((r) => r.length));
      block.html = '';
      block.rows = rows.map((r) => [...r, ...Array<string>(cols - r.length).fill('')]);
      block.header = b.header !== false;
    }
    out.push(block);
  }
  if (!out.length) return null;
  const base = Math.min(...out.map(depth));
  return out.map((b) => {
    const d = Math.max(0, Math.min(MAX_INDENT, depth(b) - base + indent));
    const { indent: _i, ...rest } = b;
    return d ? { ...rest, indent: d } : rest;
  });
}
