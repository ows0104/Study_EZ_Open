import { Fragment, useMemo, type ReactNode } from "react";
import { parseMemo, type Block, type Inline } from "./memoMarkdown";

/** 「내 메모」를 마크다운으로 그린다(memoMarkdown.ts). 나무를 React 요소로만 옮긴다 — innerHTML을 쓰지 않는다. */
function inline(nodes: Inline[]): ReactNode[] {
  return nodes.map((node, i) => {
    switch (node.t) {
      case "text": return node.v;
      case "code": return <code key={i}>{node.v}</code>;
      case "strong": return <strong key={i}>{inline(node.c)}</strong>;
      case "em": return <em key={i}>{inline(node.c)}</em>;
      case "del": return <del key={i}>{inline(node.c)}</del>;
      case "link": return <a key={i} href={node.href} target="_blank" rel="noreferrer noopener">{inline(node.c)}</a>;
    }
  });
}

function lines(rows: Inline[][]): ReactNode[] {
  return rows.map((row, i) => <Fragment key={i}>{i ? <br /> : null}{inline(row)}</Fragment>);
}

function block(node: Block, key: number): ReactNode {
  switch (node.t) {
    case "heading": {
      const Tag = `h${Math.min(node.level + 2, 6)}` as "h3" | "h4" | "h5" | "h6";
      return <Tag key={key} data-level={node.level}>{inline(node.c)}</Tag>;
    }
    case "paragraph": return <p key={key}>{lines(node.lines)}</p>;
    case "code": return <pre key={key}><code>{node.v}</code></pre>;
    case "quote": return <blockquote key={key}>{node.blocks.map(block)}</blockquote>;
    case "hr": return <hr key={key} />;
    case "list": {
      const items = node.items.map((item, i) => {
        // 한 줄짜리 항목은 문단 여백 없이 붙인다.
        const [first, ...rest] = item.blocks;
        const lead = first?.t === "paragraph" ? lines(first.lines) : first ? block(first, 0) : null;
        return <li key={i} className={item.checked === null ? undefined : "is-task"}>
          {item.checked === null ? null : <input type="checkbox" checked={item.checked} readOnly disabled />}
          {lead}{rest.map((child, j) => block(child, j + 1))}
        </li>;
      });
      return node.ordered ? <ol key={key} start={node.start}>{items}</ol> : <ul key={key}>{items}</ul>;
    }
    case "table": return <div key={key} className="mq-md-table"><table>
      <thead><tr>{node.head.map((cell, i) => <th key={i} style={{ textAlign: node.align[i] ?? undefined }}>{inline(cell)}</th>)}</tr></thead>
      <tbody>{node.rows.map((row, r) => <tr key={r}>{row.map((cell, i) => <td key={i} style={{ textAlign: node.align[i] ?? undefined }}>{inline(cell)}</td>)}</tr>)}</tbody>
    </table></div>;
  }
}

export function MemoText({ text, className }: { text: string; className?: string }) {
  const blocks = useMemo(() => parseMemo(text), [text]);
  return <div className={`mq-md${className ? ` ${className}` : ""}`}>{blocks.map(block)}</div>;
}
