/**
 * Enterprise `/enterprise` (plan 12, 3.21): for larger organizations, calm and factual. The words are in
 * content/enterprise.ts.
 *
 * Layout, top to bottom:
 * 1. Hero on paper: the H1 with its serif accent and the lead beside it, the sales and trial buttons, then four
 *    facts about the controls in big numbers.
 * 2. White: who sees what, as nested layers (organization, roles and scopes, row and column rules, then the
 *    person or their AI) drawn as boxes inside boxes, with the same four layers explained beside them.
 * 3. Ink: governed AI, with the approval page an AI request waits on, pinned light on the dark band.
 * 4. Paper: the controls one by one, a two-column list between hairlines.
 * 5. White: how an Enterprise plan starts, on the numbered timeline, and the Team plan for smaller teams.
 * 6. Paper: the questions from larger teams, with the sales address held at the left.
 * The footer then carries the closing call to action.
 */
import clsx from 'clsx';
import { ReactElement } from 'react';
import { Band, StatRow } from '../components/brand';
import { MockSketch } from '../components/mocks';
import { FaqSplit, StepTimeline } from '../components/page-blocks';
import {
  Accent,
  ArrowLink,
  ButtonLink,
  CheckList,
  Container,
  Eyebrow,
  IconFeature,
  PageTitle,
  RichText,
  SectionHeading,
  StartFreeButton
} from '../components/primitives';
import { FACTS, FAQ, GOVERNANCE, GOVERNED_AI, HERO, LAYERS, START } from '../content/enterprise';
import { PAGES } from '../content/pages';
import { EMAILS } from '../content/site-config';
import { usePageMeta } from '../use-page-meta';

// ── 1. Hero ─────────────────────────────────────────────────────────────────────────────────────

function Hero(): ReactElement {
  return (
    <section aria-label="Introduction" className="bg-paper pt-12 pb-20 sm:pt-16 sm:pb-24">
      <Container>
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-end lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>{HERO.eyebrow}</Eyebrow>
            <PageTitle className="mt-5" accent={HERO.accent}>
              {HERO.title}
            </PageTitle>
          </div>
          <div className="min-w-0 lg:pb-2">
            <p className="text-[1.125rem] leading-relaxed text-pretty text-gray-700">{HERO.lead}</p>
            <div className="mt-7 flex flex-col gap-3 sm:flex-row">
              <ButtonLink href={`mailto:${EMAILS.sales}`} variant="ink" size="lg" arrow>
                Talk to sales
              </ButtonLink>
              <StartFreeButton variant="outline" size="lg" arrow={false} />
            </div>
          </div>
        </div>
        <StatRow items={FACTS} className="mt-16 sm:mt-20" />
      </Container>
    </section>
  );
}

// ── 2. Layers ───────────────────────────────────────────────────────────────────────────────────

/** The four layers as boxes inside boxes: paper-deep, white, saffron, then ink at the core. */
const LAYER_LOOKS = [
  'border-ink/15 bg-paper-deep',
  'border-ink/10 bg-white',
  'border-saffron/50 bg-saffron-soft',
  'border-ink bg-ink text-white'
];

/** Draws layer `index` with the remaining layers inside it. */
function NestedLayer({ index }: { index: number }): ReactElement | null {
  const layer = LAYERS.items[index];
  if (!layer) return null;
  const core = index === LAYERS.items.length - 1;
  return (
    <div className={clsx('min-w-0 rounded-xl border p-3 sm:p-5', LAYER_LOOKS[index], core && 'py-6 sm:py-8')}>
      <p
        className={clsx(
          'font-mono text-[0.68rem] font-semibold tracking-[0.14em] uppercase',
          core ? 'text-saffron' : index === 2 ? 'text-saffron-ink' : 'text-gray-500'
        )}
      >
        {String(index + 1).padStart(2, '0')} · {layer.name}
      </p>
      {core ? (
        <p className="mt-2 font-brand text-[1.3rem] leading-snug font-semibold">What is left is theirs to see</p>
      ) : (
        <div className="mt-3 sm:mt-4">
          <NestedLayer index={index + 1} />
        </div>
      )}
    </div>
  );
}

function Layers(): ReactElement {
  return (
    <Band tone="white" labelledBy="layers">
      <SectionHeading eyebrow={LAYERS.eyebrow} title={LAYERS.title} lead={LAYERS.lead} id="layers" />
      <div className="mt-14 grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-center lg:gap-20">
        <div aria-hidden="true" className="min-w-0">
          <NestedLayer index={0} />
        </div>
        <ol className="min-w-0 divide-y divide-ink/10 border-y border-ink/10">
          {LAYERS.items.map((layer, index) => (
            <li key={layer.name} className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-4 py-5">
              <span className="font-brand text-[1.4rem] leading-none font-bold text-ink/30 tabular-nums">
                {String(index + 1).padStart(2, '0')}
              </span>
              <div className="min-w-0">
                <h3 className="font-brand text-[1.15rem] font-semibold text-ink">{layer.name}</h3>
                <p className="mt-1.5 text-[0.98rem] leading-relaxed text-gray-600">{layer.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </Band>
  );
}

// ── 3. Governed AI, on ink ──────────────────────────────────────────────────────────────────────

function GovernedAi(): ReactElement {
  return (
    <Band tone="ink" labelledBy="governed-ai" className="dot-grid-dark">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-center lg:gap-20">
        <div className="min-w-0">
          <SectionHeading
            align="left"
            dark
            eyebrow={GOVERNED_AI.eyebrow}
            title={
              <>
                {GOVERNED_AI.title} <Accent dark>{GOVERNED_AI.accent}</Accent>
              </>
            }
            lead={GOVERNED_AI.lead}
            id="governed-ai"
          />
          <CheckList tone="dark" items={GOVERNED_AI.checks} className="mt-8" />
          <ArrowLink href={GOVERNED_AI.link.href} dark className="mt-8">
            {GOVERNED_AI.link.label}
          </ArrowLink>
        </div>
        <figure className="m-0 min-w-0">
          <div className="rounded-xl border border-white/10 bg-white p-2 shadow-xl sm:p-3">
            <MockSketch name="approval" className="rounded-lg sm:[zoom:1.3]" />
          </div>
          <figcaption className="mt-4 text-sm leading-relaxed text-white/65">{GOVERNED_AI.caption}</figcaption>
        </figure>
      </div>
    </Band>
  );
}

// ── 4. The controls ─────────────────────────────────────────────────────────────────────────────

function Controls(): ReactElement {
  return (
    <Band tone="paper" labelledBy="governance">
      <SectionHeading eyebrow={GOVERNANCE.eyebrow} title={GOVERNANCE.title} lead={GOVERNANCE.lead} id="governance" />
      <ul className="mt-14 grid gap-x-16 border-t border-ink/15 md:grid-cols-2">
        {GOVERNANCE.items.map((item) => (
          <li key={item.title} className="border-b border-ink/15 py-7">
            <IconFeature item={item} inline />
          </li>
        ))}
      </ul>
      <p className="mt-10 text-[0.9375rem] text-gray-600">
        <RichText text={GOVERNANCE.after} />
      </p>
    </Band>
  );
}

// ── 5. How it starts ────────────────────────────────────────────────────────────────────────────

function Start(): ReactElement {
  return (
    <Band tone="white" labelledBy="start">
      <SectionHeading eyebrow={START.eyebrow} title={START.title} lead={START.lead} id="start" />
      <StepTimeline steps={START.items} surface="white" className="mt-14" />
      <p className="mt-14 rounded-xl border border-ink/10 bg-paper px-6 py-5 text-[0.98rem] leading-relaxed text-gray-700">
        <RichText text={START.smaller} />
      </p>
    </Band>
  );
}

// ── 6. Questions ────────────────────────────────────────────────────────────────────────────────

function Questions(): ReactElement {
  return (
    <Band tone="paper" labelledBy="enterprise-faq">
      <FaqSplit
        id="enterprise-faq"
        eyebrow="Questions"
        title="Asked by larger teams"
        lead="What security and data teams usually want settled first. A person answers anything else."
        items={FAQ}
      >
        <ButtonLink href={`mailto:${EMAILS.sales}`} variant="ink" icon="mail">
          Email {EMAILS.sales}
        </ButtonLink>
      </FaqSplit>
    </Band>
  );
}

export default function EnterprisePage(): ReactElement {
  usePageMeta(PAGES.enterprise);
  return (
    <>
      <Hero />
      <Layers />
      <GovernedAi />
      <Controls />
      <Start />
      <Questions />
    </>
  );
}
