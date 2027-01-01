/**
 * A video `/videos/<slug>` (plan 12, 3.24):
 *
 * 1. The screen (paper): the breadcrumb, the H1, the description with the length and topics, and the player
 *    with its chapters beside it.
 * 2. What the video shows (white): the steps in order, as numbered ink circles, beside the written guides that
 *    cover the same task ("Read along").
 * 3. More videos (paper): the other recorded videos, when there are any.
 *
 * A video that isn't recorded yet (or doesn't exist) shows the site's Not found page.
 */
import { ArrowUpRight, Play } from 'lucide-react';
import { ReactElement } from 'react';
import { useParams } from 'react-router-dom';
import { Band } from '../components/brand';
import { ArrowLink, Container, Eyebrow, SectionHeading, SiteLink } from '../components/primitives';
import { VideoPlayer } from '../components/video-player';
import { IVideo, PUBLISHED_VIDEOS } from '../content/videos';
import { usePageMeta } from '../use-page-meta';
import NotFoundPage from './not-found-page';

function Video({ video }: { video: IVideo }): ReactElement {
  usePageMeta({ title: video.title, description: video.description, path: `/videos/${video.slug}` });
  const others = PUBLISHED_VIDEOS.filter((item) => item.slug !== video.slug).slice(0, 3);

  return (
    <>
      {/* 1. the screen */}
      <section aria-labelledby="video-title" className="dot-grid bg-paper pt-12 pb-16 sm:pt-16 sm:pb-20">
        <Container>
          <Eyebrow>
            <SiteLink href="/videos" className="hover:underline">
              Videos
            </SiteLink>
          </Eyebrow>
          <h1
            id="video-title"
            className="mt-5 max-w-[900px] font-brand text-[2.1rem] leading-[1.06] font-bold tracking-[-0.025em] text-balance text-ink sm:text-[3rem]"
          >
            {video.title}
          </h1>
          <p className="mt-5 max-w-[720px] text-[1.125rem] leading-relaxed text-gray-600">{video.description}</p>
          <p className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 font-mono text-[0.8rem] text-gray-500">
            {video.length ? (
              <span className="inline-flex items-center gap-1.5">
                <Play className="h-3 w-3 text-saffron" aria-hidden="true" />
                {video.length}
              </span>
            ) : null}
            <span>{video.tags.join(' · ')}</span>
          </p>
          <div className="mt-10">
            <VideoPlayer video={video} chapters={video.chapters} />
          </div>
        </Container>
      </section>

      {/* 2. what it shows, and the guides */}
      <Band tone="white" labelledBy="video-shows">
        <div className="grid gap-14 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <div className="min-w-0">
            <SectionHeading id="video-shows" eyebrow="Step by step" title="What the video shows" align="left" />
            <ol className="mt-8 space-y-4">
              {video.shows.map((step, index) => (
                <li key={step} className="flex items-start gap-4">
                  <span className="grid h-8 w-8 flex-none place-items-center rounded-full bg-ink font-mono text-[0.8rem] text-white">
                    {index + 1}
                  </span>
                  <span className="pt-1 text-[1rem] text-gray-700">{step}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="min-w-0">
            <h2 className="font-brand text-[1.5rem] font-bold text-ink">Read along</h2>
            <p className="mt-2 text-[0.9375rem] text-gray-600">The written guides for the same task.</p>
            <ul className="mt-6 border-t-2 border-ink">
              {video.docs.map((doc) => (
                <li key={doc.href} className="border-b border-ink/10">
                  <SiteLink
                    href={doc.href}
                    className="group flex items-center justify-between gap-3 py-4 font-brand text-[1.05rem] font-semibold text-ink"
                  >
                    <span className="underline-offset-4 group-hover:underline">{doc.label}</span>
                    <ArrowUpRight className="h-4 w-4 flex-none text-gray-400 group-hover:text-ink" aria-hidden="true" />
                  </SiteLink>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Band>

      {/* 3. more videos */}
      {others.length > 0 ? (
        <Band tone="paper" labelledBy="more-videos">
          <SectionHeading id="more-videos" title="More videos" />
          <ul className="mt-10 grid gap-5 md:grid-cols-3">
            {others.map((item) => (
              <li key={item.slug} className="min-w-0">
                <SiteLink
                  href={`/videos/${item.slug}`}
                  className="group flex h-full flex-col rounded-xl border border-ink/10 bg-white p-6 hover:shadow-md"
                >
                  <span className="font-mono text-[0.75rem] text-gray-500">{item.length}</span>
                  <span className="mt-2 font-brand text-lg font-bold text-ink group-hover:underline">{item.title}</span>
                  <span className="mt-1 line-clamp-2 text-[0.9375rem] text-gray-600">{item.description}</span>
                </SiteLink>
              </li>
            ))}
          </ul>
          <ArrowLink href="/videos" className="mt-8">
            All videos
          </ArrowLink>
        </Band>
      ) : null}
    </>
  );
}

export default function VideoPage(): ReactElement {
  const { slug } = useParams();
  const video = PUBLISHED_VIDEOS.find((item) => item.slug === slug);
  return video ? <Video key={video.slug} video={video} /> : <NotFoundPage />;
}
