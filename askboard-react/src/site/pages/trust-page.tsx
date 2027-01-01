/**
 * Trust center `/trust`: how personal data is handled under India's DPDP Act. Every statement repeats the
 * Privacy Policy and the Terms of Service; the words are in content/trust.ts, which explains that rule.
 *
 * Layout, top to bottom:
 * 1. Intro on paper: the H1 with its serif accent, the lead and the note that the Privacy Policy is the one that
 *    counts; beside it, the documents pinned as a tile of links.
 * 2. White: our two roles, account data and workspace data, as two columns side by side between rules (one
 *    under the other on phones): what it is, who decides, who to ask.
 * 3. Paper: your rights, six of them in a grid, then how to use them as three short steps.
 * 4. White: consent and withdrawal at the left, and the three things we never do set large at the right.
 * 5. Paper: the details as a ledger (where data is stored, how long we keep it, service providers, breach
 *    notice, how we protect it, children), each row with its own anchor.
 * 6. Ink: the Grievance Officer, with how to reach them and the two times set large.
 * 7. White: every document, as a list of links.
 * The footer then carries the closing call to action.
 */
import { ReactElement } from 'react';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { KeyPanel } from '../components/page-blocks';
import { PageIntro } from '../components/page-intro';
import { Accent, IconFeature, RichText, SectionHeading } from '../components/primitives';
import { TrustDocumentList } from '../components/trust-documents';
import { PAGES } from '../content/pages';
import { CONSENT, FACTS, GRIEVANCE, HERO, IFact, RIGHTS, ROLES } from '../content/trust';
import { usePageMeta } from '../use-page-meta';

/** Paragraphs, with consecutive "- " lines drawn as one list (the same convention as the legal pages). */
function Body({ lines }: { lines: string[] }): ReactElement {
  const blocks: (string | string[])[] = [];
  for (const line of lines) {
    if (line.startsWith('- ')) {
      const last = blocks[blocks.length - 1];
      if (Array.isArray(last)) last.push(line.slice(2));
      else blocks.push([line.slice(2)]);
    } else blocks.push(line);
  }
  return (
    <div className="space-y-3 text-[1rem] leading-relaxed text-gray-700">
      {blocks.map((block, index) =>
        Array.isArray(block) ? (
          <ul key={index} className="list-disc space-y-1.5 pl-5 marker:text-gray-400">
            {block.map((item) => (
              <li key={item}>
                <RichText text={item} />
              </li>
            ))}
          </ul>
        ) : (
          <p key={index}>
            <RichText text={block} />
          </p>
        )
      )}
    </div>
  );
}

// ── 2. Our roles ────────────────────────────────────────────────────────────────────────────────

function Roles(): ReactElement {
  return (
    <Band tone="white" labelledBy="our-role">
      <SectionHeading
        id="our-role"
        eyebrow={ROLES.eyebrow}
        title={
          <>
            {ROLES.title} <Accent>{ROLES.accent}</Accent>
          </>
        }
        lead={ROLES.lead}
      />
      <div className="mt-14 grid border-y-2 border-ink md:grid-cols-2">
        {ROLES.columns.map((column, index) => (
          <section
            key={column.key}
            aria-labelledby={`role-${column.key}`}
            className={
              index === 0
                ? 'min-w-0 border-b border-ink/15 py-8 md:border-r md:border-b-0 md:py-10 md:pr-10'
                : 'min-w-0 py-8 md:py-10 md:pl-10'
            }
          >
            <p className="font-mono text-[0.7rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
              {String(index + 1).padStart(2, '0')}
            </p>
            <h3 id={`role-${column.key}`} className="mt-2 font-brand text-[1.7rem] leading-tight font-bold text-ink">
              {column.label}
            </h3>
            <dl className="mt-6 space-y-5">
              {[
                ['What it is', column.what],
                ['Who decides', column.role],
                ['Who to ask', column.ask]
              ].map(([label, text]) => (
                <div key={label} className="grid gap-1.5 sm:grid-cols-[7.5rem_minmax(0,1fr)] sm:gap-5">
                  <dt className="font-mono text-[0.7rem] font-semibold tracking-[0.12em] text-gray-500 uppercase sm:pt-1">
                    {label}
                  </dt>
                  <dd className="min-w-0 text-[1rem] leading-relaxed text-gray-700">
                    <RichText text={text} />
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
      <p className="mt-8 max-w-[760px] text-[0.98rem] leading-relaxed text-gray-600">{ROLES.others}</p>
    </Band>
  );
}

// ── 3. Your rights ──────────────────────────────────────────────────────────────────────────────

function Rights(): ReactElement {
  return (
    <Band tone="paper" labelledBy="your-rights">
      <SectionHeading id="your-rights" eyebrow={RIGHTS.eyebrow} title={RIGHTS.title} lead={RIGHTS.lead} />
      <ul className="mt-14 grid gap-x-10 gap-y-10 border-t border-ink/15 pt-10 sm:grid-cols-2 lg:grid-cols-3">
        {RIGHTS.items.map((right) => (
          <li key={right.title} className="min-w-0">
            <IconFeature item={right} />
          </li>
        ))}
      </ul>
      <div className="mt-14 rounded-xl border border-ink/10 bg-white p-6 sm:p-8">
        <h3 className="font-brand text-[1.3rem] font-bold text-ink">{RIGHTS.howTitle}</h3>
        <ol className="mt-5 grid gap-6 md:grid-cols-3 md:gap-8">
          {RIGHTS.how.map((step, index) => (
            <li key={step} className="grid min-w-0 grid-cols-[2rem_minmax(0,1fr)] gap-3">
              <span aria-hidden="true" className="font-brand text-[1.2rem] font-bold text-saffron-ink tabular-nums">
                {index + 1}.
              </span>
              <p className="min-w-0 text-[0.98rem] leading-relaxed text-gray-700">
                <RichText text={step} />
              </p>
            </li>
          ))}
        </ol>
      </div>
    </Band>
  );
}

// ── 4. Consent ──────────────────────────────────────────────────────────────────────────────────

function Consent(): ReactElement {
  return (
    <Band tone="white" labelledBy="consent">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-20">
        <div className="min-w-0">
          <SectionHeading align="left" id="consent" eyebrow={CONSENT.eyebrow} title={CONSENT.title} />
          <div className="mt-6 space-y-4 text-[1.0625rem] leading-relaxed text-gray-700">
            {CONSENT.paragraphs.map((paragraph) => (
              <p key={paragraph}>{paragraph}</p>
            ))}
          </div>
        </div>
        <ul className="min-w-0 self-center border-t-2 border-ink" aria-label="What we never do">
          {CONSENT.never.map((line) => (
            <li
              key={line}
              className="border-b border-ink/12 py-6 font-brand text-[1.3rem] leading-snug font-semibold text-ink sm:text-[1.45rem]"
            >
              {line}
            </li>
          ))}
        </ul>
      </div>
    </Band>
  );
}

// ── 5. The details ──────────────────────────────────────────────────────────────────────────────

function FactRow({ fact }: { fact: IFact }): ReactElement {
  return (
    <article
      id={fact.id}
      aria-labelledby={`${fact.id}-title`}
      className="grid scroll-mt-24 gap-5 border-b border-ink/15 py-9 md:grid-cols-[17rem_minmax(0,1fr)] md:gap-12"
    >
      <div className="flex items-center gap-4 md:items-start">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
          <SiteIcon name={fact.icon} className="h-[1.1rem] w-[1.1rem]" />
        </span>
        <h3 id={`${fact.id}-title`} className="min-w-0 font-brand text-[1.25rem] leading-snug font-bold text-ink md:pt-1.5">
          {fact.title}
        </h3>
      </div>
      <div className="min-w-0 max-w-[700px]">
        <Body lines={fact.body} />
      </div>
    </article>
  );
}

function Details(): ReactElement {
  return (
    <Band tone="paper" labelledBy="trust-details">
      <SectionHeading id="trust-details" eyebrow={FACTS.eyebrow} title={FACTS.title} align="left" />
      <div className="mt-12 border-t-2 border-ink">
        {FACTS.items.map((fact) => (
          <FactRow key={fact.id} fact={fact} />
        ))}
      </div>
    </Band>
  );
}

// ── 6. The Grievance Officer, on ink ────────────────────────────────────────────────────────────

function Grievance(): ReactElement {
  return (
    <Band tone="ink" labelledBy="grievance-officer" className="dot-grid-dark">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-center lg:gap-20">
        <div className="min-w-0">
          <SectionHeading
            align="left"
            dark
            id="grievance-officer"
            eyebrow={GRIEVANCE.eyebrow}
            title={
              <>
                {GRIEVANCE.title} <Accent dark>{GRIEVANCE.accent}</Accent>
              </>
            }
            lead={GRIEVANCE.lead}
          />
          <dl className="mt-10 grid grid-cols-2 gap-6">
            {GRIEVANCE.times.map((time) => (
              <div key={time.value} className="min-w-0 border-t border-white/20 pt-5">
                <dt className="sr-only">{time.label}</dt>
                <dd className="font-brand text-[2.3rem] leading-none font-bold text-white sm:text-[2.8rem]">
                  {time.value}
                </dd>
                <dd className="mt-2.5 text-[0.95rem] leading-snug text-white/70">{time.label}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="min-w-0">
          <KeyPanel dark caption="How to reach them" rows={GRIEVANCE.rows} />
          <p className="mt-5 text-[0.95rem] leading-relaxed text-white/70">{GRIEVANCE.after}</p>
        </div>
      </div>
    </Band>
  );
}

// ── 7. The documents ────────────────────────────────────────────────────────────────────────────

function Documents(): ReactElement {
  return (
    <Band tone="white" labelledBy="trust-documents">
      <SectionHeading
        id="trust-documents"
        eyebrow="Documents"
        title="Read the full text"
        lead="The documents this page sums up, and the ones a security or legal review will ask for."
      />
      <TrustDocumentList columns={3} className="mt-12" />
    </Band>
  );
}

export default function TrustPage(): ReactElement {
  usePageMeta(PAGES.trust);
  return (
    <>
      <PageIntro
        kicker={HERO.kicker}
        title={HERO.title}
        accent={HERO.accent}
        lead={
          <>
            <p>{HERO.lead}</p>
            <p className="mt-4 border-l-2 border-saffron pl-4 text-[0.98rem] text-gray-600">{HERO.note}</p>
          </>
        }
        aside={
          <BoardTile caption={HERO.docsCaption} className="p-6! shadow-md! sm:p-7! lg:ml-auto lg:max-w-[400px]">
            <TrustDocumentList variant="compact" />
          </BoardTile>
        }
      />
      <Roles />
      <Rights />
      <Consent />
      <Details />
      <Grievance />
      <Documents />
    </>
  );
}
