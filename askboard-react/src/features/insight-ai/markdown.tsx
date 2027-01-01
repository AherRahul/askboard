/**
 * The answer's Markdown (plan 08, 3.8 and 7.2 task 6): GitHub-flavoured bold, italics, inline code, headings,
 * bullet and numbered lists, tables and code blocks - rendered while the text is still streaming.
 *
 * Deliberately small and safe: React escapes every string, raw HTML is never interpreted, and links show their
 * text only (an answer can quote data, and data can carry anything). A table appears once its header and
 * separator rows have arrived; until then those lines read as plain text.
 */
import clsx from 'clsx';
import { Fragment, ReactElement, ReactNode, useMemo } from 'react';
import { inlineTokens, parseMarkdown } from './markdown-logic';

// ── Inline ──────────────────────────────────────────────────────────────────────────────────────

function inline(text: string): ReactNode[] {
  return inlineTokens(text).map((token, i) => {
    if (token.kind === 'code')
      return (
        <code key={i} className="rounded bg-gray-100 px-1 py-0.5 font-mono text-[0.8125rem] text-gray-900">
          {token.text}
        </code>
      );
    if (token.kind === 'bold')
      return (
        <strong key={i} className="font-bold text-gray-900">
          {inline(token.text)}
        </strong>
      );
    if (token.kind === 'italic') return <em key={i}>{inline(token.text)}</em>;
    return <Fragment key={i}>{token.text}</Fragment>;
  });
}

// ── The component ───────────────────────────────────────────────────────────────────────────────

function Table({ header, rows }: { header: string[]; rows: string[][] }): ReactElement {
  const width = Math.max(header.length, ...rows.map((row) => row.length));
  const cells = (row: string[]): string[] => Array.from({ length: width }, (_, i) => row[i] ?? '');
  return (
    <div className="my-3 overflow-x-auto rounded-xl border border-gray-200">
      <table className="w-full text-left text-sm">
        <thead>
          <tr>
            {cells(header).map((cell, i) => (
              <th key={i} className="px-3 py-2 font-semibold whitespace-nowrap text-gray-900">
                {inline(cell)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className="border-t border-gray-200">
              {cells(row).map((cell, i) => (
                <td key={i} className={clsx('px-3 py-2 text-gray-700', i === 0 && 'font-medium text-gray-900')}>
                  {inline(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Markdown({ text, className }: { text: string; className?: string }): ReactElement {
  const blocks = useMemo(() => parseMarkdown(text), [text]);
  return (
    <div className={clsx('min-w-0 text-[0.9375rem] leading-relaxed text-gray-800', className)}>
      {blocks.map((block, i) => {
        switch (block.kind) {
          case 'heading':
            return (
              <p key={i} className="mt-4 mb-2 text-[0.9375rem] font-bold text-gray-900 first:mt-0">
                {inline(block.text)}
              </p>
            );
          case 'paragraph':
            return (
              <p key={i} className="my-2 first:mt-0 last:mb-0">
                {inline(block.text)}
              </p>
            );
          case 'list': {
            const items = block.items.map((item, j) => (
              <li key={j} className="pl-1">
                {inline(item)}
              </li>
            ));
            return block.ordered ? (
              <ol key={i} start={block.start} className="my-2 list-decimal space-y-1 pl-6">
                {items}
              </ol>
            ) : (
              <ul key={i} className="my-2 list-disc space-y-1 pl-6">
                {items}
              </ul>
            );
          }
          case 'table':
            return <Table key={i} header={block.header} rows={block.rows} />;
          case 'code':
            return (
              <pre
                key={i}
                className="my-3 overflow-x-auto rounded-lg bg-gray-100 px-3 py-2 font-mono text-xs leading-relaxed text-gray-900"
              >
                {block.text}
              </pre>
            );
          case 'rule':
            return <hr key={i} className="my-4 border-gray-200" />;
        }
      })}
    </div>
  );
}
