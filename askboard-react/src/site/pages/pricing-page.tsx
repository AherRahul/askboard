/**
 * Pricing `/pricing`, also the page "Upgrade plan" in the app opens.
 *
 * Six bands:
 *   1. the hero and the plans: a large ink Team panel (with its own monthly / yearly switch) beside the free
 *      trial and Enterprise, stacked;
 *   2. the calculator: slide to your team size (components/price-calculator.tsx);
 *   3. a team of ten elsewhere: list prices of other tools, each row linking to its compare page;
 *   4. what every plan includes;
 *   5. the money questions.
 * The footer carries the closing call to action, so the page ends on the questions.
 *
 * The trial's "unlimited" list comes from GET /public/plans; while it loads or when the API can't be reached,
 * the same list from the registry's mirror (TRIAL_FALLBACK) is shown, so the page never waits on the API.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Accordion } from '../components/accordion';
import { Band } from '../components/brand';
import { PriceCalculator } from '../components/price-calculator';
import {
  ArrowLink,
  ButtonLink,
  CheckList,
  Eyebrow,
  PageTitle,
  SectionHeading,
  SiteLink,
  StartFreeButton
} from '../components/primitives';
import { PAGES } from '../content/pages';
import { PRICES, priceText, rupees, TEAM } from '../content/prices';
import {
  CALCULATOR,
  ENTERPRISE_PLAN,
  FAQ,
  FAQ_HEADING,
  HERO,
  INCLUDED,
  TEAM_PLAN,
  TEN_PEOPLE,
  TRIAL,
  TRIAL_FALLBACK,
  trialChecks
} from '../content/pricing';
import { fetchPublicPlans, IPublicPlan } from '../site-api';
import { usePageMeta } from '../use-page-meta';

/** The free trial plan from the API, or the registry's mirror until it answers (or if it can't). */
function useTrialPlan(): IPublicPlan {
  const { data } = useQuery({
    queryKey: ['site', 'public-plans'],
    queryFn: fetchPublicPlans,
    retry: false,
    staleTime: 5 * 60_000
  });
  return data?.find((plan) => plan.key === 'free_tier') ?? TRIAL_FALLBACK;
}

type Billing = 'monthly' | 'yearly';

// ── 1. Hero and plans ───────────────────────────────────────────────────────────────────────────

/** The two-button monthly / yearly switch (aria-pressed), sized for the ink Team panel. */
function BillingSwitch({ billing, onChange }: { billing: Billing; onChange: (next: Billing) => void }): ReactElement {
  const options: { key: Billing; label: string }[] = [
    { key: 'monthly', label: 'Monthly' },
    { key: 'yearly', label: 'Yearly, 2 months free' }
  ];
  return (
    <div role="group" aria-label="Billing period" className="inline-flex rounded-full bg-white/10 p-1">
      {options.map((option) => (
        <button
          key={option.key}
          type="button"
          aria-pressed={billing === option.key}
          onClick={() => onChange(option.key)}
          className={clsx(
            'rounded-full px-3.5 py-1.5 text-sm font-semibold whitespace-nowrap transition-colors',
            'focus-visible:ring-2 focus-visible:ring-saffron focus-visible:outline-none',
            billing === option.key ? 'bg-white text-ink' : 'text-white/75 hover:text-white'
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** The Team plan: the big ink panel, the one most visitors are here for. */
function TeamPanel(): ReactElement {
  const [billing, setBilling] = useState<Billing>('monthly');
  const yearly = billing === 'yearly';
  return (
    <article
      aria-labelledby="plan-team"
      className="dot-grid-dark relative flex min-w-0 flex-col overflow-hidden rounded-xl bg-ink p-7 text-white shadow-xl sm:p-10"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <span className="inline-flex items-center gap-2 rounded-full bg-saffron px-3 py-1 text-xs font-bold text-ink">
            {TEAM_PLAN.tag}
          </span>
          <h2 id="plan-team" className="mt-4 font-brand text-[2rem] leading-none font-bold tracking-[-0.02em]">
            {TEAM_PLAN.name}
          </h2>
          <p className="mt-3 max-w-[420px] text-[0.9375rem] leading-relaxed text-white/70">{TEAM_PLAN.line}</p>
        </div>
        <BillingSwitch billing={billing} onChange={setBilling} />
      </div>

      <div className="mt-9 border-t border-white/10 pt-8" aria-live="polite">
        <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <span className="font-brand text-[3.4rem] leading-none font-bold tracking-[-0.03em] sm:text-[4.2rem]">
            {priceText(yearly ? PRICES.teamYearly : PRICES.teamMonthly)}
          </span>
          <span className="text-base text-white/70">{yearly ? 'a year' : 'a month'}, before GST</span>
        </p>
        <p className="mt-3 text-[0.9375rem] text-white/80">
          {yearly
            ? `That's ${priceText(PRICES.teamYearlyPerMonth)} a month for ${TEAM.members} people, then ${rupees(TEAM.extraMember * 10)} a year for each extra person.`
            : `For ${TEAM.members} people, then ${priceText(PRICES.extraMember)} a month for each extra person.`}
        </p>
      </div>

      <CheckList items={TEAM_PLAN.checks} columns={2} tone="dark" className="mt-8" />

      <dl className="mt-9 grid gap-px overflow-hidden rounded-lg bg-white/10 sm:grid-cols-3">
        {TEAM_PLAN.facts.map((fact) => (
          <div key={fact.value} className="flex min-w-0 flex-col-reverse justify-end bg-ink p-4">
            <dt className="mt-1 text-sm leading-snug text-white/65">{fact.label}</dt>
            <dd className="font-brand text-xl font-bold text-saffron">{fact.value}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-auto flex flex-wrap items-center gap-3 pt-9">
        <StartFreeButton variant="white" size="lg">
          {TEAM_PLAN.primary}
        </StartFreeButton>
        <ButtonLink href="/contact" variant="ghost-dark" size="lg">
          {TEAM_PLAN.secondary}
        </ButtonLink>
      </div>
    </article>
  );
}

/** A small pill with a tick ("Unlimited members"), for the trial's list. */
function TickChip({ text }: { text: string }): ReactElement {
  return (
    <li className="inline-flex items-center gap-1.5 rounded-full border border-ink/10 bg-paper px-2.5 py-1 text-[0.8125rem] text-gray-700">
      <Check className="h-3.5 w-3.5 flex-none text-ink" strokeWidth={3} aria-hidden="true" />
      {text}
    </li>
  );
}

function TrialCard({ checks }: { checks: string[] }): ReactElement {
  return (
    <article aria-labelledby="plan-trial" className="min-w-0 rounded-xl border border-ink/10 bg-white p-7 shadow-sm">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="plan-trial" className="font-brand text-xl font-bold text-ink">
          {TRIAL.name}
        </h2>
        <p className="text-right whitespace-nowrap">
          <span className="font-brand text-[1.75rem] leading-none font-bold text-ink">{TRIAL.price}</span>{' '}
          <span className="text-sm text-gray-600">{TRIAL.per}</span>
        </p>
      </div>
      <p className="mt-2 text-[0.9375rem] leading-relaxed text-gray-600">{TRIAL.line}</p>
      <ul className="mt-5 flex flex-wrap gap-1.5" aria-label="In the free trial">
        {checks.map((check) => (
          <TickChip key={check} text={check} />
        ))}
      </ul>
      <p className="mt-5 text-sm leading-relaxed text-gray-500">{TRIAL.after}</p>
      <StartFreeButton variant="ink" className="mt-6 w-full">
        {TRIAL.button}
      </StartFreeButton>
    </article>
  );
}

function EnterpriseCard(): ReactElement {
  return (
    <article aria-labelledby="plan-enterprise" className="min-w-0 rounded-xl border border-ink/10 bg-paper-deep p-7">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="plan-enterprise" className="font-brand text-xl font-bold text-ink">
          {ENTERPRISE_PLAN.name}
        </h2>
        <span className="font-brand text-[1.75rem] leading-none font-bold text-ink">{ENTERPRISE_PLAN.price}</span>
      </div>
      <p className="mt-2 text-[0.9375rem] leading-relaxed text-gray-600">{ENTERPRISE_PLAN.line}</p>
      <CheckList items={ENTERPRISE_PLAN.checks} className="mt-5" />
      <ArrowLink href="/enterprise" className="mt-6">
        {ENTERPRISE_PLAN.button}
      </ArrowLink>
    </article>
  );
}

function HeroAndPlans({ trialList }: { trialList: string[] }): ReactElement {
  return (
    <Band tone="grid" label="Plans" className="pt-14! sm:pt-20!">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
        <div className="min-w-0">
          <Eyebrow>{HERO.kicker}</Eyebrow>
          <PageTitle accent={HERO.accent} className="mt-4">
            {HERO.title}
          </PageTitle>
        </div>
        <p className="min-w-0 text-[1.0625rem] leading-relaxed text-pretty text-gray-600 lg:pb-2">{HERO.lead}</p>
      </div>

      <div className="mt-14 grid gap-6 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] lg:items-stretch">
        <TeamPanel />
        <div className="flex min-w-0 flex-col gap-6">
          <TrialCard checks={trialList} />
          <EnterpriseCard />
        </div>
      </div>
    </Band>
  );
}

// ── 2. Calculator ───────────────────────────────────────────────────────────────────────────────

function Calculator(): ReactElement {
  return (
    <Band tone="white" labelledBy="calculator">
      <SectionHeading eyebrow={CALCULATOR.kicker} title={CALCULATOR.title} lead={CALCULATOR.lead} id="calculator" />
      <div className="mt-12 grid gap-10 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:gap-16">
        <PriceCalculator initialMembers={10} />
        <dl className="min-w-0 divide-y divide-ink/10 border-y border-ink/10">
          {CALCULATOR.notes.map((note) => (
            <div key={note.title} className="py-5">
              <dt className="font-brand text-lg font-bold text-ink">{note.title}</dt>
              <dd className="mt-1.5 text-[0.9375rem] leading-relaxed text-gray-600">{note.text}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Band>
  );
}

// ── 3. A team of ten, elsewhere ─────────────────────────────────────────────────────────────────

function TenPeople(): ReactElement {
  return (
    <Band tone="paper" labelledBy="ten-people">
      <SectionHeading eyebrow={TEN_PEOPLE.kicker} title={TEN_PEOPLE.title} lead={TEN_PEOPLE.lead} id="ten-people" />
      {/* phones: one block per tool, the price beside the name */}
      <ul className="mt-10 divide-y divide-ink/10 overflow-hidden rounded-xl border border-ink/10 bg-white sm:hidden">
        {TEN_PEOPLE.rows.map((row) => (
          <li key={row.tool} className={clsx('px-5 py-4', row.ours && 'bg-saffron-soft/70')}>
            <p className="flex items-baseline justify-between gap-4">
              {row.ours ? (
                <span className="font-brand text-base font-bold text-ink">{row.tool}</span>
              ) : (
                <SiteLink
                  href={row.href}
                  className="font-brand text-base font-bold text-ink underline decoration-ink/20 underline-offset-4"
                >
                  {row.tool}
                </SiteLink>
              )}
              <span className="font-brand text-lg font-bold whitespace-nowrap text-ink tabular-nums">
                {row.price}
                <span className="sr-only"> a month</span>
              </span>
            </p>
            <p className="mt-1 text-sm text-gray-600">{row.setup}</p>
          </li>
        ))}
      </ul>
      <div className="mt-12 hidden overflow-x-auto rounded-xl border border-ink/10 bg-white sm:block">
        <table className="w-full min-w-[560px] border-collapse text-left">
          <caption className="sr-only">What ten people pay a month, at list prices, before tax</caption>
          <thead>
            <tr className="border-b border-ink/10 font-mono text-[0.7rem] tracking-[0.14em] text-gray-500 uppercase">
              <th scope="col" className="px-6 py-4 font-semibold">
                Tool
              </th>
              <th scope="col" className="px-6 py-4 font-semibold">
                What the ten are on
              </th>
              <th scope="col" className="px-6 py-4 text-right font-semibold">
                A month
              </th>
            </tr>
          </thead>
          <tbody>
            {TEN_PEOPLE.rows.map((row) => (
              <tr
                key={row.tool}
                className={clsx('border-b border-ink/10 last:border-b-0', row.ours && 'bg-saffron-soft/70')}
              >
                <th scope="row" className="px-6 py-5 align-top">
                  <span className="flex items-center gap-2.5">
                    <span
                      aria-hidden="true"
                      className={clsx('h-2 w-2 flex-none rounded-full', row.ours ? 'bg-saffron' : 'bg-ink/20')}
                    />
                    {row.ours ? (
                      <span className="font-brand text-base font-bold text-ink">{row.tool}</span>
                    ) : (
                      <SiteLink
                        href={row.href}
                        className="font-brand text-base font-bold text-ink underline decoration-ink/20 underline-offset-4 hover:decoration-saffron"
                      >
                        {row.tool}
                      </SiteLink>
                    )}
                  </span>
                </th>
                <td className="px-6 py-5 align-top text-[0.9375rem] text-gray-600">{row.setup}</td>
                <td
                  className={clsx(
                    'px-6 py-5 text-right align-top font-brand text-lg font-bold whitespace-nowrap tabular-nums',
                    row.ours ? 'text-ink' : 'text-gray-700'
                  )}
                >
                  {row.price}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-sm text-gray-500">{TEN_PEOPLE.note}</p>
    </Band>
  );
}

// ── 4. In every plan ────────────────────────────────────────────────────────────────────────────

function Included(): ReactElement {
  return (
    <Band tone="white" labelledBy="included">
      <SectionHeading eyebrow={INCLUDED.kicker} title={INCLUDED.title} align="left" id="included" />
      <div className="mt-12 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
        {INCLUDED.groups.map((group, index) => (
          <div key={group.title} className="min-w-0 border-t-2 border-ink pt-5">
            <p className="font-mono text-xs font-semibold text-gray-500">0{index + 1}</p>
            <h3 className="mt-1 font-brand text-lg font-bold text-ink">{group.title}</h3>
            <CheckList items={group.items} className="mt-4" />
          </div>
        ))}
      </div>
    </Band>
  );
}

// ── 5. Money questions ──────────────────────────────────────────────────────────────────────────

function Faq(): ReactElement {
  return (
    <Band tone="paper" labelledBy="pricing-faq">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-16">
        <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
          <Eyebrow>{FAQ_HEADING.kicker}</Eyebrow>
          <h2
            id="pricing-faq"
            className="mt-4 font-brand text-[2rem] leading-[1.06] font-bold tracking-[-0.02em] text-balance text-ink sm:text-[2.75rem]"
          >
            {FAQ_HEADING.title}
          </h2>
          <p className="mt-5 text-[0.9375rem] text-gray-600">
            Something else?{' '}
            <SiteLink href="/contact" className="font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-4">
              Ask us directly
            </SiteLink>
            .
          </p>
        </div>
        <Accordion items={FAQ} className="min-w-0" />
      </div>
    </Band>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function PricingPage(): ReactElement {
  usePageMeta(PAGES.pricing);
  const trialList = trialChecks(useTrialPlan());

  return (
    <>
      <HeroAndPlans trialList={trialList} />
      <Calculator />
      <TenPeople />
      <Included />
      <Faq />
    </>
  );
}
