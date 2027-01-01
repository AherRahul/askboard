/**
 * The feature page template `/features/<slug>` (plan 12, 3.16): one page per feature, the words in
 * content/features/<slug>.ts. An unknown slug shows the site's Not found page.
 *
 * Layout, top to bottom:
 * 1. Hero on the dotted board: the feature's name as the kicker and the H1 with its serif accent at the left,
 *    the lead and the buttons beside it, then the feature acted out as tiles pinned on a board (FeatureStage).
 * 2. White: what it gives you, as a bento of six tiles of different sizes (one tall, two wide).
 * 3. Ink: the one moment that matters most for this feature, with a small panel of example values.
 * 4. Paper: three set-up steps on a numbered timeline, with the step-by-step guides under them.
 * 5. White: the questions, with the heading held at the left.
 * 6. Paper: the two features it pairs with, and the links to all features and the comparisons.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { BookOpen } from 'lucide-react';
import { ReactElement } from 'react';
import { useParams } from 'react-router-dom';
import { PRODUCT_NAME } from '../../shared/brand';
import { Band, BoardTile } from '../components/brand';
import { FeatureStage } from '../components/feature-stage';
import { FaqSplit, KeyPanel, StepTimeline } from '../components/page-blocks';
import {
  Accent,
  ArrowLink,
  Container,
  Eyebrow,
  LinkCard,
  PageTitle,
  SectionHeading,
  SiteLink,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import { featureBySlug, IFeature } from '../content/features';
import { usePageMeta } from '../use-page-meta';
import NotFoundPage from './not-found-page';

// ── 1. Hero and the board ───────────────────────────────────────────────────────────────────────

function Hero({ feature }: { feature: IFeature }): ReactElement {
  return (
    <section aria-label="Introduction" className="dot-grid bg-paper pt-12 pb-20 sm:pt-16 sm:pb-28">
      <Container>
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>{feature.name}</Eyebrow>
            <PageTitle className="mt-5" accent={feature.titleAccent}>
              {feature.title}
            </PageTitle>
          </div>
          <div className="min-w-0 lg:pb-2">
            <p className="text-[1.125rem] leading-relaxed text-pretty text-gray-700">{feature.lead}</p>
            <div className="mt-7 flex flex-wrap items-center gap-x-7 gap-y-4">
              <StartFreeButton size="lg" />
              <ArrowLink href={feature.guide}>Read the guide</ArrowLink>
            </div>
            <TrialNote className="mt-4" />
          </div>
        </div>
        <FeatureStage slug={feature.slug} className="mt-14 sm:mt-16" />
      </Container>
    </section>
  );
}

// ── 2. What it gives you: the bento ─────────────────────────────────────────────────────────────

/**
 * Where each of the six tiles sits on the three-column grid (wide screens):
 *   A B B
 *   A C D
 *   E F F
 * The first tile is the tall saffron one; B and F run wide. On phones they stack; at tablet width, two across.
 */
const BENTO_SPANS = ['lg:row-span-2', 'lg:col-span-2', '', '', '', 'lg:col-span-2'];

function Bento({ feature }: { feature: IFeature }): ReactElement {
  const [first, ...rest] = feature.whatYouGet;
  return (
    <Band tone="white" labelledBy="what-you-get">
      <SectionHeading eyebrow="What you get" title={feature.getTitle} lead={feature.cardText} id="what-you-get" />
      <ul className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {/* the tall tile: the headline benefit, set larger on saffron */}
        <li
          className={clsx(
            'flex min-w-0 flex-col justify-between gap-10 rounded-xl border border-saffron/40 bg-saffron-soft p-7',
            BENTO_SPANS[0]
          )}
        >
          <span aria-hidden="true" className="font-brand text-[4rem] leading-none font-bold text-saffron-ink">
            01
          </span>
          <div>
            <h3 className="font-brand text-[1.6rem] leading-tight font-semibold text-ink">{first.title}</h3>
            <p className="mt-3 text-[1rem] leading-relaxed text-gray-700">{first.text}</p>
          </div>
        </li>
        {rest.map((item, index) => (
          <BoardTile
            key={item.title}
            as="li"
            caption={String(index + 2).padStart(2, '0')}
            className={clsx('p-6 sm:p-7', BENTO_SPANS[index + 1])}
          >
            <h3 className="font-brand text-[1.2rem] font-semibold text-ink">{item.title}</h3>
            <p className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">{item.text}</p>
          </BoardTile>
        ))}
      </ul>
    </Band>
  );
}

// ── 3. The moment, on ink ───────────────────────────────────────────────────────────────────────

function Moment({ feature }: { feature: IFeature }): ReactElement {
  const { moment } = feature;
  return (
    <Band tone="ink" labelledBy="key-moment" className="dot-grid-dark">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:items-center lg:gap-20">
        <SectionHeading
          align="left"
          dark
          eyebrow={moment.eyebrow}
          title={
            <>
              {moment.title} <Accent dark>{moment.accent}</Accent>
            </>
          }
          lead={moment.text}
          id="key-moment"
        />
        <KeyPanel dark caption={moment.caption} rows={moment.rows} />
      </div>
    </Band>
  );
}

// ── 4. Steps and guides ─────────────────────────────────────────────────────────────────────────

function Steps({ feature }: { feature: IFeature }): ReactElement {
  return (
    <Band tone="paper" labelledBy="get-going">
      <SectionHeading
        eyebrow="Getting going"
        title={feature.stepsTitle}
        lead="Three steps, all in the browser. Each one has a guide if you would like to follow along."
        id="get-going"
      />
      <StepTimeline steps={feature.steps.map((text) => ({ text }))} className="mt-14" />
      <div className="mt-14 flex flex-col gap-4 border-t border-ink/10 pt-8 lg:flex-row lg:items-center lg:gap-10">
        <p className="flex-none font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-gray-500 uppercase">
          Step-by-step guides
        </p>
        <ul className="flex flex-wrap gap-2.5">
          {feature.guides.map((guide) => (
            <li key={guide.href}>
              <SiteLink
                href={guide.href}
                className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-white px-4 py-2.5 text-[0.9375rem] font-semibold text-ink transition-colors hover:border-ink/40 focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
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

// ── 5. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions({ feature }: { feature: IFeature }): ReactElement {
  return (
    <Band tone="white" labelledBy="feature-faq">
      <FaqSplit
        id="feature-faq"
        eyebrow="Questions"
        title="Before you switch it on"
        lead={`What people ask about ${feature.name} most often. The guide covers the rest.`}
        items={feature.faq}
      >
        <ArrowLink href={feature.guide}>Read the full guide</ArrowLink>
      </FaqSplit>
    </Band>
  );
}

// ── 6. Pairs well with ──────────────────────────────────────────────────────────────────────────

function PairsWith({ feature }: { feature: IFeature }): ReactElement {
  const partners = feature.worksWith.map((slug) => featureBySlug(slug)).filter((item): item is IFeature => !!item);
  return (
    <Band tone="paper" labelledBy="works-with">
      <SectionHeading align="left" eyebrow="Pairs well with" title="Two parts it works best with" id="works-with" />
      <div className="mt-10 grid gap-4 md:grid-cols-2">
        {partners.map((partner) => (
          <LinkCard
            key={partner.slug}
            href={`/features/${partner.slug}`}
            title={partner.cardTitle}
            titleClassName="text-[1.3rem] leading-snug"
            before={<Eyebrow className="mb-3">{partner.name}</Eyebrow>}
            className="p-7"
          >
            <p className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">{partner.cardText}</p>
          </LinkCard>
        ))}
      </div>
      <p className="mt-10 flex flex-wrap gap-x-8 gap-y-3">
        <ArrowLink href="/features">All features</ArrowLink>
        <ArrowLink href="/compare">How {PRODUCT_NAME} compares</ArrowLink>
      </p>
    </Band>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

function Feature({ feature }: { feature: IFeature }): ReactElement {
  usePageMeta({
    title: feature.name,
    description: feature.description,
    path: `/features/${feature.slug}`
  });
  return (
    <>
      <Hero feature={feature} />
      <Bento feature={feature} />
      <Moment feature={feature} />
      <Steps feature={feature} />
      <Questions feature={feature} />
      <PairsWith feature={feature} />
    </>
  );
}

export default function FeaturePage(): ReactElement {
  const { slug } = useParams();
  const feature = featureBySlug(slug);
  return feature ? <Feature key={feature.slug} feature={feature} /> : <NotFoundPage />;
}
