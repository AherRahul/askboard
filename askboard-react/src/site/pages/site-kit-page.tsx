/**
 * The site's component gallery `/__site-kit` (plan 12, 7.3 step 3), in development builds only (site-routes.tsx
 * leaves the route out of production). Every shared component once, with sample content, so a change to one can
 * be checked in isolation at 1440 and 390 px.
 *
 * Laid out as the pages are: the PageIntro band on top, then the specimens in the page frame, each under a mono
 * label, then the four Band tones one after another, ending on paper.
 */
import { ReactElement, ReactNode } from 'react';
import { Accordion } from '../components/accordion';
import { AskBar, Band, BandTone, BoardTile, Drift, StatRow } from '../components/brand';
import { useTypedQuestions } from '../components/use-typed-questions';
import { BrowserFrame, Zoomable } from '../components/browser-frame';
import { CompareTable } from '../components/compare-table';
import { ExampleCard } from '../components/example-card';
import { MockName, ProductMock } from '../components/mocks';
import { NewsletterForm } from '../components/newsletter-form';
import { PageIntro } from '../components/page-intro';
import { PostLead, PostRow } from '../components/post-card';
import {
  Accent,
  ArrowLink,
  ButtonLink,
  Card,
  CheckList,
  Container,
  Eyebrow,
  IconFeature,
  LinkCard,
  PageTitle,
  SectionHeading,
  StartFreeButton,
  TrialNote
} from '../components/primitives';
import { BackToTop, LogoTile, OnThisPage, Prose } from '../components/prose';
import { VideoPlayer } from '../components/video-player';
import { POSTS } from '../blog/posts';
import { COMPARE_INDEX, COMPARE_TOOLS } from '../content/compare';
import { EXAMPLES } from '../content/examples';
import { usePageMeta } from '../use-page-meta';

const MOCKS: MockName[] = [
  'connect',
  'ask',
  'dashboard',
  'alert',
  'workflow',
  'sql',
  'python',
  'mcp',
  'rls',
  'role',
  'approval',
  'spreadsheet'
];

const QUESTIONS = ['Which region grew fastest last quarter?', 'Show refunds by week, this year against last'];

const TONES: BandTone[] = ['grid', 'white', 'ink', 'paper'];

function Specimen({ name, children }: { name: string; children: ReactNode }): ReactElement {
  return (
    <section aria-label={name} className="border-t border-ink/10 py-10">
      <h2 className="mb-6 font-mono text-[0.8rem] font-semibold tracking-[0.08em] text-gray-500 uppercase">{name}</h2>
      {children}
    </section>
  );
}

function AskBarSpecimen(): ReactElement {
  const typed = useTypedQuestions(QUESTIONS);
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <AskBar text={typed.text} fullQuestion={QUESTIONS[typed.index]} done={typed.done} />
      <div className="rounded-xl bg-ink p-4">
        <AskBar text={typed.text} fullQuestion={QUESTIONS[typed.index]} done={typed.done} tone="dark" />
      </div>
    </div>
  );
}

export default function SiteKitPage(): ReactElement {
  usePageMeta({
    title: 'Site kit',
    description: "The website's shared components, for development.",
    path: '/__site-kit',
    noindex: true
  });
  const tool = COMPARE_TOOLS[0];
  const [lead, ...rows] = POSTS;

  return (
    <>
      <PageIntro
        kicker="Development"
        title="Site kit:"
        accent="every piece once"
        lead={<p>The website&apos;s shared components with sample content. Development builds only.</p>}
      />
      <Container className="py-6">
        <Specimen name="Eyebrow, PageTitle, Accent, SectionHeading">
          <Eyebrow>How it works</Eyebrow>
          <PageTitle size="sm" className="mt-4" accent="with an accent">
            A page title
          </PageTitle>
          <SectionHeading className="mt-10" title="A split heading" lead="The lead sits beside the title on wide screens." />
          <SectionHeading className="mt-10" align="left" eyebrow="Left" title="A left heading" lead="Stacked." />
          <div className="mt-10 rounded-xl bg-ink p-8">
            <p className="font-brand text-[2rem] leading-tight font-bold text-white">
              On ink, the accent is <Accent dark>saffron</Accent>
            </p>
          </div>
        </Specimen>

        <Specimen name="Buttons, TrialNote, ArrowLink">
          <div className="flex flex-wrap items-center gap-3">
            <StartFreeButton />
            <ButtonLink href="/pricing" variant="ink" arrow>
              Ink
            </ButtonLink>
            <ButtonLink href="/pricing" variant="outline">
              Outline
            </ButtonLink>
            <ButtonLink href="/pricing" variant="text" arrow>
              Text
            </ButtonLink>
            <ArrowLink href="/features">How it works</ArrowLink>
          </div>
          <TrialNote className="mt-3" />
          <div className="mt-6 flex flex-wrap items-center gap-3 rounded-xl bg-ink p-6">
            <ButtonLink href="/pricing" variant="white">
              White
            </ButtonLink>
            <ButtonLink href="/pricing" variant="ghost-dark">
              Ghost on ink
            </ButtonLink>
            <ArrowLink href="/features" dark>
              On ink
            </ArrowLink>
          </div>
        </Specimen>

        <Specimen name="AskBar (light, dark)">
          <AskBarSpecimen />
        </Specimen>

        <Specimen name="BoardTile (light, dark), StatRow">
          <div className="grid gap-5 sm:grid-cols-2">
            <BoardTile caption="Pinned tile">A card pinned on the board.</BoardTile>
            <BoardTile caption="Dark tile" tone="dark">
              The same on ink.
            </BoardTile>
          </div>
          <StatRow
            className="mt-10"
            items={[
              { value: '01', label: 'A big number' },
              { value: '02', label: 'Over a short line' },
              { value: '03', label: 'Two across on phones' },
              { value: '04', label: 'Four on wide screens' }
            ]}
          />
        </Specimen>

        <Specimen name="Drift">
          <Drift
            label="Sample questions"
            copy={QUESTIONS.map((question) => (
              <span key={question} className="rounded-full border border-ink/10 bg-paper px-4 py-2 whitespace-nowrap">
                {question}
              </span>
            ))}
          >
            {QUESTIONS.map((question) => (
              <span key={question} className="rounded-full border border-ink/10 bg-paper px-4 py-2 whitespace-nowrap">
                {question}
              </span>
            ))}
          </Drift>
        </Specimen>

        <Specimen name="CheckList (2 columns), IconFeature">
          <CheckList columns={2} items={['First check', 'Second check', 'Third check', 'Fourth check']} />
          <div className="mt-8 grid gap-8 sm:grid-cols-3">
            {COMPARE_INDEX.method.map((item) => (
              <IconFeature key={item.title} item={item} />
            ))}
          </div>
        </Specimen>

        <Specimen name="Card, LinkCard">
          <div className="grid gap-6 sm:grid-cols-2">
            <Card>
              <Eyebrow>Card</Eyebrow>
              <p className="mt-2 text-gray-600">A plain card.</p>
            </Card>
            <LinkCard
              href="/features"
              title="A card that is one link"
              before={<Eyebrow className="mb-2">LinkCard</Eyebrow>}
            />
          </div>
        </Specimen>

        <Specimen name="Accordion">
          <Accordion items={tool.faq.slice(0, 3)} />
        </Specimen>

        <Specimen name="CompareTable (the ledger)">
          <CompareTable
            caption={`${tool.tool}, three rows`}
            rows={tool.rows.slice(1, 4)}
            theirsLabel={tool.tool}
            oursLabel="Ours"
          />
        </Specimen>

        <Specimen name="ExampleCard (feature, plain)">
          {EXAMPLES[0] ? <ExampleCard example={EXAMPLES[0]} feature /> : null}
          <ul className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {EXAMPLES.slice(1, 4).map((example) => (
              <li key={example.slug} className="min-w-0">
                <ExampleCard example={example} />
              </li>
            ))}
          </ul>
        </Specimen>

        <Specimen name="PostLead, PostRow">
          {lead ? <PostLead post={lead} headingLevel={3} /> : null}
          <div className="mt-8">
            {rows.slice(0, 2).map((post) => (
              <PostRow key={post.slug} post={post} />
            ))}
          </div>
        </Specimen>

        <Specimen name="NewsletterForm (light, dark)">
          <div className="grid gap-6 lg:grid-cols-2">
            <NewsletterForm />
            <div className="rounded-xl bg-ink p-6">
              <NewsletterForm dark />
            </div>
          </div>
        </Specimen>

        <Specimen name="BrowserFrame, Zoomable, VideoPlayer">
          <div className="grid gap-8 lg:grid-cols-2">
            <Zoomable label="A framed picture">
              <BrowserFrame>
                <div className="grid h-48 place-items-center text-gray-400">Picture</div>
              </BrowserFrame>
            </Zoomable>
            <VideoPlayer
              video={{ title: 'Product tour', length: '', src: null }}
              chapters={[{ at: 0, title: 'Intro' }]}
            />
          </div>
        </Specimen>

        <Specimen name="LogoTile">
          <div className="grid gap-4 sm:grid-cols-3">
            <LogoTile name="PostgreSQL" kind="Relational database" icon="database" />
          </div>
        </Specimen>

        <Specimen name="Prose, OnThisPage, BackToTop">
          <OnThisPage anchors={[{ id: 'kit-prose', label: 'A section' }]} />
          <Prose className="mt-6">
            <h2 id="kit-prose">A section</h2>
            <p>Long text at 16 px with a 1.7 line height, about 680 px wide.</p>
          </Prose>
          <BackToTop className="mt-6" />
        </Specimen>

        <Specimen name="Product sketches">
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {MOCKS.map((name) => (
              <ProductMock key={name} name={name} />
            ))}
          </div>
        </Specimen>
      </Container>

      {TONES.map((tone) => (
        <Band key={tone} tone={tone} label={`Band, ${tone}`} className="py-12! sm:py-14!">
          <SectionHeading eyebrow="Band" title={`tone="${tone}"`} dark={tone === 'ink'} />
        </Band>
      ))}
    </>
  );
}
