/**
 * Integrations index `/integrations`: every source the product reads from, every channel it sends to, and the AI
 * clients that work in it. The words are in content/integrations/index.ts (INTEGRATIONS_INDEX) and each
 * integration's own entry.
 *
 * Layout, top to bottom:
 * 1. Hero on the dotted board: the kicker, the H1 with its serif accent and the lead at the left; at the right a
 *    pinned tile listing the six groups with their counts, each a jump link to its section.
 * 2. White: the directory. The heading with a filter box beside it ("Try Postgres, xlsx or Slack"), a live
 *    count, then one row per group: its number, name, line and the ways its data gets in at the left, its
 *    integrations as link tiles at the right. The filter matches names, kinds, summaries and other names (file
 *    extensions, products); groups with no match are hidden, and an empty result points to the contact page.
 * 3. Ink: the three ways data gets in (live, synced, uploaded), each with the integrations that use it.
 * 4. Paper: safe by default, four facts and a link to the security page.
 * 5. White: the questions, with "Don't see yours?" and the contact link under the heading.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { ArrowDownRight, Search } from 'lucide-react';
import { ChangeEvent, ReactElement, useId, useMemo, useState } from 'react';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { INTEGRATION_FOCUS, INTEGRATION_LINK, IntegrationTile } from '../components/integration-tile';
import { FaqSplit } from '../components/page-blocks';
import {
  Accent,
  ArrowLink,
  Container,
  Eyebrow,
  IconTile,
  PageTitle,
  SectionHeading,
  SiteLink,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import {
  DATA_MODES,
  IIntegration,
  INTEGRATION_GROUPS,
  INTEGRATIONS,
  INTEGRATIONS_INDEX,
  integrationsByMode,
  integrationsIn
} from '../content/integrations';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

const { hero: HERO, directory: DIRECTORY, modes: MODES, safety: SAFETY } = INTEGRATIONS_INDEX;

/** The anchor of a group's section in the directory. */
function groupAnchor(key: string): string {
  return `group-${key}`;
}

/** Everything the filter looks through, lower-cased once. */
function haystack(item: IIntegration): string {
  return [item.name, item.short, item.kind, item.summary, ...(item.keywords ?? []), ...(item.covers ?? [])]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
}

const SEARCH_TEXT = new Map(INTEGRATIONS.map((item) => [item.slug, haystack(item)]));

/** Every word of the query must appear somewhere in the integration's text. */
function matches(item: IIntegration, query: string): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const text = SEARCH_TEXT.get(item.slug) ?? '';
  return words.every((word) => text.includes(word));
}

// ── 1. Hero ─────────────────────────────────────────────────────────────────────────────────────

/** The pinned tile: the six groups and their counts, each a jump link into the directory. */
function GroupBoard(): ReactElement {
  return (
    <BoardTile caption={HERO.boardCaption} className="p-5! sm:p-6! lg:ml-auto lg:w-full lg:max-w-[440px]">
      <nav aria-label="Integration groups">
        <ul className="divide-y divide-ink/10">
          {INTEGRATION_GROUPS.map((group) => {
            const count = integrationsIn(group.key).length;
            return (
              <li key={group.key}>
                <a
                  href={`#${groupAnchor(group.key)}`}
                  className={clsx(
                    'group flex items-center gap-3.5 rounded-lg px-1.5 py-3 transition-colors hover:bg-paper',
                    INTEGRATION_FOCUS
                  )}
                >
                  <IconTile icon={group.icon} size="sm" />
                  <span className="min-w-0 flex-1 font-brand text-[1.02rem] font-semibold text-ink">{group.label}</span>
                  <span className="font-brand text-[1.5rem] leading-none font-bold text-ink tabular-nums">{count}</span>
                  <ArrowDownRight
                    className="h-4 w-4 flex-none text-gray-400 transition-colors group-hover:text-ink"
                    aria-hidden="true"
                  />
                </a>
              </li>
            );
          })}
        </ul>
      </nav>
    </BoardTile>
  );
}

function Hero(): ReactElement {
  return (
    <section aria-label="Introduction" className="dot-grid bg-paper pt-12 pb-20 sm:pt-16 sm:pb-24">
      <Container>
        <div className="grid gap-12 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-center lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>{HERO.kicker}</Eyebrow>
            <PageTitle className="mt-5" accent={HERO.accent}>
              {HERO.title}
            </PageTitle>
            <p className="mt-6 max-w-[620px] text-[1.125rem] leading-relaxed text-pretty text-gray-700">{HERO.lead}</p>
            <div className="mt-8 flex flex-wrap items-center gap-x-7 gap-y-4">
              <StartFreeButton variant="ink" size="lg" />
              <ArrowLink href="/docs/connect-a-database">Connect your first database</ArrowLink>
            </div>
            <TrialNote className="mt-4" />
          </div>
          <div className="min-w-0">
            <GroupBoard />
          </div>
        </div>
      </Container>
    </section>
  );
}

// ── 2. The directory ────────────────────────────────────────────────────────────────────────────

function Directory(): ReactElement {
  const [query, setQuery] = useState('');
  const inputId = useId();
  const trimmed = query.trim();

  const groups = useMemo(
    () =>
      INTEGRATION_GROUPS.map((group, index) => ({
        group,
        number: index + 1,
        items: integrationsIn(group.key).filter((item) => !trimmed || matches(item, trimmed))
      })).filter((entry) => entry.items.length > 0),
    [trimmed]
  );
  const shown = groups.reduce((total, entry) => total + entry.items.length, 0);

  return (
    <Band tone="white" labelledBy="directory">
      <div className="flex flex-col gap-8 lg:flex-row lg:items-end lg:justify-between lg:gap-16">
        <SectionHeading
          align="left"
          id="directory"
          eyebrow={DIRECTORY.eyebrow}
          title={DIRECTORY.title}
          lead={DIRECTORY.lead}
        />
        <div className="w-full min-w-0 lg:max-w-[380px]">
          <label
            htmlFor={inputId}
            className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-gray-600 uppercase"
          >
            {DIRECTORY.searchLabel}
          </label>
          <div className="relative mt-2">
            <Search
              className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden="true"
            />
            <input
              id={inputId}
              type="search"
              value={query}
              onChange={(event: ChangeEvent<HTMLInputElement>) => setQuery(event.target.value)}
              placeholder={DIRECTORY.searchPlaceholder}
              autoComplete="off"
              className="w-full rounded-full border border-ink/15 bg-paper py-3 pr-4 pl-11 text-[1rem] text-ink placeholder:text-gray-500 focus-visible:border-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
            />
          </div>
          <p className="mt-2 text-sm text-gray-500" aria-live="polite">
            {trimmed ? `${shown} of ${INTEGRATIONS.length} match` : `${INTEGRATIONS.length} integrations`}
          </p>
        </div>
      </div>

      {groups.length > 0 ? (
        <div className="mt-12 border-t-2 border-ink">
          {groups.map(({ group, number, items }) => {
            // Mode chips describe the whole group, so they show only when every member has a data
            // mode (the AI and delivery groups mostly carry no data in, so a lone chip would mislead).
            const members = integrationsIn(group.key);
            const modes = members.every((item) => item.current.mode)
              ? DATA_MODES.filter((mode) => members.some((item) => item.current.mode === mode.key))
              : [];
            return (
              <section
                key={group.key}
                id={groupAnchor(group.key)}
                aria-labelledby={`${groupAnchor(group.key)}-title`}
                className="grid scroll-mt-24 gap-6 border-b border-ink/10 py-10 lg:grid-cols-[minmax(0,16rem)_minmax(0,1fr)] lg:gap-12"
              >
                <div className="min-w-0">
                  <p className="font-mono text-[0.72rem] font-semibold tracking-[0.16em] text-saffron-ink">
                    {String(number).padStart(2, '0')}
                  </p>
                  <h3
                    id={`${groupAnchor(group.key)}-title`}
                    className="mt-2 font-brand text-[1.45rem] leading-tight font-bold text-ink"
                  >
                    {group.label}
                  </h3>
                  <p className="mt-2 text-[0.95rem] leading-relaxed text-gray-600">{group.line}</p>
                  {modes.length > 0 ? (
                    <ul className="mt-4 flex flex-wrap gap-1.5" aria-label="How data gets in">
                      {modes.map((mode) => (
                        <li
                          key={mode.key}
                          className="inline-flex items-center gap-1.5 rounded-full border border-ink/12 px-2.5 py-1 text-xs font-medium text-gray-700"
                        >
                          <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-saffron" />
                          {mode.label}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
                <ul className="grid min-w-0 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                  {items.map((item) => (
                    <li key={item.slug} className="min-w-0">
                      <IntegrationTile item={item} headingLevel={4} />
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      ) : (
        <div className="mt-12 rounded-xl border border-ink/10 bg-paper p-8 text-center">
          <p className="mx-auto max-w-[520px] text-[1rem] leading-relaxed text-gray-700">{DIRECTORY.empty}</p>
          <div className="mt-5 flex flex-wrap justify-center gap-x-8 gap-y-3">
            <button
              type="button"
              onClick={() => setQuery('')}
              className={clsx('text-sm font-semibold', INTEGRATION_LINK, INTEGRATION_FOCUS)}
            >
              Show them all
            </button>
            <ArrowLink href={INTEGRATIONS_INDEX.missing.link.href}>{INTEGRATIONS_INDEX.missing.link.label}</ArrowLink>
          </div>
        </div>
      )}
    </Band>
  );
}

// ── 3. Three ways in, on ink ────────────────────────────────────────────────────────────────────

function WaysIn(): ReactElement {
  return (
    <Band tone="ink" labelledBy="ways-in" className="dot-grid-dark">
      <SectionHeading
        dark
        id="ways-in"
        eyebrow={MODES.eyebrow}
        title={
          <>
            {MODES.title} <Accent dark>{MODES.accent}</Accent>
          </>
        }
        lead={MODES.lead}
      />
      <ol className="mt-14 grid gap-10 lg:grid-cols-3 lg:gap-8">
        {DATA_MODES.map((mode, index) => (
          <li key={mode.key} className="min-w-0 border-t border-white/20 pt-6">
            <p className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-saffron uppercase">
              {String(index + 1).padStart(2, '0')} · {mode.tag}
            </p>
            <h3 className="mt-3 font-brand text-[1.5rem] font-semibold text-white">{mode.label}</h3>
            <p className="mt-2 text-[0.98rem] leading-relaxed text-white/70">{mode.text}</p>
            <ul className="mt-5 flex flex-wrap gap-x-4 gap-y-2" aria-label={`${mode.label}: integrations`}>
              {integrationsByMode(mode.key).map((item) => (
                <li key={item.slug}>
                  <SiteLink
                    href={`/integrations/${item.slug}`}
                    className="text-sm font-semibold text-white underline decoration-saffron decoration-2 underline-offset-4 hover:decoration-white focus-visible:ring-2 focus-visible:ring-saffron focus-visible:outline-none"
                  >
                    {item.short ?? item.name}
                  </SiteLink>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </Band>
  );
}

// ── 4. Safe by default ──────────────────────────────────────────────────────────────────────────

function Safety(): ReactElement {
  return (
    <Band tone="paper" labelledBy="safety">
      <SectionHeading
        id="safety"
        eyebrow={SAFETY.eyebrow}
        title={
          <>
            {SAFETY.title} <Accent>{SAFETY.accent}</Accent>
          </>
        }
        lead="The same rules hold for every connection, whoever made it."
      />
      <dl className="mt-14 grid gap-x-8 gap-y-10 border-t border-ink/15 pt-10 sm:grid-cols-2 lg:grid-cols-4">
        {SAFETY.items.map((fact) => (
          <div key={fact.title} className="min-w-0">
            <dt className="flex items-center gap-2.5 font-brand text-[1.2rem] font-semibold text-ink">
              <SiteIcon name="check-shield" className="h-5 w-5 flex-none text-saffron-ink" />
              {fact.title}
            </dt>
            <dd className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">{fact.text}</dd>
          </div>
        ))}
      </dl>
      <ArrowLink href="/security" className="mt-12">
        Read how security works
      </ArrowLink>
    </Band>
  );
}

// ── 5. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions(): ReactElement {
  const { missing } = INTEGRATIONS_INDEX;
  return (
    <Band tone="white" labelledBy="integrations-faq">
      <FaqSplit
        id="integrations-faq"
        eyebrow="Questions"
        title="Integration questions, answered"
        items={INTEGRATIONS_INDEX.faq}
      >
        <div className="rounded-xl border border-saffron/50 bg-saffron-soft p-6">
          <p className="font-brand text-[1.2rem] font-semibold text-ink">{missing.title}</p>
          <p className="mt-1.5 text-[0.98rem] leading-relaxed text-gray-700">{missing.text}</p>
          <ArrowLink href={missing.link.href} className="mt-4">
            {missing.link.label}
          </ArrowLink>
        </div>
      </FaqSplit>
    </Band>
  );
}

export default function IntegrationsPage(): ReactElement {
  usePageMeta(PAGES.integrations);
  return (
    <>
      <Hero />
      <Directory />
      <WaysIn />
      <Safety />
      <Questions />
    </>
  );
}
