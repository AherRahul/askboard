/**
 * Support `/support`: how to get help on each plan and how fast we aim to reply. The words and the reply
 * targets are in content/support.ts (SUPPORT_TARGETS and BUSINESS_HOURS are the promises; change them there).
 *
 * Layout, top to bottom:
 * 1. Intro on the dot grid: the H1 with its serif accent and the lead; beside it the support hours pinned as a
 *    tile, with a live line saying what time it is in India and whether that is inside our hours, and the
 *    support address as a button.
 * 2. White: the three plans side by side (one under another on phones), each under a heavy rule: the plan, its
 *    price, the reply target set large, and what it includes. Under them, the plain statement that these are
 *    targets and that an Enterprise contract can set its own.
 * 3. Paper: the four severity words, from urgent to a question, each with a small meter, what it means and
 *    examples.
 * 4. White: what to send us (a checklist, and what never to send in a saffron box) beside a ready-made message
 *    that opens in your email app with the lines filled in.
 * 5. Paper: where to look first: the docs, troubleshooting, system status and the security report box.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { ArrowUpRight, Ban } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { PageIntro } from '../components/page-intro';
import { ButtonLink, CheckList, RichText, SectionHeading, SiteLink } from '../components/primitives';
import { PAGES } from '../content/pages';
import { EMAILS } from '../content/site-config';
import { BUSINESS_HOURS, ELSEWHERE, HERO, PLANS, PLANS_SECTION, REPORT, SEVERITY } from '../content/support';
import { usePageMeta } from '../use-page-meta';

// ── 1. Intro: the hours, and where it is now in India ───────────────────────────────────────────

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

interface IIndiaNow {
  /** "Friday, 15:42" */
  label: string;
  open: boolean;
}

/** The time in India and whether it falls inside the business hours (public holidays aside). */
function indiaNow(date: Date): IIndiaNow {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: BUSINESS_HOURS.timeZone,
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23'
  }).formatToParts(date);
  const part = (type: string): string => parts.find((entry) => entry.type === type)?.value ?? '';
  const day = WEEKDAYS.indexOf(part('weekday'));
  const hour = Number(part('hour'));
  const longDay = new Intl.DateTimeFormat('en-US', { timeZone: BUSINESS_HOURS.timeZone, weekday: 'long' }).format(date);
  const open =
    day >= BUSINESS_HOURS.firstDay &&
    day <= BUSINESS_HOURS.lastDay &&
    hour >= BUSINESS_HOURS.opensHour &&
    hour < BUSINESS_HOURS.closesHour;
  return { label: `${longDay}, ${part('hour')}:${part('minute')}`, open };
}

/** indiaNow, kept current once a minute. */
function useIndiaNow(): IIndiaNow {
  const [now, setNow] = useState(() => indiaNow(new Date()));
  useEffect(() => {
    const timer = window.setInterval(() => setNow(indiaNow(new Date())), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

function HoursTile(): ReactElement {
  const now = useIndiaNow();
  return (
    <BoardTile caption={HERO.hoursCaption} className="p-6! shadow-md! sm:p-7! lg:ml-auto lg:max-w-[420px]">
      <p className="font-brand text-[2.2rem] leading-none font-bold tracking-tight text-ink tabular-nums sm:text-[2.6rem]">
        {BUSINESS_HOURS.short}
      </p>
      <p className="mt-3 text-[0.98rem] leading-relaxed text-gray-600">
        {BUSINESS_HOURS.days}, {BUSINESS_HOURS.holidays}.
      </p>
      <p className="mt-5 flex items-start gap-3 border-t border-ink/10 pt-5 text-sm leading-relaxed text-gray-700">
        <span
          aria-hidden="true"
          className={clsx('mt-1.5 h-2.5 w-2.5 flex-none rounded-full', now.open ? 'bg-saffron' : 'bg-ink/25')}
        />
        <span className="min-w-0">
          It is {now.label} in India:{' '}
          {now.open ? (
            <strong className="font-semibold text-ink">inside our hours.</strong>
          ) : (
            <>
              <strong className="font-semibold text-ink">outside our hours.</strong> We reply from the next working
              morning.
            </>
          )}
        </span>
      </p>
      <ButtonLink href={`mailto:${EMAILS.support}`} variant="ink" icon="mail" className="mt-6 max-w-full">
        <span className="truncate">{EMAILS.support}</span>
      </ButtonLink>
    </BoardTile>
  );
}

// ── 2. The plans ────────────────────────────────────────────────────────────────────────────────

function Plans(): ReactElement {
  return (
    <Band tone="white" labelledBy="support-plans">
      <SectionHeading
        id="support-plans"
        eyebrow={PLANS_SECTION.eyebrow}
        title={PLANS_SECTION.title}
        lead={PLANS_SECTION.lead}
      />
      <ul className="mt-14 grid gap-12 md:grid-cols-3 md:gap-8 lg:gap-12">
        {PLANS.map((plan) => (
          <li
            key={plan.key}
            className={clsx('flex min-w-0 flex-col border-t-2 pt-6', plan.key === 'enterprise' ? 'border-saffron' : 'border-ink')}
          >
            <h3 className="font-brand text-[1.45rem] leading-tight font-bold text-ink">{plan.name}</h3>
            <p className="mt-1 text-sm text-gray-500">{plan.price}</p>
            <p className="mt-7 font-mono text-[0.68rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
              We aim to reply within
            </p>
            <p className="mt-2 font-brand text-[2.4rem] leading-none font-bold tracking-tight text-ink sm:text-[2.7rem]">
              {plan.reply}
            </p>
            <p className="mt-2 text-[0.95rem] text-gray-600">{plan.replyWhat}</p>
            <CheckList items={plan.items} className="mt-7 border-t border-ink/10 pt-6" />
          </li>
        ))}
      </ul>
      <div className="mt-14 grid gap-4 border-l-2 border-saffron pl-5 sm:pl-6 lg:max-w-[860px]">
        <p className="text-[1rem] leading-relaxed text-gray-700">{PLANS_SECTION.note}</p>
        <p className="text-sm text-gray-500">
          {PLANS_SECTION.trialNote} <RichText text="See the [pricing page](/pricing) for the plans themselves." />
        </p>
      </div>
    </Band>
  );
}

// ── 3. How urgent ───────────────────────────────────────────────────────────────────────────────

/** Four bars, filled from the left: four for urgent, one for a question. Decorative. */
function Meter({ filled }: { filled: number }): ReactElement {
  return (
    <span aria-hidden="true" className="flex items-end gap-1">
      {[0, 1, 2, 3].map((bar) => (
        <span
          key={bar}
          className={clsx('w-1.5 rounded-sm', bar < filled ? 'bg-saffron' : 'bg-ink/12')}
          style={{ height: `${8 + bar * 4}px` }}
        />
      ))}
    </span>
  );
}

function Severity(): ReactElement {
  return (
    <Band tone="paper" labelledBy="severity">
      <SectionHeading id="severity" eyebrow={SEVERITY.eyebrow} title={SEVERITY.title} lead={SEVERITY.lead} />
      <ol className="mt-14 border-t-2 border-ink">
        {SEVERITY.levels.map((level, index) => (
          <li
            key={level.level}
            className="grid gap-x-10 gap-y-3 border-b border-ink/12 py-7 md:grid-cols-[11rem_minmax(0,1.1fr)_minmax(0,1fr)]"
          >
            <div className="flex items-center gap-3">
              <Meter filled={SEVERITY.levels.length - index} />
              <p className="font-brand text-[1.3rem] font-bold text-ink">{level.level}</p>
            </div>
            <div className="min-w-0">
              <h3 className="font-brand text-[1.1rem] leading-snug font-semibold text-ink">{level.title}</h3>
              <p className="mt-1.5 text-[0.98rem] leading-relaxed text-gray-600">{level.text}</p>
            </div>
            <p className="min-w-0 text-[0.95rem] leading-relaxed text-gray-500 md:pt-0.5">
              <span className="font-mono text-[0.68rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                For example
              </span>
              <br />
              {level.examples}
            </p>
          </li>
        ))}
      </ol>
    </Band>
  );
}

// ── 4. What to send ─────────────────────────────────────────────────────────────────────────────

function templateHref(): string {
  const body = `${REPORT.templateLines.join('\n\n')}\n`;
  return `mailto:${EMAILS.support}?subject=${encodeURIComponent(REPORT.subject)}&body=${encodeURIComponent(body)}`;
}

function WhatToSend(): ReactElement {
  return (
    <Band tone="white" labelledBy="what-to-send">
      <div className="grid gap-14 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:gap-20">
        <div className="min-w-0">
          <SectionHeading align="left" id="what-to-send" eyebrow={REPORT.eyebrow} title={REPORT.title} lead={REPORT.lead} />
          <ol className="mt-9 space-y-4">
            {REPORT.include.map((item, index) => (
              <li key={item} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3 text-[1rem] leading-relaxed text-gray-700">
                <span aria-hidden="true" className="font-brand text-[1.05rem] font-bold text-ink/35 tabular-nums">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <span className="min-w-0">{item}</span>
              </li>
            ))}
          </ol>
          <div className="mt-10 rounded-xl border border-saffron/50 bg-saffron-soft p-5 sm:p-6">
            <p className="flex items-center gap-2.5 font-brand text-[1.1rem] font-bold text-ink">
              <Ban className="h-[1.1rem] w-[1.1rem] text-saffron-ink" aria-hidden="true" />
              {REPORT.neverTitle}
            </p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-[0.98rem] text-gray-800 marker:text-saffron-ink">
              {REPORT.never.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p className="mt-3 text-sm leading-relaxed text-saffron-ink">{REPORT.neverNote}</p>
          </div>
        </div>

        {/* the ready-made message */}
        <div className="min-w-0 lg:pt-4">
          <BoardTile caption={REPORT.templateCaption} className="p-5! shadow-md! sm:p-7!">
            <dl className="divide-y divide-ink/10 border-y border-ink/10 text-sm">
              <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-3 py-3">
                <dt className="text-gray-500">To</dt>
                <dd className="min-w-0 [overflow-wrap:anywhere] text-ink">{EMAILS.support}</dd>
              </div>
              <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-3 py-3">
                <dt className="text-gray-500">Subject</dt>
                <dd className="min-w-0 font-semibold text-ink">{REPORT.subject}</dd>
              </div>
            </dl>
            <div className="space-y-4 py-6 font-mono text-[0.8125rem] leading-relaxed text-gray-700">
              {REPORT.templateLines.map((line) => (
                <p key={line}>
                  {line}
                  <span aria-hidden="true" className="mt-2 block h-px w-full bg-ink/10" />
                </p>
              ))}
            </div>
            <div className="border-t border-ink/10 pt-5">
              <ButtonLink href={templateHref()} variant="ink" icon="mail" className="max-w-full whitespace-normal! text-center">
                {REPORT.button}
              </ButtonLink>
            </div>
          </BoardTile>
        </div>
      </div>
    </Band>
  );
}

// ── 5. Look here first ──────────────────────────────────────────────────────────────────────────

function Elsewhere(): ReactElement {
  return (
    <Band tone="paper" labelledBy="look-first">
      <SectionHeading id="look-first" eyebrow={ELSEWHERE.eyebrow} title={ELSEWHERE.title} lead={ELSEWHERE.lead} />
      <ul className="mt-12 grid gap-x-12 border-t-2 border-ink md:grid-cols-2">
        {ELSEWHERE.links.map((link) => (
          <li key={link.href} className="min-w-0">
            <SiteLink
              href={link.href}
              className="group flex items-start gap-4 border-b border-ink/12 py-5 outline-none focus-visible:bg-white focus-visible:ring-2 focus-visible:ring-ink"
            >
              <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
                <SiteIcon name={link.icon} className="h-[1.1rem] w-[1.1rem]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-brand text-[1.1rem] font-bold text-ink underline decoration-transparent decoration-2 underline-offset-4 transition-colors group-hover:decoration-saffron">
                  {link.title}
                </span>
                <span className="mt-0.5 block text-[0.9375rem] leading-relaxed text-gray-600">{link.text}</span>
              </span>
              <ArrowUpRight
                className="mt-1 h-4 w-4 flex-none text-gray-400 transition-colors group-hover:text-ink"
                aria-hidden="true"
              />
            </SiteLink>
          </li>
        ))}
      </ul>
    </Band>
  );
}

export default function SupportPage(): ReactElement {
  usePageMeta(PAGES.support);
  return (
    <>
      <PageIntro
        kicker={HERO.kicker}
        title={HERO.title}
        accent={HERO.accent}
        lead={<p>{HERO.lead}</p>}
        aside={<HoursTile />}
      />
      <Plans />
      <Severity />
      <WhatToSend />
      <Elsewhere />
    </>
  );
}
