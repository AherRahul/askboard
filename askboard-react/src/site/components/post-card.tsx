/**
 * How the blog lists its posts (plan 12, 3.23), as an editorial index rather than a grid of cards:
 *
 * - `PostLead`: the newest post, large. The title and summary on the left; on the right an ink "cover" with
 *   the topics, the date and the reading time in big numbers.
 * - `PostRow`: every other post as one row of the index: the date in mono at the left, the title and summary,
 *   then the topics and reading time. The whole row is the link, named by the post's title.
 */
import { ArrowUpRight } from 'lucide-react';
import { ReactElement } from 'react';
import { IPost, postDate } from '../blog/posts';
import { SiteLink } from './primitives';

/** The stretched link over a whole lead or row, on the post's title. */
const STRETCHED =
  'outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink';

export function PostLead({ post, headingLevel = 2 }: { post: IPost; headingLevel?: 2 | 3 }): ReactElement {
  const Heading = headingLevel === 2 ? 'h2' : 'h3';
  return (
    <article className="group relative grid min-w-0 gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] lg:items-stretch lg:gap-12">
      <div className="flex min-w-0 flex-col justify-center">
        <p className="font-mono text-[0.72rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
          Latest · {post.tags.join(' · ')}
        </p>
        <Heading className="mt-4 font-brand text-[2rem] leading-[1.08] font-bold tracking-[-0.02em] text-balance text-ink sm:text-[2.6rem]">
          <SiteLink href={`/blog/${post.slug}`} className={STRETCHED}>
            <span className="bg-[linear-gradient(transparent_88%,var(--color-saffron)_88%)] bg-[length:0%_100%] bg-no-repeat transition-[background-size] duration-300 group-hover:bg-[length:100%_100%]">
              {post.title}
            </span>
          </SiteLink>
        </Heading>
        <p className="mt-5 max-w-[620px] text-[1.0625rem] leading-relaxed text-gray-600">{post.description}</p>
        <p className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-gray-500">
          <time dateTime={post.date}>{postDate(post.date)}</time>
          <span>{post.readMinutes} min read</span>
          <span className="inline-flex items-center gap-1.5 font-semibold text-ink" aria-hidden="true">
            Read the post
            <ArrowUpRight className="h-4 w-4 transition-transform motion-safe:group-hover:translate-x-0.5 motion-safe:group-hover:-translate-y-0.5" />
          </span>
        </p>
      </div>
      <div
        aria-hidden="true"
        className="dot-grid-dark relative flex min-h-[260px] min-w-0 flex-col justify-between overflow-hidden rounded-xl bg-ink p-7 text-white"
      >
        <span className="absolute top-4 right-4 h-2.5 w-2.5 rounded-full bg-saffron" />
        <div className="flex flex-wrap gap-2 pr-6">
          {post.tags.map((tag) => (
            <span key={tag} className="rounded-full border border-white/15 px-3 py-1 text-xs font-semibold text-white/85">
              {tag}
            </span>
          ))}
        </div>
        <div className="flex items-end justify-between gap-6">
          <p className="min-w-0">
            <span className="block font-brand text-[4.5rem] leading-none font-bold tracking-tight tabular-nums">
              {post.readMinutes}
            </span>
            <span className="mt-2 block font-serif text-xl text-white/80 italic">minute read</span>
          </p>
          <p className="text-right font-mono text-xs tracking-[0.12em] text-white/60 uppercase">{postDate(post.date)}</p>
        </div>
      </div>
    </article>
  );
}

export function PostRow({ post, headingLevel = 3 }: { post: IPost; headingLevel?: 2 | 3 }): ReactElement {
  const Heading = headingLevel === 2 ? 'h2' : 'h3';
  return (
    <article className="group relative grid min-w-0 gap-3 py-7 transition-colors sm:grid-cols-[9.5rem_minmax(0,1fr)_auto] sm:gap-8 sm:px-4 sm:hover:bg-white">
      <p className="font-mono text-xs tracking-[0.1em] text-gray-500 uppercase sm:pt-1.5">
        <time dateTime={post.date}>{postDate(post.date)}</time>
      </p>
      <div className="min-w-0">
        <Heading className="font-brand text-[1.4rem] leading-snug font-bold tracking-[-0.01em] text-balance text-ink">
          <SiteLink href={`/blog/${post.slug}`} className={STRETCHED}>
            {post.title}
          </SiteLink>
        </Heading>
        <p className="mt-2 max-w-[680px] text-[0.98rem] leading-relaxed text-gray-600">{post.description}</p>
        <p className="mt-3 text-sm text-gray-500">
          {post.tags.join(' · ')} · {post.readMinutes} min read
        </p>
      </div>
      <span
        aria-hidden="true"
        className="hidden h-11 w-11 flex-none place-items-center self-center rounded-full border border-ink/15 text-ink transition-colors group-hover:border-ink group-hover:bg-ink group-hover:text-white sm:grid"
      >
        <ArrowUpRight className="h-4 w-4" />
      </span>
    </article>
  );
}
