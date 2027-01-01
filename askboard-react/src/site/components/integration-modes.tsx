/**
 * The three ways data gets into a workspace (asked live, synced on a schedule, uploaded), as a short stack for
 * the ink band of a data integration's page. The way this integration uses is lit: a saffron edge, white text
 * and a "This one" tag; the other two are dimmed, so the reader sees the choice and where this source sits in it.
 * Only names and tags are shown: the page's own text says how this integration keeps current.
 *
 * It is a plain list; the lit row also says "(this integration)" to screen readers.
 */
import clsx from 'clsx';
import { ReactElement } from 'react';
import { DATA_MODES, DataMode } from '../content/integrations';

export function IntegrationModes({ active, className }: { active: DataMode; className?: string }): ReactElement {
  return (
    <ol className={clsx('grid gap-2.5', className)} aria-label="How data gets in">
      {DATA_MODES.map((mode, index) => {
        const lit = mode.key === active;
        return (
          <li
            key={mode.key}
            className={clsx(
              'relative min-w-0 rounded-xl border px-5 py-4 transition-colors',
              lit ? 'border-saffron bg-white/[0.07]' : 'border-white/10'
            )}
          >
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span
                aria-hidden="true"
                className={clsx('font-mono text-[0.72rem] font-semibold', lit ? 'text-saffron' : 'text-white/35')}
              >
                {String(index + 1).padStart(2, '0')}
              </span>
              <p className={clsx('font-brand text-[1.1rem] font-semibold', lit ? 'text-white' : 'text-white/50')}>
                {mode.label}
                {lit ? <span className="sr-only"> (this integration)</span> : null}
              </p>
              <span
                className={clsx(
                  'font-mono text-[0.68rem] font-semibold tracking-[0.12em] uppercase',
                  lit ? 'text-saffron' : 'text-white/35'
                )}
              >
                {mode.tag}
              </span>
              {lit ? (
                <span
                  aria-hidden="true"
                  className="ml-auto rounded-full bg-saffron px-2.5 py-0.5 text-[0.7rem] font-semibold text-ink"
                >
                  This one
                </span>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
