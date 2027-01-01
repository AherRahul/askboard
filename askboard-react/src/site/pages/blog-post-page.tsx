/**
 * A blog post `/blog/<slug>` (plan 12, 3.23), set like a magazine article:
 *
 * 1. The head on paper: the breadcrumb (Blog / topics), the H1, the summary as a standfirst, and the date and
 *    reading time under a hairline.
 * 2. The article (white): a narrow rail on wide screens (published, reading time, topics, back to the blog,
 *    back to top) beside the Markdown body in the long-text style. The body ends with a small note that points
 *    to the live boards and the free trial.
 * 3. Keep reading (paper): two other posts as index rows.
 *
 * The page carries BlogPosting JSON-LD. An unknown or unpublished post shows the site's Not found page.
 */
import { ArrowLeft } from 'lucide-react';
import { ReactElement } from 'react';
import { useParams } from 'react-router-dom';
import { PRODUCT_NAME } from '../../shared/brand';
import { IPost, POSTS, postBySlug, postDate } from '../blog/posts';
import { Band } from '../components/brand';
import { PostRow } from '../components/post-card';
import {
  ArrowLink,
  Container,
  Eyebrow,
  SectionHeading,
  SiteLink,
  StartFreeButton
} from '../components/primitives';
import { BackToTop } from '../components/prose';
import { siteHref } from '../content/site-config';
import { Markdown } from '../markdown/markdown';
import { usePageMeta } from '../use-page-meta';
import NotFoundPage from './not-found-page';

/** One fact in the article's rail: a mono label over the value. */
function RailFact({ label, children }: { label: string; children: ReactElement | string }): ReactElement {
  return (
    <div className="border-t border-ink/10 pt-3">
      <dt className="font-mono text-[0.68rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">{label}</dt>
      <dd className="mt-1 text-sm text-ink">{children}</dd>
    </div>
  );
}

function Post({ post }: { post: IPost }): ReactElement {
  usePageMeta({
    title: post.title,
    description: post.description,
    path: `/blog/${post.slug}`,
    rss: '/blog/rss.xml',
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'BlogPosting',
      headline: post.title,
      description: post.description,
      datePublished: post.date,
      dateModified: post.updated,
      url: siteHref(`/blog/${post.slug}`),
      publisher: { '@type': 'Organization', name: PRODUCT_NAME }
    }
  });
  const more = POSTS.filter((other) => other.slug !== post.slug).slice(0, 2);

  return (
    <>
      <article>
        {/* 1. the head */}
        <header className="bg-paper pt-14 pb-14 sm:pt-20 sm:pb-16">
          <Container className="max-w-[1000px]">
            <Eyebrow>
              <SiteLink href="/blog" className="underline-offset-4 hover:underline">
                Blog
              </SiteLink>
              <span aria-hidden="true">/</span>
              <span>{post.tags.join(' · ')}</span>
            </Eyebrow>
            <h1 className="mt-5 font-brand text-[2.2rem] leading-[1.06] font-bold tracking-[-0.025em] text-balance text-ink sm:text-[3rem] lg:text-[3.4rem]">
              {post.title}
            </h1>
            <p className="mt-6 max-w-[760px] text-[1.2rem] leading-relaxed text-pretty text-gray-600">
              {post.description}
            </p>
            <p className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-ink/10 pt-5 text-sm text-gray-600">
              <time dateTime={post.date}>{postDate(post.date)}</time>
              <span>{post.readMinutes} min read</span>
            </p>
          </Container>
        </header>

        {/* 2. the body, with its rail */}
        <div className="bg-white py-14 sm:py-20">
          <Container className="max-w-[1000px]">
            <div className="grid gap-10 lg:grid-cols-[11rem_minmax(0,1fr)] lg:gap-14">
              <aside aria-label="About this post" className="hidden lg:block">
                <div className="sticky top-24 space-y-6">
                  <dl className="space-y-4">
                    <RailFact label="Published">
                      <time dateTime={post.date}>{postDate(post.date)}</time>
                    </RailFact>
                    <RailFact label="Reading time">{`${post.readMinutes} minutes`}</RailFact>
                    <RailFact label="Topics">{post.tags.join(', ')}</RailFact>
                  </dl>
                  <div className="flex flex-col items-start gap-2.5 border-t border-ink/10 pt-4">
                    <SiteLink
                      href="/blog"
                      className="inline-flex items-center gap-1.5 text-sm font-semibold text-ink hover:underline"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                      All posts
                    </SiteLink>
                    <BackToTop />
                  </div>
                </div>
              </aside>
              <div className="min-w-0 max-w-[720px]">
                <div className="text-[1.0625rem] leading-[1.75] text-gray-700">
                  <Markdown source={post.body} />
                </div>

                {/* a small, contextual next step at the end of the article (not a closing banner) */}
                <aside
                  aria-label={`Try ${PRODUCT_NAME}`}
                  className="mt-14 rounded-xl border border-ink/10 bg-paper p-6 sm:p-7"
                >
                  <p className="font-brand text-xl font-bold text-ink">Try it on your own numbers</p>
                  <p className="mt-2 text-[0.98rem] leading-relaxed text-gray-600">
                    Open a live board on sample data first, or connect your own database and ask it something.
                  </p>
                  <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
                    <StartFreeButton variant="ink" size="sm" />
                    <ArrowLink href="/examples">Open a live board</ArrowLink>
                  </div>
                </aside>
                <BackToTop className="mt-8 lg:hidden" />
              </div>
            </div>
          </Container>
        </div>
      </article>

      {/* 3. keep reading */}
      {more.length > 0 ? (
        <Band tone="paper" labelledBy="more-posts" className="py-16! sm:py-20!">
          <Container className="max-w-[1000px] px-0!">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <SectionHeading id="more-posts" align="left" eyebrow="Keep reading" title="More from the blog" />
              <ArrowLink href="/blog">All posts</ArrowLink>
            </div>
            <div className="mt-10 divide-y divide-ink/10 border-t-2 border-b border-ink border-b-ink/10">
              {more.map((other) => (
                <PostRow key={other.slug} post={other} headingLevel={3} />
              ))}
            </div>
          </Container>
        </Band>
      ) : null}
    </>
  );
}

export default function BlogPostPage(): ReactElement {
  const { slug } = useParams();
  const post = postBySlug(slug);
  return post ? <Post key={post.slug} post={post} /> : <NotFoundPage />;
}
