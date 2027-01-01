/**
 * Features index `/features` (plan 12, 3.15): a map of the product rather than a grid of cards. The words are
 * in content/features/index.ts (FEATURES_INDEX) and each feature's own file.
 *
 * Layout, top to bottom:
 * 1. Hero on the dotted board: the kicker and the H1 with its serif accent at the left, the lead and the
 *    buttons beside it; under them the map: three columns joined by arrows (your data, then the tools you ask
 *    and work with, then what goes out to people), with an ink bar under all three for the row and column rules
 *    that apply at every step. Every feature on the map links to its page. On phones the columns stack and the
 *    arrows turn downwards.
 * 2. White: the five parts as a numbered index, one row each (number, name and promise, what it does with its
 *    main points, an arrow); the whole row is the link.
 * 3. Ink: what all five share, as big numbers and a check list.
 * 4. Paper: where to go next (a live board, the comparisons, pricing), as three small link cards.
 * The footer then carries the closing call to action.
 */
import { ArrowDown, ArrowRight } from 'lucide-react';
import { ReactElement } from 'react';
import { Link } from 'react-router-dom';
import { Band, StatRow } from '../components/brand';
import { SiteIcon } from '../components/icons';
import {
  ArrowLink,
  CheckList,
  Container,
  Eyebrow,
  IconTile,
  LinkCard,
  PageTitle,
  SectionHeading,
  SiteLink,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import { DATABASES } from '../content/facts';
import { FEATURES, FEATURES_INDEX, featureBySlug, FeatureSlug, IFeature } from '../content/features';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

const { map: MAP } = FEATURES_INDEX;

/** A feature by slug (the map names them; they always exist). */
function feature(slug: FeatureSlug): IFeature {
  return featureBySlug(slug) as IFeature;
}

// ── 1. Hero and the map ─────────────────────────────────────────────────────────────────────────

/** The column label on the map: a mono step number and name. */
function StepLabel({ index, children }: { index: number; children: string }): ReactElement {
  return (
    <p className="mb-3 font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-gray-500 uppercase">
      <span className="text-saffron-ink">0{index}</span> {children}
    </p>
  );
}

/** A feature on the map: icon, name and promise; the whole tile is the link to its page. */
function MapFeature({ item }: { item: IFeature }): ReactElement {
  return (
    <div className="group relative flex min-w-0 gap-4 rounded-xl border border-ink/10 bg-white p-4 shadow-xs transition-[box-shadow,transform] focus-within:shadow-md hover:shadow-md motion-safe:hover:-translate-y-0.5">
      <IconTile icon={item.icon} size="sm" />
      <div className="min-w-0">
        <h3 className="font-brand text-[1.02rem] font-semibold text-ink">
          <Link
            to={`/features/${item.slug}`}
            className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink"
          >
            {item.name}
          </Link>
        </h3>
        <p className="mt-0.5 text-sm leading-snug text-gray-600">{item.cardTitle}</p>
      </div>
    </div>
  );
}

/** The arrow between two map columns: right on wide screens, down on phones. */
function MapArrow(): ReactElement {
  return (
    <div aria-hidden="true" className="grid place-items-center text-gray-400 lg:pt-8">
      <ArrowDown className="h-5 w-5 lg:hidden" />
      <ArrowRight className="hidden h-5 w-5 lg:block" />
    </div>
  );
}

function ProductMap(): ReactElement {
  const headline = DATABASES.filter((source) => source.headline);
  const rules = feature('row-level-security');
  return (
    <div role="group" aria-label={MAP.label} className="mt-14 sm:mt-16">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,0.95fr)_2.5rem_minmax(0,1.15fr)_2.5rem_minmax(0,1fr)] lg:gap-2">
        {/* 01: the data */}
        <div className="min-w-0">
          <StepLabel index={1}>{MAP.data.step}</StepLabel>
          <div className="rounded-xl border border-ink/10 bg-white p-5 shadow-xs">
            <p className="font-brand text-[1.02rem] font-semibold text-ink">{MAP.data.title}</p>
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {headline.map((source) => (
                <li
                  key={source.name}
                  className="inline-flex items-center gap-1 rounded-full bg-paper px-2.5 py-1 text-xs font-medium text-gray-700"
                >
                  <SiteIcon name="database" className="h-3 w-3 text-gray-500" />
                  {source.name}
                </li>
              ))}
              <li className="rounded-full bg-paper px-2.5 py-1 text-xs font-medium text-gray-700">
                +{DATABASES.length - headline.length} more
              </li>
            </ul>
            <p className="mt-4 border-t border-ink/10 pt-3 text-xs leading-relaxed text-gray-600">
              <span className="font-semibold text-ink">Files: </span>
              {MAP.data.files}
            </p>
            <ArrowLink href={MAP.data.link.href} className="mt-4">
              {MAP.data.link.label}
            </ArrowLink>
          </div>
        </div>
        <MapArrow />

        {/* 02: ask and work */}
        <div className="min-w-0">
          <StepLabel index={2}>{MAP.work.step}</StepLabel>
          <div className="grid gap-3">
            <MapFeature item={feature('insight-ai')} />
            <MapFeature item={feature('mcp')} />
            <MapFeature item={feature('sql-and-python')} />
          </div>
        </div>
        <MapArrow />

        {/* 03: what goes out */}
        <div className="min-w-0">
          <StepLabel index={3}>{MAP.out.step}</StepLabel>
          <div className="grid gap-3">
            <div className="group relative flex min-w-0 gap-4 rounded-xl border border-ink/10 bg-white p-4 shadow-xs transition-[box-shadow,transform] focus-within:shadow-md hover:shadow-md motion-safe:hover:-translate-y-0.5">
              <IconTile icon="layout-dashboard" size="sm" />
              <div className="min-w-0">
                <h3 className="font-brand text-[1.02rem] font-semibold text-ink">
                  <SiteLink
                    href={MAP.out.dashboards.href}
                    className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink"
                  >
                    {MAP.out.dashboards.name}
                  </SiteLink>
                </h3>
                <p className="mt-0.5 text-sm leading-snug text-gray-600">{MAP.out.dashboards.title}</p>
                <p className="mt-2 text-xs leading-relaxed text-gray-500">{MAP.out.dashboards.text}</p>
              </div>
            </div>
            <MapFeature item={feature('alerts-and-reports')} />
          </div>
        </div>
      </div>

      {/* 04: the rules under all of it */}
      <div className="mt-6">
        <StepLabel index={4}>{MAP.rules.step}</StepLabel>
        <div className="group relative flex min-w-0 flex-col gap-4 rounded-xl bg-ink p-5 text-white sm:flex-row sm:items-center sm:gap-5 sm:p-6">
          <IconTile icon={rules.icon} dark />
          <div className="min-w-0 flex-1">
            <h3 className="font-brand text-[1.15rem] font-semibold">
              <Link
                to={`/features/${rules.slug}`}
                className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-saffron"
              >
                {rules.name}
              </Link>
            </h3>
            <p className="mt-1 text-[0.95rem] leading-snug text-white/70">{rules.cardText}</p>
          </div>
          <ArrowRight
            aria-hidden="true"
            className="hidden h-5 w-5 flex-none text-saffron transition-transform motion-safe:group-hover:translate-x-0.5 sm:block"
          />
        </div>
      </div>
    </div>
  );
}

function Hero(): ReactElement {
  return (
    <section aria-label="Introduction" className="dot-grid bg-paper pt-12 pb-20 sm:pt-16 sm:pb-28">
      <Container>
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>{FEATURES_INDEX.eyebrow}</Eyebrow>
            <PageTitle className="mt-5" accent={FEATURES_INDEX.accent}>
              {FEATURES_INDEX.title}
            </PageTitle>
          </div>
          <div className="min-w-0 lg:pb-2">
            <p className="text-[1.125rem] leading-relaxed text-pretty text-gray-700">{FEATURES_INDEX.lead}</p>
            <div className="mt-7 flex flex-wrap items-center gap-x-7 gap-y-4">
              <StartFreeButton size="lg" />
              <ArrowLink href="/examples">Open a live board</ArrowLink>
            </div>
            <TrialNote className="mt-4" />
          </div>
        </div>
        <ProductMap />
      </Container>
    </section>
  );
}

// ── 2. The five parts, as an index ──────────────────────────────────────────────────────────────

function PartsIndex(): ReactElement {
  const { list } = FEATURES_INDEX;
  return (
    <Band tone="white" labelledBy="parts">
      <SectionHeading eyebrow={list.eyebrow} title={list.title} lead={list.lead} id="parts" />
      <ol className="mt-14 border-t border-ink/15">
        {FEATURES.map((item, index) => (
          <li
            key={item.slug}
            className="group relative grid gap-4 border-b border-ink/15 py-8 transition-colors hover:bg-paper sm:grid-cols-[4.5rem_minmax(0,1fr)] lg:grid-cols-[5.5rem_minmax(0,1fr)_minmax(0,1.15fr)_3rem] lg:items-start lg:gap-8 lg:px-4"
          >
            <span
              aria-hidden="true"
              className="font-brand text-[2.6rem] leading-none font-bold text-ink/20 tabular-nums transition-colors group-hover:text-saffron"
            >
              {String(index + 1).padStart(2, '0')}
            </span>
            <div className="min-w-0">
              <Eyebrow>{item.name}</Eyebrow>
              <h3 className="mt-3 font-brand text-[1.45rem] leading-snug font-semibold text-ink">
                <Link
                  to={`/features/${item.slug}`}
                  className="outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ink"
                >
                  {item.cardTitle}
                </Link>
              </h3>
            </div>
            <div className="min-w-0 sm:col-start-2 lg:col-start-auto">
              <p className="text-[1rem] leading-relaxed text-gray-600">{item.cardText}</p>
              <ul className="mt-4 flex flex-wrap gap-1.5" aria-label={`${item.name}: main points`}>
                {item.whatYouGet.slice(0, 4).map((point) => (
                  <li
                    key={point.title}
                    className="rounded-full border border-ink/10 bg-white px-3 py-1 text-xs font-medium text-gray-700"
                  >
                    {point.title}
                  </li>
                ))}
              </ul>
            </div>
            <span
              aria-hidden="true"
              className="hidden h-11 w-11 place-items-center rounded-full border border-ink/15 text-ink transition-colors group-hover:border-ink group-hover:bg-ink group-hover:text-white lg:grid"
            >
              <ArrowRight className="h-4 w-4" />
            </span>
          </li>
        ))}
      </ol>
    </Band>
  );
}

// ── 3. What they share ──────────────────────────────────────────────────────────────────────────

function Shared(): ReactElement {
  const { shared } = FEATURES_INDEX;
  return (
    <Band tone="ink" labelledBy="shared" className="dot-grid-dark">
      <SectionHeading dark eyebrow={shared.eyebrow} title={shared.title} lead={shared.lead} id="shared" />
      <StatRow tone="dark" items={shared.stats} className="mt-14" />
      <CheckList tone="dark" columns={2} items={shared.points} className="mt-14 border-t border-white/10 pt-10" />
    </Band>
  );
}

// ── 4. Where to next ────────────────────────────────────────────────────────────────────────────

function Next(): ReactElement {
  const { next } = FEATURES_INDEX;
  return (
    <Band tone="paper" labelledBy="next">
      <SectionHeading align="left" eyebrow={next.eyebrow} title={next.title} id="next" />
      <div className="mt-10 grid gap-4 md:grid-cols-3">
        {next.links.map((link) => (
          <LinkCard key={link.href} href={link.href} title={link.label} titleClassName="text-[1.2rem]">
            <p className="mt-2 text-[0.95rem] leading-relaxed text-gray-600">{link.text}</p>
          </LinkCard>
        ))}
      </div>
    </Band>
  );
}

export default function FeaturesPage(): ReactElement {
  usePageMeta(PAGES.features);
  return (
    <>
      <Hero />
      <PartsIndex />
      <Shared />
      <Next />
    </>
  );
}
