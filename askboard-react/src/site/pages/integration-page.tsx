/**
 * One integration `/integrations/<slug>`: a template filled from content/integrations (one IIntegration per
 * page). An unknown slug shows the site's Not found page.
 *
 * Layout, top to bottom:
 * 1. Hero on the dotted board: the breadcrumb kicker (Integrations / group), the H1 with its serif accent, the
 *    lead, the formats it covers as chips, the sign-up button and the guide link. Beside it on wide screens (under
 *    it on phones) a pinned "At a glance" tile: the monogram, the name, and five label and value rows.
 * 2. White: what it does in the product, three items in columns along a rule (not cards).
 * 3. Ink: how the data stays current (or, for channels and AI clients, how it sends or connects): the heading
 *    and the explanation at the left; at the right the three ways data gets in with this one lit, then the facts
 *    as a check list.
 * 4. Paper: what you need, as a ledger of the form's fields with the "required" ones marked, the one piece of
 *    setup advice in a saffron note under the heading.
 * 5. White: the set-up steps on the numbered timeline, then the step-by-step guides as chips.
 * 6. Paper: the security notes, a shield per line, with a link to the security page.
 * 7. White (when the integration has questions): the questions, heading held at the left.
 * 8. The band after: three related integrations as tiles, and the link back to all of them.
 * The footer then carries the closing call to action.
 */
import { BookOpen } from 'lucide-react';
import clsx from 'clsx';
import { ReactElement } from 'react';
import { useParams } from 'react-router-dom';
import { PRODUCT_NAME } from '../../shared/brand';
import { Band, BandTone, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { IntegrationMark } from '../components/integration-mark';
import { IntegrationModes } from '../components/integration-modes';
import { INTEGRATION_FOCUS, IntegrationTile } from '../components/integration-tile';
import { FaqSplit, StepTimeline } from '../components/page-blocks';
import {
  Accent,
  ArrowLink,
  CheckList,
  Container,
  Eyebrow,
  IconTile,
  PageTitle,
  SectionHeading,
  SiteLink,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import { IIntegration, INTEGRATION_GROUPS, integrationBySlug } from '../content/integrations';
import { usePageMeta } from '../use-page-meta';
import NotFoundPage from './not-found-page';

/** "four", for the steps heading. */
const COUNT_WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six'];

/** The name headings use: the short one when the full name is long. */
function shortName(item: IIntegration): string {
  return item.short ?? item.name;
}

// ── 1. Hero and the glance tile ─────────────────────────────────────────────────────────────────

function Glance({ item }: { item: IIntegration }): ReactElement {
  return (
    <BoardTile caption="At a glance" className="p-6! sm:p-7! lg:ml-auto lg:w-full lg:max-w-[440px]">
      <div className="flex items-center gap-4">
        <IntegrationMark item={item} size="lg" />
        <div className="min-w-0">
          <p className="font-brand text-[1.3rem] leading-tight font-bold text-ink">{item.name}</p>
          <p className="mt-1 text-sm text-gray-600">{item.kind}</p>
        </div>
      </div>
      <dl className="mt-6 divide-y divide-ink/10 border-t border-ink/10">
        {item.glance.map(([label, value]) => (
          <div key={label} className="grid gap-1 py-3 sm:grid-cols-[8.5rem_minmax(0,1fr)] sm:gap-4">
            <dt className="font-mono text-[0.7rem] font-semibold tracking-[0.12em] text-gray-500 uppercase sm:pt-0.5">
              {label}
            </dt>
            <dd className="min-w-0 text-[0.95rem] text-ink [overflow-wrap:anywhere]">{value}</dd>
          </div>
        ))}
      </dl>
    </BoardTile>
  );
}

function Hero({ item }: { item: IIntegration }): ReactElement {
  const group = INTEGRATION_GROUPS.find((entry) => entry.key === item.group);
  return (
    <section aria-label="Introduction" className="dot-grid bg-paper pt-12 pb-20 sm:pt-16 sm:pb-24">
      <Container>
        <div className="grid gap-12 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>
              <SiteLink href="/integrations" className={clsx('underline-offset-4 hover:underline', INTEGRATION_FOCUS)}>
                Integrations
              </SiteLink>
              <span aria-hidden="true">/</span>
              <span>{group?.label ?? item.kind}</span>
            </Eyebrow>
            <PageTitle className="mt-5" accent={item.accent}>
              {item.title}
            </PageTitle>
            <p className="mt-6 max-w-[640px] text-[1.125rem] leading-relaxed text-pretty text-gray-700">{item.lead}</p>
            {item.covers ? (
              <ul className="mt-6 flex flex-wrap gap-2" aria-label="Covers">
                {item.covers.map((cover) => (
                  <li
                    key={cover}
                    className="rounded-full border border-ink/12 bg-white px-3 py-1 text-sm font-medium text-gray-700"
                  >
                    {cover}
                  </li>
                ))}
              </ul>
            ) : null}
            <div className="mt-8 flex flex-wrap items-center gap-x-7 gap-y-4">
              <StartFreeButton variant="ink" size="lg" />
              <ArrowLink href={item.guides[0].href}>Read the guide</ArrowLink>
            </div>
            <TrialNote className="mt-4" />
          </div>
          <div className="min-w-0">
            <Glance item={item} />
          </div>
        </div>
      </Container>
    </section>
  );
}

// ── 2. What it does here ────────────────────────────────────────────────────────────────────────

function Uses({ item }: { item: IIntegration }): ReactElement {
  return (
    <Band tone="white" labelledBy="uses">
      <SectionHeading
        id="uses"
        eyebrow={`In ${PRODUCT_NAME}`}
        title={`What ${shortName(item)} does here`}
        lead={item.summary}
      />
      <ul className="mt-14 grid gap-10 md:grid-cols-3 md:gap-8">
        {item.uses.map((use) => (
          <li key={use.title} className="min-w-0 border-t-2 border-ink pt-6">
            <IconTile icon={use.icon} size="sm" />
            <h3 className="mt-5 font-brand text-[1.2rem] font-semibold text-ink">{use.title}</h3>
            <p className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">{use.text}</p>
          </li>
        ))}
      </ul>
    </Band>
  );
}

// ── 3. How it stays current, on ink ─────────────────────────────────────────────────────────────

function Current({ item }: { item: IIntegration }): ReactElement {
  const { current } = item;
  return (
    <Band tone="ink" labelledBy="current" className="dot-grid-dark">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-20">
        <SectionHeading
          align="left"
          dark
          id="current"
          eyebrow={current.eyebrow}
          title={
            <>
              {current.title} <Accent dark>{current.accent}</Accent>
            </>
          }
          lead={current.text}
        />
        <div className="min-w-0">
          {current.mode ? <IntegrationModes active={current.mode} /> : null}
          <CheckList
            tone="dark"
            items={current.points}
            className={clsx('gap-y-3.5!', current.mode && 'mt-8 border-t border-white/10 pt-8')}
          />
        </div>
      </div>
    </Band>
  );
}

// ── 4. What you need ────────────────────────────────────────────────────────────────────────────

function Needs({ item }: { item: IIntegration }): ReactElement {
  const { needs } = item;
  return (
    <Band tone="paper" labelledBy="needs">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.35fr)] lg:gap-16">
        <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
          <SectionHeading align="left" id="needs" eyebrow="Before you start" title="What you need" lead={needs.lead} />
          {needs.hint ? (
            <div className="mt-8 rounded-xl border border-saffron/50 bg-saffron-soft p-5">
              <p className="flex items-center gap-2 font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-saffron-ink uppercase">
                <SiteIcon name="lightbulb" className="h-4 w-4" />
                Do this first
              </p>
              <p className="mt-2 text-[0.98rem] leading-relaxed text-ink">{needs.hint}</p>
            </div>
          ) : null}
        </div>
        <dl className="min-w-0 border-t-2 border-ink">
          {needs.fields.map((field) => (
            <div
              key={field.name}
              className="grid gap-1.5 border-b border-ink/10 py-5 sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)] sm:gap-6"
            >
              <dt className="min-w-0">
                <span className="font-brand text-[1.02rem] font-semibold text-ink">{field.name}</span>
                {field.required ? (
                  <span className="mt-1 block font-mono text-[0.66rem] font-semibold tracking-[0.12em] text-saffron-ink uppercase">
                    Required
                  </span>
                ) : null}
              </dt>
              <dd className="min-w-0 text-[0.98rem] leading-relaxed text-gray-600 [overflow-wrap:anywhere]">
                {field.note}
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </Band>
  );
}

// ── 5. Steps and guides ─────────────────────────────────────────────────────────────────────────

function Steps({ item }: { item: IIntegration }): ReactElement {
  const four = item.steps.length === 4;
  return (
    <Band tone="white" labelledBy="steps">
      <SectionHeading
        id="steps"
        eyebrow="Set it up"
        title={`Up and running in ${COUNT_WORDS[item.steps.length] ?? item.steps.length} steps`}
        lead="The guides below walk through every screen, if you would like to follow along."
      />
      <StepTimeline
        steps={item.steps}
        surface="white"
        className={clsx('mt-14', four && 'md:grid-cols-2! md:gap-y-12! lg:grid-cols-4!')}
      />
      <div className="mt-14 flex flex-col gap-4 border-t border-ink/10 pt-8 lg:flex-row lg:items-center lg:gap-10">
        <p className="flex-none font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-gray-500 uppercase">
          Step-by-step guides
        </p>
        <ul className="flex flex-wrap gap-2.5">
          {item.guides.map((guide) => (
            <li key={guide.href}>
              <SiteLink
                href={guide.href}
                className={clsx(
                  'inline-flex items-center gap-2 rounded-full border border-ink/15 bg-white px-4 py-2.5 text-[0.9375rem] font-semibold text-ink transition-colors hover:border-ink/40',
                  INTEGRATION_FOCUS
                )}
              >
                <BookOpen className="h-4 w-4 flex-none text-ink" aria-hidden="true" />
                {guide.label}
              </SiteLink>
            </li>
          ))}
        </ul>
      </div>
    </Band>
  );
}

// ── 6. Security notes ───────────────────────────────────────────────────────────────────────────

function Security({ item }: { item: IIntegration }): ReactElement {
  return (
    <Band tone="paper" labelledBy="security">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.35fr)] lg:gap-16">
        <div className="min-w-0">
          <SectionHeading
            align="left"
            id="security"
            eyebrow="Kept safe"
            title="Security notes"
            lead="How the credentials are kept, and what stops anything going further than it should."
          />
          <ArrowLink href="/security" className="mt-7">
            How {PRODUCT_NAME} protects your data
          </ArrowLink>
        </div>
        <ul className="min-w-0 border-t-2 border-ink">
          {item.security.map((note) => (
            <li key={note} className="flex gap-4 border-b border-ink/10 py-5">
              <span className="grid h-8 w-8 flex-none place-items-center rounded-full bg-ink text-saffron">
                <SiteIcon name="check-shield" className="h-4 w-4" />
              </span>
              <p className="min-w-0 pt-1 text-[1rem] leading-relaxed text-gray-700">{note}</p>
            </li>
          ))}
        </ul>
      </div>
    </Band>
  );
}

// ── 7. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions({ item }: { item: IIntegration }): ReactElement | null {
  if (!item.faq || item.faq.length === 0) return null;
  return (
    <Band tone="white" labelledBy="integration-faq">
      <FaqSplit id="integration-faq" eyebrow="Questions" title={`${shortName(item)}: what people ask`} items={item.faq}>
        <ArrowLink href={item.guides[0].href}>Read the full guide</ArrowLink>
      </FaqSplit>
    </Band>
  );
}

// ── 8. Related ──────────────────────────────────────────────────────────────────────────────────

function Related({ item, tone }: { item: IIntegration; tone: BandTone }): ReactElement {
  const related = item.related
    .map((slug) => integrationBySlug(slug))
    .filter((entry): entry is IIntegration => Boolean(entry));
  return (
    <Band tone={tone} labelledBy="related">
      <SectionHeading align="left" id="related" eyebrow="Related" title="Often used alongside" />
      <ul className="mt-10 grid gap-4 md:grid-cols-3">
        {related.map((entry) => (
          <li key={entry.slug} className="min-w-0">
            <IntegrationTile item={entry} />
          </li>
        ))}
      </ul>
      <p className="mt-10 flex flex-wrap gap-x-8 gap-y-3">
        <ArrowLink href="/integrations">All integrations</ArrowLink>
        <ArrowLink href="/features">What {PRODUCT_NAME} does with the data</ArrowLink>
      </p>
    </Band>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

function Integration({ item }: { item: IIntegration }): ReactElement {
  usePageMeta({
    title: item.metaTitle ?? `${item.name} integration`,
    description: item.summary,
    path: `/integrations/${item.slug}`
  });
  const hasFaq = Boolean(item.faq && item.faq.length > 0);
  return (
    <>
      <Hero item={item} />
      <Uses item={item} />
      <Current item={item} />
      <Needs item={item} />
      <Steps item={item} />
      <Security item={item} />
      <Questions item={item} />
      <Related item={item} tone={hasFaq ? 'paper' : 'white'} />
    </>
  );
}

export default function IntegrationPage(): ReactElement {
  const { slug } = useParams();
  const item = integrationBySlug(slug);
  return item ? <Integration key={item.slug} item={item} /> : <NotFoundPage />;
}
