/**
 * Partners `/partners`: for people who set up boards and data for their clients. The words, what partners
 * get (PARTNER_OFFER) and the TallyPrime facts are in content/partners.ts.
 *
 * Layout, top to bottom:
 * 1. Intro on the dot grid: the H1 with its serif accent, the lead, "Apply by email" and a link down to how it
 *    works; beside it a pinned tile showing the idea: one sign-in, a workspace for each client.
 * 2. White: the four kinds of partner in a row under heavy rules (two by two on tablets, a stack on phones); the
 *    accounting firms' column points down to the TallyPrime band.
 * 3. Ink: TallyPrime for accounting and CA firms (#tallyprime): what the sync does, beside a panel of the
 *    connection's facts.
 * 4. Paper: what partners get, the heading held at the left, the four benefits between hairlines at the right,
 *    and the line that referral or resale terms are agreed with each partner.
 * 5. White: how it works (#how-it-works) on the numbered timeline, then who is a good fit.
 * 6. Paper: questions, with the apply button under the heading.
 * 7. White: apply, as a saffron panel with what to include and the mail button.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { ReactElement } from 'react';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { FaqSplit, KeyPanel, StepTimeline } from '../components/page-blocks';
import { PageIntro } from '../components/page-intro';
import {
  Accent,
  ArrowLink,
  ButtonLink,
  CheckList,
  IconFeature,
  IconTile,
  SectionHeading
} from '../components/primitives';
import { PAGES } from '../content/pages';
import {
  APPLY,
  APPLY_LINES,
  applyHref,
  FAQ,
  FIT,
  HERO,
  KINDS,
  PARTNER_OFFER,
  STEPS,
  TALLY
} from '../content/partners';
import { usePageMeta } from '../use-page-meta';

// ── 1. Intro ────────────────────────────────────────────────────────────────────────────────────

/** One sign-in, a workspace per client: an illustration in words, with a role on each row. */
function WorkspacesTile(): ReactElement {
  return (
    <BoardTile caption={HERO.tileCaption} className="p-6! shadow-md! sm:p-7! lg:ml-auto lg:max-w-[430px]">
      <ul className="divide-y divide-ink/10 border-y border-ink/10">
        {HERO.tileRows.map((row, index) => (
          <li key={row.name} className="flex items-center gap-3 py-3.5">
            <span
              className={clsx(
                'grid h-9 w-9 flex-none place-items-center rounded-lg',
                index === 0 ? 'bg-saffron text-ink' : 'bg-ink text-white'
              )}
            >
              <SiteIcon name={row.icon} className="h-4 w-4" />
            </span>
            <span className="min-w-0 flex-1 truncate text-[0.98rem] font-semibold text-ink">{row.name}</span>
            <span className="flex-none rounded-full bg-paper-deep px-2.5 py-0.5 text-xs font-semibold text-gray-600">
              {row.role}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-sm leading-relaxed text-gray-500">{HERO.tileNote}</p>
    </BoardTile>
  );
}

// ── 2. Who it is for ────────────────────────────────────────────────────────────────────────────

function Kinds(): ReactElement {
  const last = KINDS.items.length - 1;
  return (
    <Band tone="white" labelledBy="partner-kinds">
      <SectionHeading id="partner-kinds" eyebrow={KINDS.eyebrow} title={KINDS.title} lead={KINDS.lead} />
      <ul className="mt-14 grid gap-12 sm:grid-cols-2 sm:gap-10 lg:grid-cols-4 lg:gap-8">
        {KINDS.items.map((kind, index) => (
          <li
            key={kind.title}
            className={clsx('flex min-w-0 flex-col border-t-2 pt-6', index === last ? 'border-saffron' : 'border-ink')}
          >
            <IconFeature item={kind} />
            {index === last ? (
              <ArrowLink href="#tallyprime" className="mt-5">
                How the TallyPrime sync works
              </ArrowLink>
            ) : null}
          </li>
        ))}
      </ul>
    </Band>
  );
}

// ── 3. TallyPrime, on ink ───────────────────────────────────────────────────────────────────────

function Tally(): ReactElement {
  return (
    <Band tone="ink" labelledBy="tallyprime-title" className="dot-grid-dark scroll-mt-16" id="tallyprime">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:items-center lg:gap-20">
        <div className="min-w-0">
          <SectionHeading
            align="left"
            dark
            id="tallyprime-title"
            eyebrow={TALLY.eyebrow}
            title={
              <>
                {TALLY.title} <Accent dark>{TALLY.accent}</Accent>
              </>
            }
            lead={TALLY.lead}
          />
          <CheckList tone="dark" items={TALLY.checks} className="mt-8" />
        </div>
        <KeyPanel dark caption={TALLY.panelCaption} rows={TALLY.rows} />
      </div>
    </Band>
  );
}

// ── 4. What partners get ────────────────────────────────────────────────────────────────────────

function Offer(): ReactElement {
  return (
    <Band tone="paper" labelledBy="partner-offer">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.3fr)] lg:gap-20">
        <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
          <SectionHeading
            align="left"
            id="partner-offer"
            eyebrow={PARTNER_OFFER.eyebrow}
            title={PARTNER_OFFER.title}
            lead={PARTNER_OFFER.lead}
          />
          <p className="mt-8 border-l-2 border-saffron pl-5 text-[1rem] leading-relaxed text-gray-700">
            {PARTNER_OFFER.terms}
          </p>
        </div>
        <ul className="min-w-0 border-t border-ink/15">
          {PARTNER_OFFER.items.map((item, index) => (
            <li
              key={item.title}
              className="grid grid-cols-[auto_minmax(0,1fr)] gap-5 border-b border-ink/15 py-7 sm:grid-cols-[3rem_auto_minmax(0,1fr)] sm:gap-6"
            >
              <span
                aria-hidden="true"
                className="hidden font-brand text-[1.5rem] leading-none font-bold text-ink/25 tabular-nums sm:block"
              >
                {String(index + 1).padStart(2, '0')}
              </span>
              <IconTile icon={item.icon} />
              <div className="min-w-0">
                <h3 className="font-brand text-[1.2rem] font-semibold text-ink">{item.title}</h3>
                <p className="mt-1.5 text-[0.98rem] leading-relaxed text-gray-600">{item.text}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Band>
  );
}

// ── 5. How it works ─────────────────────────────────────────────────────────────────────────────

function HowItWorks(): ReactElement {
  return (
    <Band tone="white" labelledBy="how-it-works-title" id="how-it-works" className="scroll-mt-16">
      <SectionHeading id="how-it-works-title" eyebrow={STEPS.eyebrow} title={STEPS.title} lead={STEPS.lead} />
      <StepTimeline steps={STEPS.items} surface="white" className="mt-14" />
      <div className="mt-16 grid gap-6 rounded-xl border border-ink/10 bg-paper p-6 sm:p-8 lg:grid-cols-[14rem_minmax(0,1fr)] lg:gap-10">
        <h3 className="font-brand text-[1.35rem] font-bold text-ink">{FIT.title}</h3>
        <CheckList items={FIT.items} columns={2} />
      </div>
    </Band>
  );
}

// ── 6. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions(): ReactElement {
  return (
    <Band tone="paper" labelledBy="partner-faq">
      <FaqSplit
        id="partner-faq"
        eyebrow="Questions"
        title="Asked by partners"
        lead="Anything else, ask in your application. A person reads every one."
        items={FAQ}
      >
        <ButtonLink href={applyHref()} variant="ink" icon="mail">
          {APPLY.button}
        </ButtonLink>
      </FaqSplit>
    </Band>
  );
}

// ── 7. Apply ────────────────────────────────────────────────────────────────────────────────────

function Apply(): ReactElement {
  return (
    <Band tone="white" labelledBy="apply-title">
      <div
        id="apply"
        className="grid scroll-mt-24 gap-10 rounded-xl border border-saffron/50 bg-saffron-soft p-6 sm:p-10 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:items-center lg:gap-16"
      >
        <div className="min-w-0">
          <p className="font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-saffron-ink uppercase">
            {APPLY.eyebrow}
          </p>
          <h2
            id="apply-title"
            className="mt-3 font-brand text-[1.9rem] leading-tight font-bold tracking-[-0.02em] text-ink sm:text-[2.4rem]"
          >
            {APPLY.title}
          </h2>
          <p className="mt-4 text-[1.0625rem] leading-relaxed [overflow-wrap:anywhere] text-gray-700">{APPLY.lead}</p>
          <ButtonLink href={applyHref()} variant="ink" size="lg" icon="mail" arrow className="mt-7">
            {APPLY.button}
          </ButtonLink>
        </div>
        <div className="min-w-0 rounded-xl bg-white/70 p-5 sm:p-6">
          <p className="font-brand text-[1.1rem] font-bold text-ink">{APPLY.includeTitle}</p>
          <ul className="mt-3 space-y-2.5">
            {APPLY_LINES.map((line) => (
              <li key={line} className="flex gap-3 text-[0.98rem] leading-relaxed text-gray-700">
                <span aria-hidden="true" className="mt-2.5 h-1.5 w-1.5 flex-none rounded-full bg-saffron-ink" />
                <span className="min-w-0">{line.replace(/:$/, '')}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Band>
  );
}

export default function PartnersPage(): ReactElement {
  usePageMeta(PAGES.partners);
  return (
    <>
      <PageIntro
        kicker={HERO.kicker}
        title={HERO.title}
        accent={HERO.accent}
        lead={<p>{HERO.lead}</p>}
        actions={
          <>
            <ButtonLink href={applyHref()} variant="ink" icon="mail" arrow>
              {HERO.apply}
            </ButtonLink>
            <ArrowLink href="#how-it-works">{HERO.how}</ArrowLink>
          </>
        }
        aside={<WorkspacesTile />}
      />
      <Kinds />
      <Tally />
      <Offer />
      <HowItWorks />
      <Questions />
      <Apply />
    </>
  );
}
