"use client";

import type { ReactNode } from "react";
import { safeHref } from "@/lib/utils";

/**
 * Tiny, safe Markdown renderer for generated reports. Produces React elements only
 * (no dangerouslySetInnerHTML), so untrusted text in reports cannot inject HTML.
 * Supports: headings, paragraphs, ul/ol lists, blockquotes, fenced code, pipe tables,
 * horizontal rules, and inline **bold**, *italic*, `code`, [links](url).
 */
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|\*[^*]+\*|_[^_]+_)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const k = `${keyBase}-${i++}`;
    if (tok.startsWith("**")) out.push(<strong key={k}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) out.push(<code key={k} className="rounded bg-muted px-1 font-mono text-[12px]">{tok.slice(1, -1)}</code>);
    else if (tok.startsWith("[")) {
      const mm = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(tok)!;
      const href = safeHref(mm[2]);
      out.push(
        href ? (
          <a key={k} href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-primary hover:underline">{mm[1]}</a>
        ) : (
          <span key={k}>{mm[1]}</span>
        ),
      );
    } else out.push(<em key={k}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ source }: { source: string }) {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let key = 0;
  const k = () => `b${key++}`;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (line.startsWith("```")) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) buf.push(lines[i++]);
      i++;
      blocks.push(<pre key={k()} className="overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs">{buf.join("\n")}</pre>);
      continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) {
      const level = h[1].length;
      const cls = ["text-xl font-semibold mt-2", "text-lg font-semibold mt-5", "text-base font-semibold mt-4", "text-sm font-semibold mt-3", "text-sm font-semibold", "text-sm"][level - 1];
      const content = inline(h[2], k());
      const Tag = (`h${level}` as unknown) as "h1";
      blocks.push(<Tag key={k()} className={cls}>{content}</Tag>);
      i++;
      continue;
    }
    if (/^(-{3,}|\*{3,})$/.test(line.trim())) { blocks.push(<hr key={k()} className="my-4 border-border" />); i++; continue; }
    if (line.startsWith(">")) {
      const buf: string[] = [];
      while (i < lines.length && lines[i].startsWith(">")) buf.push(lines[i++].replace(/^>\s?/, ""));
      blocks.push(<blockquote key={k()} className="border-l-4 border-primary/40 pl-3 text-sm text-muted-foreground">{inline(buf.join(" "), k())}</blockquote>);
      continue;
    }
    if (line.trim().startsWith("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      const split = (l: string) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
      const head = split(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(split(lines[i++]));
      blocks.push(
        <div key={k()} className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-border">{head.map((c, j) => <th key={j} className="px-2 py-1 text-left text-xs font-medium text-muted-foreground">{inline(c, `h${j}`)}</th>)}</tr></thead>
            <tbody>{rows.map((r, ri) => <tr key={ri} className="border-b border-border">{r.map((c, j) => <td key={j} className="px-2 py-1">{inline(c, `c${ri}-${j}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^\s*([-*+]|\d+\.)\s+/.test(line)) {
      const ordered = /^\s*\d+\./.test(line);
      const items: string[] = [];
      while (i < lines.length && /^\s*([-*+]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*+]|\d+\.)\s+/, ""));
      const cls = ordered ? "list-decimal pl-5 space-y-1 text-sm" : "list-disc pl-5 space-y-1 text-sm";
      const lis = items.map((it, j) => <li key={j}>{inline(it, `li${j}`)}</li>);
      blocks.push(ordered ? <ol key={k()} className={cls}>{lis}</ol> : <ul key={k()} className={cls}>{lis}</ul>);
      continue;
    }
    const buf: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|>|\s*([-*+]|\d+\.)\s|\s*\|)/.test(lines[i])) buf.push(lines[i++]);
    if (buf.length === 0) { buf.push(lines[i++]); }
    blocks.push(<p key={k()} className="text-sm leading-relaxed">{inline(buf.join(" "), k())}</p>);
  }
  return <div className="space-y-3" data-testid="markdown">{blocks}</div>;
}
