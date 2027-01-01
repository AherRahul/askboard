/**
 * Resources `/resources` (plan 12, 3.25):
 *
 * 1. Intro on the dot grid: "Everything you need to find your feet", with the quickstart pinned beside it as the
 *    place to begin.
 * 2. Pick up where you are (white): the other seven guides as an index in two columns: an ink icon, the title,
 *    one line and an arrow, each row one link.
 * 3. Product updates (ink): the newsletter sign-up as one pill.
 * 4. Other ways to learn (paper): the docs, live boards, blog and videos.
 */
import { ArrowUpRight } from 'lucide-react';
import { ReactElement } from 'react';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { NewsletterForm } from '../components/newsletter-form';
import { PageIntro } from '../components/page-intro';
import { Accent, ButtonLink, Eyebrow, SectionHeading, SiteLink } from '../components/primitives';
import { PAGES } from '../content/pages';
import { CARDS, HERO, IResourceCard, MORE_WAYS, NEWSLETTER, SECTIONS } from '../content/resources';
import { usePageMeta } from '../use-page-meta';

/** One row of the guides index: the whole row is the link. */
function GuideRow({ card }: { card: IResourceCard }): ReactElement {
  return (
    <SiteLink
      href={card.href}
      className="group flex items-start gap-4 border-b border-ink/10 py-5 outline-none focus-visible:bg-paper focus-visible:ring-2 focus-visible:ring-ink"
    >
      <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white transition-colors group-hover:bg-saffron group-hover:text-ink">
        <SiteIcon name={card.icon} className="h-[1.1rem] w-[1.1rem]" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-brand text-[1.1rem] font-bold text-ink underline-offset-4 group-hover:underline">
          {card.title}
        </span>
        <span className="mt-0.5 block text-[0.9375rem] leading-relaxed text-gray-600">{card.text}</span>
      </span>
      <ArrowUpRight
        className="mt-1 h-4 w-4 flex-none text-gray-400 transition-colors group-hover:text-ink"
        aria-hidden="true"
      />
    </SiteLink>
  );
}

export default function ResourcesPage(): ReactElement {
  usePageMeta(PAGES.resources);
  const [start, ...guides] = CARDS;
  const half = Math.ceil(guides.length / 2);

  return (
    <>
      <PageIntro
        kicker={HERO.kicker}
        title={HERO.title}
        accent={HERO.accent}
        lead={<p>{HERO.lead}</p>}
        aside={
          <BoardTile caption={HERO.startCaption} className="p-7! lg:ml-auto lg:max-w-[420px]">
            <span className="grid h-12 w-12 place-items-center rounded-xl bg-ink text-white">
              <SiteIcon name={start.icon} />
            </span>
            <h2 className="mt-5 font-brand text-[1.7rem] leading-tight font-bold text-ink">{start.title}</h2>
            <p className="mt-2 text-[1rem] leading-relaxed text-gray-600">{start.text}</p>
            <ButtonLink href={start.href} variant="ink" arrow className="mt-6">
              {HERO.startButton}
            </ButtonLink>
          </BoardTile>
        }
      />

      {/* 2. the guides */}
      <Band tone="white" labelledBy="guides">
        <SectionHeading id="guides" title={SECTIONS.guidesTitle} lead={SECTIONS.guidesLead} />
        <div className="mt-12 grid gap-x-12 md:grid-cols-2">
          {[guides.slice(0, half), guides.slice(half)].map((column, index) => (
            <ul key={index} className={index === 0 ? 'border-t-2 border-ink' : 'border-ink md:border-t-2'}>
              {column.map((card) => (
                <li key={card.href}>
                  <GuideRow card={card} />
                </li>
              ))}
            </ul>
          ))}
        </div>
      </Band>

      {/* 3. product updates */}
      <Band tone="ink" labelledBy="newsletter" className="dot-grid-dark">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <div className="min-w-0">
            <Eyebrow dark>{NEWSLETTER.kicker}</Eyebrow>
            <h2
              id="newsletter"
              className="mt-4 font-brand text-[2rem] leading-[1.06] font-bold tracking-[-0.02em] text-balance text-white sm:text-[2.75rem]"
            >
              {NEWSLETTER.title} <Accent dark>{NEWSLETTER.accent}</Accent>
            </h2>
            <p className="mt-4 max-w-[520px] text-[1.0625rem] leading-relaxed text-white/70">{NEWSLETTER.line}</p>
          </div>
          <div className="min-w-0">
            <NewsletterForm dark />
          </div>
        </div>
      </Band>

      {/* 4. other ways to learn */}
      <Band tone="paper" labelledBy="more-ways">
        <SectionHeading id="more-ways" title={SECTIONS.moreTitle} lead={SECTIONS.moreLead} />
        <ul className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {MORE_WAYS.map((card) => (
            <li key={card.href} className="min-w-0">
              <SiteLink
                href={card.href}
                className="group flex h-full flex-col rounded-xl border border-ink/10 bg-white p-6 transition-shadow hover:shadow-md focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
              >
                <span className="flex items-start justify-between gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-ink text-white">
                    <SiteIcon name={card.icon} className="h-[1.1rem] w-[1.1rem]" />
                  </span>
                  <ArrowUpRight
                    className="h-4 w-4 text-gray-400 transition-colors group-hover:text-ink"
                    aria-hidden="true"
                  />
                </span>
                <span className="mt-5 font-brand text-lg font-bold text-ink">{card.title}</span>
                <span className="mt-1 text-[0.9375rem] leading-relaxed text-gray-600">{card.text}</span>
              </SiteLink>
            </li>
          ))}
        </ul>
      </Band>
    </>
  );
}
