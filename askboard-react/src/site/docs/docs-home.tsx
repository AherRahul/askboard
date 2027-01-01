/**
 * The docs home, /docs (plan 12, 3.30): the H1 and lead with "Start with the quickstart"; "Follow your data", a
 * five-stop stepper whose card names the guides for the chosen stop; "Work with AI" (four cards); "Popular tasks"
 * and "Run your workspace" side by side; and the "Something not working?" band.
 *
 * The stepper card shows where the stop happens in the app: the app's sidebar with the stop's items marked.
 * Screenshots could replace it once the screenshot script has seeded demo data to show.
 *
 * Drawn in the site's own look: a mono kicker over the H1, ink stepper circles, the app's sidebar on the ink
 * board with the stop's items in saffron, ledger lists with an ink rule on top, and the help band on paper.
 */
import clsx from 'clsx';
import { ArrowRight, LifeBuoy } from 'lucide-react';
import { KeyboardEvent, ReactElement, useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Eyebrow } from '../components/primitives';
import { EMAILS } from '../content/site-config';
import { usePageMeta } from '../use-page-meta';
import { getDocPage } from './docs-content';
import {
  AI_CARDS,
  APP_SIDEBAR,
  DOCS_HOME,
  HELP_BAND,
  IStop,
  POPULAR_TASKS,
  RUN_WORKSPACE,
  STOPS
} from './docs-home-content';

/** A small ink copy of the app's sidebar with this stop's items marked (in place of a screenshot). */
function WhereInApp({ stop }: { stop: IStop }): ReactElement {
  return (
    <div className="dot-grid-dark flex h-full flex-col rounded-xl bg-ink p-5 text-white/80">
      <p className="font-mono text-[0.7rem] font-semibold tracking-[0.12em] text-white/60 uppercase">
        Where it is in the app
      </p>
      <div className="mt-4 grid flex-1 grid-cols-2 gap-x-4 gap-y-4">
        {APP_SIDEBAR.map((section) => (
          <div key={section.heading}>
            <p className="mb-1.5 text-[0.625rem] font-bold tracking-[0.12em] text-white/45">{section.heading}</p>
            <ul className="space-y-1 text-[0.8125rem]">
              {section.items.map((item) => {
                const marked = stop.inApp.includes(item);
                return (
                  <li
                    key={item}
                    className={clsx('rounded-md px-2 py-1', marked ? 'bg-saffron font-semibold text-ink' : '')}
                  >
                    {item}
                    {marked && <span className="sr-only"> (used at this stop)</span>}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

/** "Follow your data": the stepper is a tab list (arrow keys move between stops), the card its tab panel. */
function FollowYourData(): ReactElement {
  const [current, setCurrent] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const ids = useId();
  const stop = STOPS[current];

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>): void => {
    const last = STOPS.length - 1;
    const move: Record<string, number> = {
      ArrowRight: current === last ? 0 : current + 1,
      ArrowLeft: current === 0 ? last : current - 1,
      Home: 0,
      End: last
    };
    if (!(event.key in move)) return;
    event.preventDefault();
    setCurrent(move[event.key]);
    tabs.current[move[event.key]]?.focus();
  };

  return (
    <section aria-labelledby={`${ids}-title`} className="mt-16">
      <h2 id={`${ids}-title`} className="font-brand text-[1.75rem] font-bold tracking-[-0.02em] text-ink">
        Follow your data through Askboard
      </h2>
      <p className="mt-2 max-w-2xl text-gray-600">
        Every analysis travels the same route. Choose a stop to learn what happens there and which guides cover it.
      </p>

      {/*
        the stops: numbered circles joined by a line; smaller on phones so all five fit, a sideways strip without a
        bar below that
      */}
      <div className="-mx-5 mt-8 overflow-x-auto px-3 pb-2 no-scrollbar sm:mx-0 sm:px-0">
        <div role="tablist" aria-label="Stops" className="relative grid min-w-[330px] grid-cols-5">
          <span aria-hidden="true" className="absolute top-5 right-[10%] left-[10%] h-px bg-ink/15 sm:top-6" />
          {STOPS.map((item, index) => {
            const selected = index === current;
            return (
              <button
                key={item.name}
                ref={(element) => {
                  tabs.current[index] = element;
                }}
                id={`${ids}-tab-${index}`}
                type="button"
                role="tab"
                aria-selected={selected}
                aria-controls={`${ids}-panel`}
                tabIndex={selected ? 0 : -1}
                onClick={() => setCurrent(index)}
                onKeyDown={onKeyDown}
                className="group relative flex flex-col items-center gap-2 rounded-lg px-1 py-1 sm:px-2"
              >
                <span
                  className={clsx(
                    'grid h-8 w-8 place-items-center rounded-full border-2 font-mono text-sm font-semibold transition-colors sm:h-10 sm:w-10',
                    selected
                      ? 'border-ink bg-ink text-white'
                      : 'border-ink/20 bg-white text-gray-500 group-hover:border-ink group-hover:text-ink'
                  )}
                >
                  {index + 1}
                </span>
                <span
                  className={clsx(
                    'text-center text-xs leading-tight font-semibold sm:text-sm',
                    selected ? 'text-ink' : 'text-gray-500'
                  )}
                >
                  {item.name}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div
        id={`${ids}-panel`}
        role="tabpanel"
        aria-labelledby={`${ids}-tab-${current}`}
        className="mt-6 grid gap-6 rounded-xl border border-ink/10 bg-paper p-5 sm:p-7 lg:grid-cols-[1fr_minmax(0,22rem)]"
      >
        <div className="min-w-0">
          <p className="font-mono text-[0.75rem] font-semibold tracking-[0.12em] text-saffron-ink uppercase">
            Stop {current + 1} of {STOPS.length}
          </p>
          <h3 className="mt-2 font-brand text-[1.6rem] font-bold text-ink">{stop.name}</h3>
          <p className="mt-3 text-gray-600">{stop.summary}</p>
          <ul className="mt-5 space-y-3">
            {stop.guides.map((slug) => {
              const page = getDocPage(slug);
              if (!page) return null;
              return (
                <li key={slug}>
                  <Link
                    to={`/docs/${slug}`}
                    className="group flex items-start justify-between gap-4 rounded-xl border border-ink/10 bg-white px-4 py-3 transition-colors hover:border-ink"
                  >
                    <span className="min-w-0">
                      <span className="block font-brand font-semibold text-ink">{page.title}</span>
                      <span className="mt-0.5 block text-sm leading-6 text-gray-600">{page.description}</span>
                    </span>
                    <ArrowRight
                      aria-hidden="true"
                      className="mt-1 h-4 w-4 shrink-0 text-gray-400 group-hover:text-ink"
                    />
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
        <WhereInApp stop={stop} />
      </div>
    </section>
  );
}

export default function DocsHome(): ReactElement {
  usePageMeta({ title: 'Documentation', description: DOCS_HOME.description, path: '/docs' });
  const HelpIcon = HELP_BAND.icon;

  return (
    <div className="px-5 pt-10 pb-20 sm:px-8 lg:pr-0 lg:pl-12 lg:pt-14">
      <div className="mx-auto max-w-[960px]">
        <Eyebrow>Docs</Eyebrow>
        <h1 className="mt-4 font-brand text-[2.25rem] leading-[1.05] font-bold tracking-[-0.025em] text-ink sm:text-[2.9rem]">
          {DOCS_HOME.title}
        </h1>
        <p className="mt-4 max-w-2xl text-lg leading-8 text-gray-600">{DOCS_HOME.lead}</p>
        <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-3">
          <Link
            to={DOCS_HOME.startHref}
            className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 font-semibold text-white transition-colors hover:bg-ink-soft"
          >
            {DOCS_HOME.startLabel}
            <ArrowRight aria-hidden="true" className="h-4 w-4" />
          </Link>
          <Link
            to={DOCS_HOME.conceptsHref}
            className="font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-4 hover:decoration-ink"
          >
            {DOCS_HOME.conceptsLabel}
          </Link>
        </div>

        <FollowYourData />

        <section aria-labelledby="docs-work-with-ai" className="mt-16">
          <h2 id="docs-work-with-ai" className="font-brand text-[1.75rem] font-bold tracking-[-0.02em] text-ink">
            Work with AI
          </h2>
          <p className="mt-2 max-w-2xl text-gray-600">
            Use Ask AI inside the app, or connect the AI assistant you already use over MCP. In both cases it can only
            see what you can.
          </p>
          <ul className="mt-6 grid gap-4 sm:grid-cols-2">
            {AI_CARDS.map((card) => {
              const Icon = card.icon;
              return (
                <li key={card.href}>
                  <Link
                    to={card.href}
                    className="group flex h-full gap-4 rounded-xl border border-ink/10 bg-white p-5 transition-colors hover:border-ink"
                  >
                    <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-ink text-white">
                      <Icon aria-hidden="true" className="h-4.5 w-4.5" />
                    </span>
                    <span className="min-w-0">
                      <span className="block font-brand font-semibold text-ink group-hover:underline">
                        {card.title}
                      </span>
                      <span className="mt-1 block text-sm leading-6 text-gray-600">{card.description}</span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>

        <div className="mt-16 grid gap-14 lg:grid-cols-2 lg:gap-12">
          <section aria-labelledby="docs-popular-tasks">
            <h2 id="docs-popular-tasks" className="font-brand text-[1.75rem] font-bold tracking-[-0.02em] text-ink">
              Popular tasks
            </h2>
            <ul className="mt-5 border-t-2 border-ink">
              {POPULAR_TASKS.map((task) => (
                <li key={task.href} className="border-b border-ink/10">
                  <Link
                    to={task.href}
                    className="group flex items-center justify-between gap-4 py-3.5 text-[0.9375rem] text-gray-800 hover:text-ink"
                  >
                    {task.label}
                    <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0 text-gray-400 group-hover:text-ink" />
                  </Link>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="docs-run-workspace">
            <h2 id="docs-run-workspace" className="font-brand text-[1.75rem] font-bold tracking-[-0.02em] text-ink">
              Run your workspace
            </h2>
            <ul className="mt-5 border-t-2 border-ink">
              {RUN_WORKSPACE.map((row) => {
                const Icon = row.icon;
                return (
                  <li key={row.href} className="border-b border-ink/10">
                    <Link to={row.href} className="group flex gap-3 py-4">
                      <Icon aria-hidden="true" className="mt-0.5 h-4.5 w-4.5 shrink-0 text-ink" />
                      <span className="min-w-0">
                        <span className="block font-brand font-semibold text-ink group-hover:underline">
                          {row.title}
                        </span>
                        <span className="mt-1 block text-sm leading-6 text-gray-600">{row.description}</span>
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>

        <section
          aria-labelledby="docs-help-band"
          className="mt-16 flex flex-col gap-5 rounded-xl border border-ink/10 bg-paper p-6 sm:flex-row sm:items-center sm:justify-between sm:p-8"
        >
          <div className="flex gap-4">
            <LifeBuoy aria-hidden="true" className="mt-1 h-7 w-7 shrink-0 text-saffron" />
            <div>
              <h2 id="docs-help-band" className="font-brand text-xl font-bold text-ink">
                {HELP_BAND.title}
              </h2>
              <p className="mt-1 text-gray-600">
                <Link
                  to={HELP_BAND.troubleshootingHref}
                  className="font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-4 hover:decoration-ink"
                >
                  Troubleshooting
                </Link>{' '}
                covers the most common problems. Nothing there? Email{' '}
                <a
                  href={`mailto:${EMAILS.support}`}
                  className="font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-4 hover:decoration-ink"
                >
                  {EMAILS.support}
                </a>
                .
              </p>
            </div>
          </div>
          <Link
            to={HELP_BAND.glossaryHref}
            className="inline-flex shrink-0 items-center gap-2 self-start rounded-full border border-ink/15 bg-white px-4 py-2.5 font-semibold text-ink hover:border-ink sm:self-auto"
          >
            <HelpIcon aria-hidden="true" className="h-4 w-4 text-saffron-ink" />
            {HELP_BAND.glossaryLabel}
          </Link>
        </section>
      </div>
    </div>
  );
}
