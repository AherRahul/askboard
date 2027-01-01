/**
 * The plan card, first on Settings > General & regional (plan 12, 3.1; the look is plan 00, 3.22): the plan and
 * what happens next, then one tile per limit in the server's order. Read-only for everyone who can open Settings.
 *
 * States: the trial, grace (amber "Grace period" pill), a paid plan renewing, changing or ending. A locked workspace
 * never gets here: the shell shows the locked screen instead. Loading keeps the card's height with grey tiles.
 */
import clsx from 'clsx';
import { Gauge } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { Skeleton } from '../../shared/ui/spinner';
import { usePlan } from './plan-api';
import { Plan, planSummary, tileOf } from './plan-logic';

const TILE_GRID = 'grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-6';

function Card({ title, aside, children }: { title: ReactNode; aside?: ReactNode; children: ReactNode }): ReactElement {
  return (
    <section id="setting-plan" aria-label="Plan" className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex items-start gap-3">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-highlight/45 text-blue-800">
          <Gauge className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">{title}</div>
        {aside}
      </header>
      <div className="mt-5">{children}</div>
    </section>
  );
}

/** "Questions about your plan?" with the plan's support address or page, when the workspace has one. */
function SupportLine({ support }: { support: Plan['support'] }): ReactElement | null {
  if (support.email) {
    return (
      <p className="mt-1 text-[0.8125rem] text-gray-500">
        Questions about your plan?{' '}
        <a href={`mailto:${support.email}`} className="font-semibold text-blue-600 hover:text-blue-700">
          {support.email}
        </a>
      </p>
    );
  }
  if (support.url) {
    return (
      <p className="mt-1 text-[0.8125rem] text-gray-500">
        Questions about your plan?{' '}
        <a
          href={support.url}
          target="_blank"
          rel="noreferrer"
          className="font-semibold text-blue-600 hover:text-blue-700"
        >
          Plan help
        </a>
      </p>
    );
  }
  return null;
}

function Tiles({ limits }: { limits: Plan['limits'] }): ReactElement {
  return (
    <ul className={TILE_GRID}>
      {limits.map((limit) => {
        const tile = tileOf(limit);
        return (
          <li
            key={limit.key}
            className={clsx(
              'min-w-0 rounded-lg border px-3 py-2.5',
              tile.atLimit ? 'border-amber-600/40 bg-amber-600/5' : 'border-gray-200'
            )}
          >
            <p className="truncate text-xs text-gray-500">{limit.name}</p>
            <p className={clsx('mt-0.5 text-sm', tile.atLimit ? 'text-amber-700' : 'text-gray-500')}>
              <strong className={clsx('font-bold', tile.atLimit ? 'text-amber-700' : 'text-gray-900')}>
                {tile.value}
              </strong>
              {tile.rest && ` ${tile.rest}`}
            </p>
            {tile.atLimit && <p className="mt-0.5 text-[0.6875rem] font-semibold text-amber-700">Limit reached</p>}
          </li>
        );
      })}
    </ul>
  );
}

export default function PlanCard(): ReactElement {
  const plan = usePlan();

  if (plan.isError) {
    return (
      <Card title={<h2 className="text-base font-bold text-gray-900">Plan</h2>}>
        <p role="alert" className="text-sm text-gray-600">
          Couldn&apos;t load your plan.{' '}
          <button
            type="button"
            onClick={() => void plan.refetch()}
            className="font-semibold text-blue-600 hover:text-blue-700"
          >
            Try again
          </button>
        </p>
      </Card>
    );
  }

  if (!plan.data) {
    return (
      <Card title={<Skeleton className="h-10 w-64 max-w-full" />}>
        <div className={TILE_GRID} aria-busy="true" aria-label="Loading your plan">
          {Array.from({ length: 6 }, (_, index) => (
            <Skeleton key={index} className="h-14 rounded-lg" />
          ))}
        </div>
      </Card>
    );
  }

  const summary = planSummary(plan.data);
  return (
    <Card
      title={
        <>
          <h2 className="text-base font-bold text-gray-900">{summary.heading}</h2>
          {summary.line && <p className="mt-0.5 text-[0.8125rem] text-gray-500">{summary.line}</p>}
          <SupportLine support={plan.data.support} />
        </>
      }
      aside={
        summary.grace && (
          <span className="flex-none rounded-full bg-amber-600/10 px-2.5 py-1 text-xs font-semibold text-amber-700">
            Grace period
          </span>
        )
      }
    >
      <Tiles limits={plan.data.limits} />
    </Card>
  );
}
