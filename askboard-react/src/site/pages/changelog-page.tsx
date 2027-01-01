/**
 * Changelog `/changelog`: every release of the product, newest first, each change tagged New, Improved or Fixed.
 * The words and the releases are in content/changelog.ts.
 *
 * Layout, top to bottom:
 * 1. Intro on the dot grid: the H1 with its serif accent, the lead and a link to the product updates sign-up;
 *    beside it, the latest release pinned as a tile (its date, title, counts by tag and a link down to it).
 * 2. White: the releases. A toolbar on top filters the changes by tag (All, New, Improved, Fixed) and says how
 *    many are showing. Below it, on wide screens, a sticky rail at the left lists every release under its date
 *    (the one being read is marked as you scroll); on phones the same list folds into a "Jump to a release" box.
 *    The releases read down the right along a vertical rule: a saffron pin and the date for each day, then each
 *    release with its title, summary and changes (tag, area, text), and a link to itself.
 * 3. Paper: where to hear about the next release (the newsletter on the resources page), the docs and status.
 *    Paper, not ink, because the footer's own call to action follows on ink.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { ChevronRight, Link2 } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { postDate } from '../blog/posts';
import { Band, BoardTile } from '../components/brand';
import { PageIntro } from '../components/page-intro';
import { Accent, ArrowLink, ButtonLink, Eyebrow } from '../components/primitives';
import { ChangeTag, CLOSING, HERO, IRelease, releaseDays, RELEASES, TAGS, tagCounts } from '../content/changelog';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

type Filter = ChangeTag | 'all';

const ALL_CHANGES = RELEASES.flatMap((release) => release.changes);
const DAYS = releaseDays();

/** The look of each tag: ink for new, saffron for improved, an outline for fixed. Never green. */
const TAG_LOOK: Record<ChangeTag, string> = {
  new: 'bg-ink text-white',
  improved: 'bg-saffron-soft text-saffron-ink ring-1 ring-saffron/50 ring-inset',
  fixed: 'bg-white text-ink ring-1 ring-ink/25 ring-inset'
};

function TagChip({ tag, className }: { tag: ChangeTag; className?: string }): ReactElement {
  const label = TAGS.find((entry) => entry.key === tag)?.label ?? tag;
  return (
    <span
      className={clsx(
        'inline-flex h-6 w-fit flex-none items-center rounded-full px-2.5 font-mono text-[0.66rem] font-semibold tracking-[0.12em] uppercase',
        TAG_LOOK[tag],
        className
      )}
    >
      {label}
    </span>
  );
}

// ── 1. Intro ────────────────────────────────────────────────────────────────────────────────────

function LatestTile(): ReactElement {
  const latest = RELEASES[0];
  const counts = tagCounts(latest.changes);
  return (
    <BoardTile caption={HERO.latestCaption} className="p-6! shadow-md! sm:p-7! lg:ml-auto lg:max-w-[440px]">
      <p className="font-mono text-[0.75rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">
        <time dateTime={latest.date}>{postDate(latest.date)}</time>
      </p>
      <p className="mt-2 font-brand text-[1.55rem] leading-tight font-bold text-ink">{latest.title}</p>
      <p className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">{latest.summary}</p>
      <ul className="mt-5 flex flex-wrap gap-2" aria-label="Changes in this release">
        {TAGS.filter((tag) => counts[tag.key] > 0).map((tag) => (
          <li key={tag.key} className="inline-flex items-center gap-2 text-sm text-gray-600">
            <TagChip tag={tag.key} />
            <span>{counts[tag.key]}</span>
          </li>
        ))}
      </ul>
      <ArrowLink href={`#${latest.id}`} className="mt-6">
        Read the notes
      </ArrowLink>
    </BoardTile>
  );
}

// ── 2. The releases ─────────────────────────────────────────────────────────────────────────────

/** The id of the release nearest the top of the screen, for the rail's marker. Does nothing without IntersectionObserver. */
function useCurrentRelease(): string {
  const [current, setCurrent] = useState(RELEASES[0].id);
  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return undefined;
    const seen = new Map<string, boolean>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) seen.set(entry.target.id, entry.isIntersecting);
        // the first release, in page order, that is inside the band near the top of the screen
        const first = RELEASES.find((release) => seen.get(release.id));
        if (first) setCurrent(first.id);
      },
      { rootMargin: '-110px 0px -55% 0px' }
    );
    for (const release of RELEASES) {
      const element = document.getElementById(release.id);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, []);
  return current;
}

/** The tag filter, as a row of pills with a count in each; the chosen one is pressed. */
function FilterBar({ filter, onChange }: { filter: Filter; onChange: (next: Filter) => void }): ReactElement {
  const counts = tagCounts(ALL_CHANGES);
  const options: { key: Filter; label: string; count: number }[] = [
    { key: 'all', label: 'All', count: ALL_CHANGES.length },
    ...TAGS.map((tag) => ({ key: tag.key, label: tag.label, count: counts[tag.key] }))
  ];
  const showing = filter === 'all' ? ALL_CHANGES.length : counts[filter];
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4 border-b border-ink/10 pb-6">
      <div role="group" aria-label="Show changes" className="inline-flex max-w-full flex-wrap gap-1 rounded-3xl bg-paper-deep p-1">
        {options.map((option) => {
          const pressed = option.key === filter;
          return (
            <button
              key={option.key}
              type="button"
              aria-pressed={pressed}
              onClick={() => onChange(option.key)}
              className={clsx(
                'inline-flex min-h-9 items-center gap-2 rounded-full px-3.5 text-sm font-semibold transition-colors sm:px-4',
                'focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none',
                pressed ? 'bg-ink text-white' : 'text-gray-600 hover:text-ink'
              )}
            >
              {option.label}
              <span className={clsx('hidden font-mono text-xs sm:inline', pressed ? 'text-white/70' : 'text-gray-400')}>
                {option.count}
              </span>
            </button>
          );
        })}
      </div>
      <p className="text-sm text-gray-600" aria-live="polite">
        Showing {showing} of {ALL_CHANGES.length} changes in {RELEASES.length} releases
      </p>
    </div>
  );
}

/** The list of releases under their dates: the rail on wide screens, inside the fold-out box on phones. */
function ReleaseList({ current }: { current?: string }): ReactElement {
  return (
    <ol className="space-y-5">
      {DAYS.map((day) => (
        <li key={day.date}>
          <p className="font-mono text-[0.68rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
            {postDate(day.date)}
          </p>
          <ul className="mt-2 space-y-0.5 border-l border-ink/10">
            {day.releases.map((release) => {
              const active = release.id === current;
              return (
                <li key={release.id}>
                  <a
                    href={`#${release.id}`}
                    aria-current={active ? 'location' : undefined}
                    className={clsx(
                      '-ml-px block border-l-2 py-1.5 pl-3 text-sm leading-snug transition-colors',
                      'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
                      active
                        ? 'border-saffron font-semibold text-ink'
                        : 'border-transparent text-gray-600 hover:border-saffron hover:text-ink'
                    )}
                  >
                    {release.title}
                  </a>
                </li>
              );
            })}
          </ul>
        </li>
      ))}
    </ol>
  );
}

function Release({ release, filter }: { release: IRelease; filter: Filter }): ReactElement {
  const changes = filter === 'all' ? release.changes : release.changes.filter((change) => change.tag === filter);
  const tagWord = TAGS.find((tag) => tag.key === filter)?.plural;
  return (
    <article
      id={release.id}
      aria-labelledby={`${release.id}-title`}
      className="group/release scroll-mt-28 border-t border-ink/10 pt-7 first-of-type:border-t-0 first-of-type:pt-0"
    >
      <div className="flex items-start justify-between gap-4">
        <h3
          id={`${release.id}-title`}
          className="min-w-0 font-brand text-[1.45rem] leading-tight font-bold tracking-[-0.01em] text-ink sm:text-[1.7rem]"
        >
          {release.title}
        </h3>
        <a
          href={`#${release.id}`}
          className="mt-1 grid h-8 w-8 flex-none place-items-center rounded-full text-gray-400 transition-colors hover:bg-paper hover:text-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
        >
          <Link2 className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only">Link to {release.title}</span>
        </a>
      </div>
      <p className="mt-2 max-w-[680px] text-[1.02rem] leading-relaxed text-gray-600">{release.summary}</p>
      {changes.length > 0 ? (
        <ul className="mt-5 divide-y divide-ink/[0.07]">
          {changes.map((change) => (
            <li
              key={change.text}
              className="py-3.5 sm:grid sm:grid-cols-[6.25rem_minmax(0,1fr)] sm:items-baseline sm:gap-x-5"
            >
              {/* the tag in its own column on wider screens; on phones it runs in front of the text */}
              <span className="hidden sm:block">
                <TagChip tag={change.tag} className="-translate-y-px" />
              </span>
              <p className="min-w-0 text-[0.98rem] leading-relaxed text-gray-700">
                <span className="mr-2 align-middle sm:hidden">
                  <TagChip tag={change.tag} className="-translate-y-px" />
                </span>
                <span className="font-semibold text-ink">{change.area}.</span> {change.text}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-5 rounded-lg bg-paper px-4 py-3 text-sm text-gray-500">
          Nothing {tagWord} in this release.
        </p>
      )}
    </article>
  );
}

function Releases(): ReactElement {
  const [filter, setFilter] = useState<Filter>('all');
  const current = useCurrentRelease();

  return (
    <Band tone="white" label="Releases" className="pt-14! sm:pt-20!">
      <FilterBar filter={filter} onChange={setFilter} />
      <div className="mt-10 grid gap-10 lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-16">
        {/* the rail: wide screens */}
        <aside className="hidden min-w-0 lg:block">
          <nav aria-label="Releases" className="sticky top-28 max-h-[calc(100dvh-8rem)] overflow-y-auto pr-2 pb-6">
            <Eyebrow>Releases</Eyebrow>
            <div className="mt-5">
              <ReleaseList current={current} />
            </div>
          </nav>
        </aside>

        <div className="min-w-0">
          {/* the same list, folded, on phones and tablets */}
          <details className="group mb-10 rounded-xl border border-ink/10 bg-paper lg:hidden">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-5 py-4 text-sm font-semibold text-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none [&::-webkit-details-marker]:hidden">
              Jump to a release
              <ChevronRight className="h-4 w-4 transition-transform group-open:rotate-90" aria-hidden="true" />
            </summary>
            <nav aria-label="Releases" className="border-t border-ink/10 px-5 py-5">
              <ReleaseList />
            </nav>
          </details>

          {/* the timeline: a rule down the left, a pin and the date for each day */}
          <div className="relative">
            <span aria-hidden="true" className="absolute top-3 bottom-0 left-[5px] w-px bg-ink/15" />
            {DAYS.map((day) => (
              <section
                key={day.date}
                aria-labelledby={`day-${day.date}`}
                className="relative pb-16 pl-8 last:pb-0 sm:pl-12"
              >
                <span
                  aria-hidden="true"
                  className="absolute top-[0.3rem] left-0 h-[11px] w-[11px] rounded-full bg-saffron ring-4 ring-white"
                />
                <h2
                  id={`day-${day.date}`}
                  className="flex flex-wrap items-baseline gap-x-3 gap-y-1 font-mono text-[0.78rem] font-semibold tracking-[0.14em] text-ink uppercase"
                >
                  <time dateTime={day.date}>{postDate(day.date)}</time>
                  <span className="font-normal tracking-normal text-gray-500 normal-case">
                    {day.releases.length === 1 ? '1 release' : `${day.releases.length} releases`}
                  </span>
                </h2>
                <div className="mt-6 space-y-9">
                  {day.releases.map((release) => (
                    <Release key={release.id} release={release} filter={filter} />
                  ))}
                </div>
              </section>
            ))}
          </div>
        </div>
      </div>
    </Band>
  );
}

// ── 3. Hear about the next one ──────────────────────────────────────────────────────────────────

function Closing(): ReactElement {
  return (
    <Band tone="paper" labelledBy="changelog-subscribe">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
        <div className="min-w-0">
          <Eyebrow>{CLOSING.kicker}</Eyebrow>
          <h2
            id="changelog-subscribe"
            className="mt-4 font-brand text-[2rem] leading-[1.06] font-bold tracking-[-0.02em] text-balance text-ink sm:text-[2.75rem]"
          >
            {CLOSING.title} <Accent>{CLOSING.accent}</Accent>
          </h2>
          <p className="mt-4 max-w-[540px] text-[1.0625rem] leading-relaxed text-gray-600">{CLOSING.line}</p>
        </div>
        <div className="flex min-w-0 flex-col items-start gap-6 lg:items-end">
          <ButtonLink href="/resources#newsletter" variant="ink" size="lg" icon="mail" className="max-w-full">
            {CLOSING.button}
          </ButtonLink>
          <div className="flex flex-wrap gap-x-8 gap-y-3">
            <ArrowLink href="/docs">
              {CLOSING.docs}
            </ArrowLink>
            <ArrowLink href="/status">
              {CLOSING.status}
            </ArrowLink>
          </div>
        </div>
      </div>
    </Band>
  );
}

export default function ChangelogPage(): ReactElement {
  usePageMeta(PAGES.changelog);
  return (
    <>
      <PageIntro
        kicker={HERO.kicker}
        title={HERO.title}
        accent={HERO.accent}
        lead={<p>{HERO.lead}</p>}
        actions={<ArrowLink href="#changelog-subscribe">{HERO.subscribe}</ArrowLink>}
        aside={<LatestTile />}
      />
      <Releases />
      <Closing />
    </>
  );
}
