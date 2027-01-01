/**
 * System status `/status` (plan 12, 3.28): calls GET /public/status when the page opens and on "Check
 * again", timed with performance.now(), and shows one of three states: up ("Operational"), under maintenance
 * (with the message and when it ends) or not answering ("Down", after 10 seconds, a 5xx or no connection).
 * The time is the browser's own locale with seconds and the zone offset.
 *
 * 1. The check (dot grid): the headline says the state in words, with the line under it and the "Check again"
 *    pill; beside it a pinned tile with the one component we watch (the application and its API), its state
 *    pill, when it was checked and how long the answer took.
 * 2. If something is wrong (white): the troubleshooting guide, support and the docs.
 */
import clsx from 'clsx';
import { ArrowUpRight, RefreshCw } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useState } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Spinner } from '../../shared/ui/spinner';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { Container, Eyebrow, PageTitle, SectionHeading, SiteLink } from '../components/primitives';
import { PAGES } from '../content/pages';
import { IconName } from '../content/types';
import { checkStatus, StatusResult } from '../site-api';
import { usePageMeta } from '../use-page-meta';

const CHECKED_FORMAT = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  timeZoneName: 'shortOffset'
});

const PILLS = {
  up: { label: 'Operational', className: 'bg-paper-deep text-ink', dot: 'bg-green-600' },
  maintenance: { label: 'Maintenance', className: 'bg-saffron-soft text-saffron-ink', dot: 'bg-saffron' },
  down: { label: 'Down', className: 'bg-red-100 text-red-800', dot: 'bg-red-600' }
};

/** Where to go when something isn't working. */
const HELP: { icon: IconName; title: string; text: string; href: string }[] = [
  {
    icon: 'lightbulb',
    title: 'Troubleshooting',
    text: 'The common problems, and what fixes each one.',
    href: '/docs/troubleshooting'
  },
  {
    icon: 'mail',
    title: 'Contact support',
    text: 'Tell us what you were doing and what you saw.',
    href: '/contact'
  },
  {
    icon: 'book',
    title: 'Documentation',
    text: 'Every guide, searchable, with the steps in order.',
    href: '/docs'
  }
];

function headline(result: StatusResult | null): string {
  if (!result) return `Checking ${PRODUCT_NAME}`;
  if (result.state === 'up') return `${PRODUCT_NAME} is up`;
  if (result.state === 'maintenance') return `${PRODUCT_NAME} is under maintenance`;
  return `${PRODUCT_NAME} isn't answering`;
}

function untilText(until: string | null): string | null {
  if (!until) return null;
  const date = new Date(until);
  return Number.isNaN(date.getTime()) ? until : CHECKED_FORMAT.format(date);
}

/** The pinned tile: the application and API, its pill, and the numbers from the last check. */
function CheckTile({ result }: { result: StatusResult | null }): ReactElement {
  const pill = result ? PILLS[result.state] : null;
  return (
    <BoardTile caption="Last check" className="p-7! lg:ml-auto lg:max-w-[440px]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-brand text-[1.3rem] font-bold text-ink">Application and API</h2>
        {pill ? (
          <span
            className={clsx(
              'inline-flex w-fit items-center gap-2 rounded-full px-3 py-1 text-sm font-semibold',
              pill.className
            )}
          >
            <span className={clsx('h-2 w-2 rounded-full', pill.dot)} aria-hidden="true" />
            {pill.label}
          </span>
        ) : null}
      </div>
      <dl className="mt-6 grid grid-cols-2 gap-4 border-t border-ink/10 pt-5">
        <div className="min-w-0">
          <dt className="font-mono text-[0.7rem] tracking-[0.12em] text-gray-500 uppercase">Answered in</dt>
          <dd className="mt-1 font-brand text-[1.9rem] leading-none font-bold text-ink tabular-nums">
            {!result ? '...' : result.state === 'down' ? '-' : `${result.ms} ms`}
          </dd>
        </div>
        <div className="min-w-0">
          <dt className="font-mono text-[0.7rem] tracking-[0.12em] text-gray-500 uppercase">Checked</dt>
          <dd className="mt-1 text-[0.9375rem] leading-snug text-gray-700">
            {!result ? 'Checking...' : CHECKED_FORMAT.format(result.checkedAt)}
          </dd>
        </div>
      </dl>
    </BoardTile>
  );
}

export default function StatusPage(): ReactElement {
  usePageMeta(PAGES.status);
  const [result, setResult] = useState<StatusResult | null>(null);
  const [checking, setChecking] = useState(true);

  const check = useCallback((): void => {
    setChecking(true);
    void checkStatus().then((next) => {
      setResult(next);
      setChecking(false);
    });
  }, []);

  useEffect(check, [check]);

  return (
    <>
      {/* 1. the check */}
      <section aria-label="System status" className="dot-grid bg-paper pt-14 pb-16 sm:pt-20 sm:pb-24">
        <Container>
          <div aria-live="polite" className="grid gap-12 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-center">
            <div className="min-w-0">
              <Eyebrow>System status</Eyebrow>
              <PageTitle size="md" className="mt-5">
                {headline(result)}
              </PageTitle>
              {!result ? (
                <p className="mt-6 text-[1.125rem] text-gray-600">Checking the API&apos;s health...</p>
              ) : result.state === 'up' ? (
                <p className="mt-6 text-[1.125rem] text-gray-600">
                  The {PRODUCT_NAME} API answered its health check just now.
                </p>
              ) : result.state === 'maintenance' ? (
                <p className="mt-6 text-[1.125rem] text-gray-600">
                  {result.maintenance.message ?? 'Planned maintenance is in progress.'}
                  {untilText(result.maintenance.until) ? ` Until ${untilText(result.maintenance.until)}.` : ''}
                </p>
              ) : (
                <p className="mt-6 text-[1.125rem] text-gray-600">
                  The API didn&apos;t answer its health check. Try again in a minute.
                </p>
              )}
              <button
                type="button"
                onClick={check}
                disabled={checking}
                className="mt-8 inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-[0.9375rem] font-semibold text-white transition-colors hover:bg-ink-soft focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none disabled:opacity-70"
              >
                {checking ? (
                  <Spinner className="h-4 w-4" />
                ) : (
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                )}
                Check again
              </button>
            </div>
            <CheckTile result={result} />
          </div>
        </Container>
      </section>

      {/* 2. where to go next */}
      <Band tone="white" labelledBy="status-help">
        <SectionHeading
          id="status-help"
          title="Something not working for you?"
          lead="If the check says we're up and something still looks wrong, start here."
        />
        <ul className="mt-12 grid gap-5 md:grid-cols-3">
          {HELP.map((item) => (
            <li key={item.href} className="min-w-0">
              <SiteLink
                href={item.href}
                className="group flex h-full items-start gap-4 rounded-xl border border-ink/10 bg-paper p-6 transition-shadow hover:shadow-md focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
              >
                <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
                  <SiteIcon name={item.icon} className="h-[1.1rem] w-[1.1rem]" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-brand text-lg font-bold text-ink">{item.title}</span>
                  <span className="mt-1 block text-[0.9375rem] leading-relaxed text-gray-600">{item.text}</span>
                </span>
                <ArrowUpRight className="h-4 w-4 flex-none text-gray-400 group-hover:text-ink" aria-hidden="true" />
              </SiteLink>
            </li>
          ))}
        </ul>
      </Band>
    </>
  );
}
