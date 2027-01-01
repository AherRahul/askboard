/**
 * The blog `/blog` (plan 12, 3.23), laid out as an editorial index:
 *
 * 1. Intro on paper: "Field notes on data, SQL and AI", the lead, the topics the posts cover and the RSS feed.
 * 2. The newest post as the lead story (white): big title and summary, with an ink cover beside it.
 * 3. The rest of the index (paper): one row per post, date at the left, newest first.
 *
 * With no published post the page says "No posts yet.". The RSS feed is also linked from the page head.
 */
import { Rss } from 'lucide-react';
import { ReactElement } from 'react';
import { POSTS } from '../blog/posts';
import { Band } from '../components/brand';
import { PageIntro } from '../components/page-intro';
import { PostLead, PostRow } from '../components/post-card';
import { SectionHeading } from '../components/primitives';
import { PAGES } from '../content/pages';
import { usePageMeta } from '../use-page-meta';

export default function BlogPage(): ReactElement {
  usePageMeta({ ...PAGES.blog, rss: '/blog/rss.xml' });
  const [newest, ...rest] = POSTS;
  const topics = [...new Set(POSTS.flatMap((post) => post.tags))];

  return (
    <>
      <PageIntro
        tone="paper"
        kicker="Blog"
        title="Field notes on"
        accent="data, SQL and AI"
        lead={
          <p>
            Plain-English guides for teams who run on numbers: dashboards people trust, SQL that holds up, data security
            without the jargon, and using AI on business data without losing control of it.
          </p>
        }
        actions={
          <>
            {topics.length > 0 ? (
              <ul aria-label="Topics" className="flex flex-wrap gap-2">
                {topics.map((topic) => (
                  <li
                    key={topic}
                    className="rounded-full border border-ink/12 bg-white px-3.5 py-1.5 text-sm font-medium text-gray-700"
                  >
                    {topic}
                  </li>
                ))}
              </ul>
            ) : null}
            {/* a plain link: the feed is a file, not a page of the site's router */}
            <a
              href="/blog/rss.xml"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-ink underline decoration-saffron decoration-2 underline-offset-[5px] hover:decoration-ink"
            >
              <Rss className="h-4 w-4" aria-hidden="true" />
              RSS feed
            </a>
          </>
        }
      />

      {newest ? (
        <>
          <Band tone="white" label="Latest post" className="py-16! sm:py-20!">
            <PostLead post={newest} />
          </Band>
          {rest.length > 0 ? (
            <Band tone="paper" labelledBy="more-posts">
              <SectionHeading
                id="more-posts"
                eyebrow="The index"
                title="Earlier posts"
                lead="Newest first. Each one takes a single topic and walks through it end to end."
              />
              <div className="mt-12 divide-y divide-ink/10 border-t-2 border-b border-ink border-b-ink/10">
                {rest.map((post) => (
                  <PostRow key={post.slug} post={post} headingLevel={3} />
                ))}
              </div>
            </Band>
          ) : null}
        </>
      ) : (
        <Band tone="white" label="Posts">
          <p className="rounded-xl border border-dashed border-ink/20 bg-paper p-10 text-center text-gray-600">
            No posts yet.
          </p>
        </Band>
      )}
    </>
  );
}
