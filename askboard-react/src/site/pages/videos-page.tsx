/**
 * Videos `/videos` (plan 12, 3.24):
 *
 * 1. Intro on the dot grid: "One task per video, start to finish", with a dark tile beside it that counts the
 *    recordings made against the ones planned (one dot per video).
 * 2. Watch now (white): only when something is recorded. A search field that filters the cards as you type
 *    (title, description and tags), the count beside it, and the cards three across.
 * 3. The recording list: every video not recorded yet, as a numbered ledger, each with the written guide that
 *    covers the same task, so the page is useful before the first recording is out.
 * 4. Rather read than watch? (the last band): the docs, the live boards and the blog.
 *
 * The bands alternate white and paper whatever is published, and the page never ends on ink (the footer is ink).
 */
import clsx from 'clsx';
import { ArrowUpRight, Play, Search } from 'lucide-react';
import { ReactElement, useId, useMemo, useState } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Band, BandTone, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { PageIntro } from '../components/page-intro';
import { ArrowLink, SectionHeading, SiteLink } from '../components/primitives';
import { PAGES } from '../content/pages';
import { MORE_WAYS } from '../content/resources';
import { isPublished, IVideo, PUBLISHED_VIDEOS, VIDEOS } from '../content/videos';
import { usePageMeta } from '../use-page-meta';

const PLANNED = VIDEOS.filter((video) => !isPublished(video));

function matches(video: IVideo, query: string): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const text = [video.title, video.description, ...video.tags].join(' ').toLowerCase();
  return words.every((word) => text.includes(word));
}

/** The tile beside the headline: how many of the planned recordings are out, one dot per video. */
function RecordingTile(): ReactElement {
  const next = PLANNED[0];
  return (
    <BoardTile tone="dark" caption="The recording list" className="p-7! lg:ml-auto lg:max-w-[440px]">
      <p className="flex items-baseline gap-3">
        <span className="font-brand text-[3.25rem] leading-none font-bold text-white tabular-nums">
          {PUBLISHED_VIDEOS.length}
        </span>
        <span className="text-white/70">of {VIDEOS.length} recordings out</span>
      </p>
      <ul className="mt-5 flex flex-wrap gap-1.5" aria-hidden="true">
        {VIDEOS.map((video) => (
          <li
            key={video.slug}
            className={clsx(
              'h-2.5 w-7 rounded-full',
              isPublished(video) ? 'bg-saffron' : 'border border-white/30 bg-transparent'
            )}
          />
        ))}
      </ul>
      {next ? (
        <p className="mt-6 border-t border-white/15 pt-5 text-[0.9375rem] leading-relaxed text-white/75">
          <span className="block font-mono text-[0.72rem] tracking-[0.14em] text-saffron uppercase">Up next</span>
          <span className="mt-1 block font-brand text-[1.15rem] font-semibold text-white">{next.title}</span>
        </p>
      ) : null}
    </BoardTile>
  );
}

/** One recorded video: the poster with its length, the title and the description; the whole card is the link. */
function VideoCard({ video }: { video: IVideo }): ReactElement {
  return (
    <article className="group relative flex min-w-0 flex-col">
      <div className="dot-grid-dark relative grid aspect-video place-items-center overflow-hidden rounded-xl bg-ink">
        {video.poster ? (
          <img src={video.poster} alt="" className="absolute inset-0 h-full w-full object-cover" />
        ) : null}
        {/* a poster (our thumbnail) carries its own headline and chip, so the play mark moves into the length badge */}
        {video.poster ? null : (
          <span className="relative grid h-12 w-12 place-items-center rounded-full bg-saffron text-ink shadow-lg transition-transform group-hover:scale-105">
            <Play className="h-5 w-5" aria-hidden="true" />
          </span>
        )}
        <span className="absolute right-3 bottom-3 inline-flex items-center gap-1.5 rounded-full bg-ink/85 px-2.5 py-1 font-mono text-xs text-white transition-colors group-hover:bg-ink">
          {video.poster ? <Play className="h-3 w-3 fill-saffron text-saffron" aria-hidden="true" /> : null}
          {video.length}
        </span>
      </div>
      <h3 className="mt-4 font-brand text-[1.1rem] font-bold text-ink">
        <SiteLink
          href={`/videos/${video.slug}`}
          className="underline-offset-4 group-hover:underline after:absolute after:inset-0"
        >
          {video.title}
        </SiteLink>
      </h3>
      <p className="mt-1 line-clamp-2 text-[0.9375rem] text-gray-600">{video.description}</p>
    </article>
  );
}

/** 2. the recorded videos, with the search field. */
function WatchNow(): ReactElement {
  const [query, setQuery] = useState('');
  const searchId = useId();
  const shown = useMemo(() => PUBLISHED_VIDEOS.filter((video) => matches(video, query)), [query]);

  return (
    <Band tone="white" labelledBy="watch-now">
      <SectionHeading id="watch-now" eyebrow="Recorded" title="Watch now" />
      <div className="mt-10 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <label htmlFor={searchId} className="relative block w-full max-w-[420px]">
          <span className="sr-only">Search videos</span>
          <Search
            className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-gray-400"
            aria-hidden="true"
          />
          <input
            id={searchId}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search tasks, topics or tools"
            className="w-full rounded-full border border-ink/15 bg-white py-3 pr-4 pl-10 text-[0.9375rem] text-ink placeholder:text-gray-400 focus:border-ink focus:ring-2 focus:ring-saffron/40 focus:outline-none"
          />
        </label>
        <p className="font-mono text-[0.8rem] text-gray-500" aria-live="polite">
          {shown.length} of {PUBLISHED_VIDEOS.length} videos
        </p>
      </div>
      {shown.length === 0 ? (
        <p className="mt-10 text-center text-gray-600">No videos match &ldquo;{query}&rdquo;.</p>
      ) : (
        <div className="mt-8 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
          {shown.map((video) => (
            <VideoCard key={video.slug} video={video} />
          ))}
        </div>
      )}
    </Band>
  );
}

/** 3. the videos not recorded yet, each with the guide that covers the same task. */
function RecordingList({ tone }: { tone: BandTone }): ReactElement {
  return (
    <Band tone={tone} labelledBy="recording-list">
      <SectionHeading
        id="recording-list"
        eyebrow="Coming up"
        title="What we're recording"
        lead="Each video follows a guide in the docs. The guide is there today; the recording will sit beside it once it's out."
      />
      <ol className="mt-12 border-t-2 border-ink">
        {PLANNED.map((video, index) => (
          <li
            key={video.slug}
            className="grid gap-x-8 gap-y-4 border-b border-ink/10 py-7 md:grid-cols-[3.5rem_minmax(0,1fr)_20rem]"
          >
            <span className="font-mono text-[0.85rem] text-gray-500 tabular-nums">
              {String(index + 1).padStart(2, '0')}
            </span>
            <div className="min-w-0">
              <h3 className="font-brand text-[1.2rem] font-bold text-ink">{video.title}</h3>
              <p className="mt-1.5 max-w-[620px] text-[0.9375rem] leading-relaxed text-gray-600">{video.description}</p>
              <p className="mt-3 flex flex-wrap gap-1.5">
                {video.tags.map((tag) => (
                  <span
                    key={tag}
                    className="rounded-full border border-ink/10 bg-white px-2.5 py-0.5 font-mono text-[0.72rem] text-gray-600"
                  >
                    {tag}
                  </span>
                ))}
              </p>
            </div>
            <div className="min-w-0">
              <span className="inline-flex items-center gap-2 rounded-full bg-saffron-soft px-3 py-1 font-mono text-[0.72rem] tracking-[0.08em] text-saffron-ink uppercase">
                <span className="h-1.5 w-1.5 rounded-full bg-saffron" aria-hidden="true" />
                Not recorded yet
              </span>
              <ul className="mt-3 space-y-1.5">
                {video.docs.map((doc) => (
                  <li key={doc.href}>
                    <ArrowLink href={doc.href} className="text-[0.9375rem]">
                      {doc.label}
                    </ArrowLink>
                  </li>
                ))}
              </ul>
            </div>
          </li>
        ))}
      </ol>
    </Band>
  );
}

/** 4. the rest of the site's learning places, minus this page. */
function RatherRead({ tone }: { tone: BandTone }): ReactElement {
  const ways = MORE_WAYS.filter((way) => way.href !== '/videos');
  return (
    <Band tone={tone} labelledBy="rather-read">
      <SectionHeading id="rather-read" title="Rather read than watch?" />
      <ul className="mt-10 grid gap-5 md:grid-cols-3">
        {ways.map((way) => (
          <li key={way.href} className="min-w-0">
            <SiteLink
              href={way.href}
              className={clsx(
                'group flex h-full items-start gap-4 rounded-xl border border-ink/10 p-6 transition-shadow hover:shadow-md focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
                tone === 'white' ? 'bg-paper' : 'bg-white'
              )}
            >
              <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
                <SiteIcon name={way.icon} className="h-[1.1rem] w-[1.1rem]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-brand text-lg font-bold text-ink">{way.title}</span>
                <span className="mt-1 block text-[0.9375rem] leading-relaxed text-gray-600">{way.text}</span>
              </span>
              <ArrowUpRight className="h-4 w-4 flex-none text-gray-400 group-hover:text-ink" aria-hidden="true" />
            </SiteLink>
          </li>
        ))}
      </ul>
    </Band>
  );
}

export default function VideosPage(): ReactElement {
  usePageMeta(PAGES.videos);
  const published = PUBLISHED_VIDEOS.length > 0;
  // white, paper, white... from the first band after the intro, whatever is shown
  const listTone: BandTone = published ? 'paper' : 'white';
  const lastTone: BandTone = PLANNED.length > 0 ? (published ? 'white' : 'paper') : 'paper';

  return (
    <>
      <PageIntro
        kicker="Videos"
        title="One task per video,"
        accent="start to finish"
        lead={
          <p>
            Short narrated recordings of {PRODUCT_NAME} doing one real task each, from connecting a database to reading
            a board in dollars, then the whole tour in one video and the story of how we built it.
            {published ? null : ' We are recording the first ones now; each already has a written guide.'}
          </p>
        }
        aside={<RecordingTile />}
      />
      {published ? <WatchNow /> : null}
      {PLANNED.length > 0 ? <RecordingList tone={listTone} /> : null}
      <RatherRead tone={lastTone} />
    </>
  );
}
