/**
 * The comparison ledger (plan 12, 3.11 `CompareTable`): a topic per row and the two sides beside it, drawn like a
 * page of a ledger rather than a card: a heavy ink rule on top, mono column labels, hairlines between rows, and
 * both sides in the same ink on the same white, so neither column is dressed up. Our column is told apart only by
 * the small saffron dot before its label.
 *
 * Tablets and desktops get a real table with a caption. Phones get one block per topic, the two sides stacked
 * under their labels, so a phone never scrolls sideways.
 */
import { ReactElement } from 'react';
import { ICompareRow } from '../content/types';
import { RichText } from './primitives';

/** A column label: mono capitals; ours carries the saffron dot. */
function SideLabel({ label, ours }: { label: string; ours: boolean }): ReactElement {
  return (
    <span className="inline-flex items-center gap-2 font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-ink uppercase">
      {ours ? <span aria-hidden="true" className="h-1.5 w-1.5 flex-none rounded-full bg-saffron" /> : null}
      {label}
    </span>
  );
}

export function CompareTable({
  caption,
  rows,
  theirsLabel,
  oursLabel,
  oursFirst = false,
  className
}: {
  caption: string;
  rows: ICompareRow[];
  theirsLabel: string;
  oursLabel: string;
  /** Solutions puts our column before "Typical BI tools"; the compare pages put it last. */
  oursFirst?: boolean;
  className?: string;
}): ReactElement {
  const columns = oursFirst
    ? [
        { key: 'ours' as const, label: oursLabel },
        { key: 'theirs' as const, label: theirsLabel }
      ]
    : [
        { key: 'theirs' as const, label: theirsLabel },
        { key: 'ours' as const, label: oursLabel }
      ];

  return (
    <div className={className}>
      {/* tablets and desktops: the ledger table */}
      <div className="hidden border-t-2 border-ink md:block">
        <table className="w-full table-fixed border-collapse text-left text-[0.9375rem]">
          <caption className="sr-only">{caption}</caption>
          <colgroup>
            <col className="w-[22%]" />
            <col />
            <col />
          </colgroup>
          <thead>
            <tr className="border-b border-ink/15">
              <th scope="col" className="py-3.5 pr-6 align-bottom">
                <span className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                  Topic
                </span>
              </th>
              {columns.map((column) => (
                <th key={column.key} scope="col" className="py-3.5 pr-6 align-bottom last:pr-0">
                  <SideLabel label={column.label} ours={column.key === 'ours'} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.topic} className="border-b border-ink/10 transition-colors hover:bg-paper/70">
                <th scope="row" className="py-5 pr-6 align-top font-brand text-[1.02rem] font-semibold text-ink">
                  {row.topic}
                </th>
                {columns.map((column) => (
                  <td key={column.key} className="py-5 pr-6 align-top leading-relaxed text-gray-700 last:pr-0">
                    <RichText text={row[column.key]} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* phones: one block per topic */}
      <div className="border-t-2 border-ink md:hidden">
        <p className="sr-only">{caption}</p>
        {rows.map((row) => (
          <section key={row.topic} aria-label={row.topic} className="border-b border-ink/10 py-5">
            <h3 className="font-brand text-[1.08rem] font-semibold text-ink">{row.topic}</h3>
            <div className="mt-3 space-y-3">
              {columns.map((column) => (
                <div key={column.key} className="min-w-0 border-l-2 border-ink/10 pl-3">
                  <SideLabel label={column.label} ours={column.key === 'ours'} />
                  <p className="mt-1 text-[0.9375rem] leading-relaxed text-gray-700">
                    <RichText text={row[column.key]} />
                  </p>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
