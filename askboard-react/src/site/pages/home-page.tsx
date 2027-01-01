/**
 * Home `/`: one story, "ask a question, get a board", told in eight bands.
 *
 * 1. Hero (paper with the board's dot grid): the headline and the buttons, then the live board (hero-board.tsx)
 *    where an ask bar types questions and the tile that answers each one lights up.
 * 2. Questions, not queries (white): two drifting rows of real questions, each tagged with the team that asks it.
 * 3. How it works (ink): four numbered moves, Connect, Ask, Check, Pin and share, each with a small artifact.
 * 4. What's inside (paper): a bento board of tiles of different sizes, each one a link to its feature.
 * 5. Permissions travel (white): pick who is asking and watch the same table answer differently.
 * 6. Plugs in (paper): drifting rows of databases and file types, and four big numbers.
 * 7. Pricing (white): one price for the team, with the calculator.
 * 8. Fair questions (paper): a sticky heading at the left, the FAQ at the right.
 *
 * The footer closes the page with its own call to action. The words are in content/home.ts.
 */
import clsx from 'clsx';
import { ArrowRight, Database, EyeOff, FileSpreadsheet, Lock, Sparkles } from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Accordion } from '../components/accordion';
import { Band, BoardTile, Drift, StatRow } from '../components/brand';
import { HeroBoard } from '../components/hero-board';
import { PriceCalculator } from '../components/price-calculator';
import {
  Accent,
  ArrowLink,
  ButtonLink,
  CheckList,
  Container,
  Eyebrow,
  PageTitle,
  RichText,
  SectionHeading,
  SiteLink,
  StartFreeButton
} from '../components/primitives';
import { DATABASES, FILE_TYPES } from '../content/facts';
import {
  ASKED,
  FAQ,
  FAQ_HEADING,
  GLANCE,
  HERO,
  INSIDE,
  IViewer,
  MOVES,
  PERMISSIONS,
  PLUGS,
  PRICE,
  QUESTION_ROWS
} from '../content/home';
import { PAGES } from '../content/pages';
import { siteHref } from '../content/site-config';
import { usePageMeta } from '../use-page-meta';

// ── 1. Hero ─────────────────────────────────────────────────────────────────────────────────────

function Hero(): ReactElement {
  return (
    <section aria-label="Introduction" className="dot-grid bg-paper pt-12 pb-20 sm:pt-16 sm:pb-24">
      <Container>
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:items-end lg:gap-14">
          <div className="min-w-0">
            <Eyebrow>{HERO.kicker}</Eyebrow>
            <PageTitle size="lg" accent={HERO.accent} className="mt-5">
              {HERO.title}
            </PageTitle>
          </div>
          <div className="min-w-0 lg:pb-2">
            <p className="text-lg leading-relaxed text-pretty text-gray-700">{HERO.lead}</p>
            <div className="mt-7 flex flex-col gap-3 sm:flex-row">
              <StartFreeButton size="lg" />
              <ButtonLink href="/examples" variant="outline" size="lg">
                Open a live board
              </ButtonLink>
            </div>
            <p className="mt-4 text-sm text-gray-500">{HERO.note}</p>
          </div>
        </div>
        <div className="mt-12 sm:mt-14">
          <HeroBoard />
        </div>
      </Container>
    </section>
  );
}

// ── 2. Questions, not queries ───────────────────────────────────────────────────────────────────

function QuestionChip({ team, question }: { team: string; question: string }): ReactElement {
  return (
    <span className="inline-flex flex-none items-center gap-2.5 rounded-full border border-ink/10 bg-paper py-2 pr-4 pl-2 text-[0.95rem] whitespace-nowrap text-ink">
      <span className="rounded-full bg-saffron-soft px-2.5 py-0.5 font-mono text-[0.66rem] font-semibold tracking-[0.12em] text-saffron-ink uppercase">
        {team}
      </span>
      {question}
    </span>
  );
}

function Asked(): ReactElement {
  return (
    <Band tone="white" labelledBy="asked" className="overflow-hidden">
      <SectionHeading id="asked" eyebrow={ASKED.kicker} title={ASKED.title} lead={ASKED.lead} />
      <div className="mt-12 space-y-3">
        {QUESTION_ROWS.map((row, index) => {
          const chips = (hidden: boolean): ReactNode =>
            row.map((item) => <QuestionChip key={`${hidden}-${item.question}`} {...item} />);
          return (
            <Drift
              key={row[0].question}
              label={index === 0 ? 'Example questions' : 'More example questions'}
              seconds={index === 0 ? 70 : 80}
              reverse={index === 1}
              copy={chips(true)}
            >
              {chips(false)}
            </Drift>
          );
        })}
      </div>
    </Band>
  );
}

// ── 3. How it works ─────────────────────────────────────────────────────────────────────────────

/** The small artifact beside each move. */
function MoveArtifact({ number }: { number: string }): ReactElement {
  if (number === '01') {
    return (
      <div className="flex flex-wrap gap-2">
        {DATABASES.slice(0, 4).map((source) => (
          <span key={source.name} className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-sm">
            <Database className="h-3.5 w-3.5 text-saffron" aria-hidden="true" />
            {source.name}
          </span>
        ))}
        <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-sm">
          <FileSpreadsheet className="h-3.5 w-3.5 text-saffron" aria-hidden="true" />
          CSV
        </span>
      </div>
    );
  }
  if (number === '02') {
    return (
      <div className="flex items-center gap-2.5 rounded-full border border-white/15 bg-white/[0.06] py-2 pr-2 pl-4 text-sm">
        <Sparkles className="h-4 w-4 flex-none text-saffron" aria-hidden="true" />
        <span className="min-w-0 flex-1 truncate text-white/85">Top 5 cities by repeat orders?</span>
        <span className="grid h-7 w-7 flex-none place-items-center rounded-full bg-saffron text-ink">
          <ArrowRight className="h-3.5 w-3.5 -rotate-90" aria-hidden="true" />
        </span>
      </div>
    );
  }
  if (number === '03') {
    return (
      <pre className="overflow-x-auto rounded-lg bg-black/30 px-4 py-3 font-mono text-[0.75rem] leading-relaxed text-white/80">
        <span className="text-saffron">SELECT</span> city, COUNT(*) AS repeat_orders{'\n'}
        <span className="text-saffron">FROM</span> orders <span className="text-saffron">WHERE</span> is_repeat{'\n'}
        <span className="text-saffron">GROUP BY</span> city <span className="text-saffron">LIMIT</span> 5
      </pre>
    );
  }
  return (
    <div className="flex flex-wrap gap-2">
      {['Board link', 'Embed', 'PDF', 'Email', 'Slack', 'WhatsApp'].map((way) => (
        <span key={way} className="rounded-full border border-white/15 px-3 py-1 text-sm text-white/85">
          {way}
        </span>
      ))}
    </div>
  );
}

function Moves(): ReactElement {
  return (
    <Band tone="ink" labelledBy="moves" className="dot-grid-dark">
      <SectionHeading id="moves" eyebrow={MOVES.kicker} title={MOVES.title} lead={MOVES.lead} dark />
      <ol className="mt-14 border-t border-white/10">
        {MOVES.items.map((move) => (
          <li
            key={move.number}
            className="grid gap-5 border-b border-white/10 py-9 lg:grid-cols-[7rem_minmax(0,1fr)_minmax(0,1.05fr)] lg:items-center lg:gap-10"
          >
            <span aria-hidden="true" className="font-brand text-[3.4rem] leading-none font-bold text-saffron/90">
              {move.number}
            </span>
            <div className="min-w-0">
              <h3 className="font-brand text-[1.7rem] font-semibold">
                <span className="sr-only">Step {Number(move.number)}: </span>
                {move.title}
              </h3>
              <p className="mt-2 max-w-[480px] leading-relaxed text-white/70">{move.text}</p>
              <ArrowLink href={move.link.href} dark className="mt-4">
                {move.link.label}
              </ArrowLink>
            </div>
            <div className="min-w-0">
              <MoveArtifact number={move.number} />
            </div>
          </li>
        ))}
      </ol>
    </Band>
  );
}

// ── 4. What's inside ────────────────────────────────────────────────────────────────────────────

/** One tile of the bento board: the whole tile is the link (its title names it). */
function InsideTile({
  title,
  text,
  href,
  className,
  dark = false,
  children
}: {
  title: string;
  text: string;
  href: string;
  className?: string;
  dark?: boolean;
  children?: ReactNode;
}): ReactElement {
  return (
    <article
      className={clsx(
        'group relative flex min-w-0 flex-col rounded-xl border p-6 transition-[box-shadow,transform] hover:shadow-lg motion-safe:hover:-translate-y-0.5',
        dark ? 'border-white/10 bg-ink text-white' : 'border-ink/10 bg-white text-ink',
        className
      )}
    >
      {children ? <div className="mb-6 min-w-0">{children}</div> : null}
      <div className="mt-auto">
        <h3 className="font-brand text-[1.3rem] leading-snug font-semibold">
          <SiteLink
            href={href}
            className="outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-2 focus-visible:after:ring-ink"
          >
            {title}
          </SiteLink>
        </h3>
        <p className={clsx('mt-2 text-[0.95rem] leading-relaxed', dark ? 'text-white/70' : 'text-gray-600')}>{text}</p>
        <span
          aria-hidden="true"
          className={clsx(
            'mt-4 inline-flex items-center gap-1 text-sm font-semibold underline decoration-saffron decoration-2 underline-offset-4',
            dark ? 'text-white' : 'text-ink'
          )}
        >
          Learn more
          <ArrowRight className="h-3.5 w-3.5 transition-transform motion-safe:group-hover:translate-x-0.5" />
        </span>
      </div>
    </article>
  );
}

function Inside(): ReactElement {
  const { ai, mcp, alerts, sql, python, charts, sharing, workflows } = INSIDE;
  return (
    <Band tone="paper" labelledBy="inside">
      <SectionHeading id="inside" eyebrow={INSIDE.kicker} title={INSIDE.title} lead={INSIDE.lead} />
      <div className="mt-14 grid gap-4 md:grid-cols-6">
        {/* the big ink tile: a question, its answer and the SQL chip */}
        <InsideTile {...ai} dark className="md:col-span-4 md:row-span-2">
          <div className="space-y-3">
            <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-blue-600 px-4 py-2.5 text-[0.95rem]">
              {ai.question}
            </p>
            <div className="max-w-[90%] rounded-2xl rounded-bl-md bg-white/[0.08] px-4 py-3">
              <p className="text-[0.95rem] leading-relaxed text-white/90">{ai.answer}</p>
              <p className="mt-2 flex flex-wrap gap-2 text-xs">
                <span className="rounded bg-saffron px-1.5 py-px font-mono font-semibold text-ink">SQL</span>
                <span className="rounded bg-white/10 px-1.5 py-px text-white/75">dataset: sales_lines</span>
                <span className="rounded bg-white/10 px-1.5 py-px text-white/75">2 queries, 9 rows</span>
              </p>
            </div>
            {/* the chart that came with the answer: profit by product line, losses to the left */}
            <div
              role="img"
              aria-label="Profit by product line last month: Electronics 3.1 lakh, Home 1.8 lakh, Fashion 1.1 lakh, Toys minus 40 thousand, Outdoor minus 1.2 lakh. Example data."
              className="max-w-[90%] rounded-2xl bg-white/[0.04] px-4 py-4"
            >
              {[
                { label: 'Electronics', value: 3.1, text: '₹3.1L' },
                { label: 'Home', value: 1.8, text: '₹1.8L' },
                { label: 'Fashion', value: 1.1, text: '₹1.1L' },
                { label: 'Toys', value: -0.4, text: '-₹40k' },
                { label: 'Outdoor', value: -1.2, text: '-₹1.2L' }
              ].map((line) => (
                <div
                  key={line.label}
                  aria-hidden="true"
                  className="grid grid-cols-[5.5rem_minmax(0,1fr)_minmax(0,2fr)_3.5rem] items-center gap-2 py-1 text-xs"
                >
                  <span className="truncate text-white/70">{line.label}</span>
                  {/* losses grow left from the zero line, profits grow right */}
                  <span className="flex justify-end">
                    {line.value < 0 ? (
                      <span className="h-2.5 rounded-l-sm bg-red-500" style={{ width: `${(-line.value / 1.2) * 100}%` }} />
                    ) : null}
                  </span>
                  <span className="flex border-l border-white/25">
                    {line.value > 0 ? (
                      <span className="h-2.5 rounded-r-sm bg-blue-400" style={{ width: `${(line.value / 3.1) * 100}%` }} />
                    ) : null}
                  </span>
                  <span className={clsx('text-right tabular-nums', line.value < 0 ? 'text-red-200' : 'text-white/80')}>
                    {line.text}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </InsideTile>
        <InsideTile {...mcp} className="md:col-span-2">
          <div className="flex flex-wrap gap-2">
            {['Claude', 'ChatGPT', 'Gemini'].map((client) => (
              <span key={client} className="rounded-full bg-paper-deep px-3 py-1 text-sm font-semibold">
                {client}
              </span>
            ))}
          </div>
        </InsideTile>
        <InsideTile title={alerts.title} text={alerts.text} href={alerts.href} className="md:col-span-2">
          <div className="rounded-xl bg-paper-deep px-3.5 py-2.5 text-sm leading-snug text-gray-800">
            <span className="block font-mono text-[0.66rem] font-semibold tracking-[0.12em] text-saffron-ink uppercase">
              WhatsApp · 09:02
            </span>
            {alerts.message}
          </div>
        </InsideTile>
        <InsideTile {...sql} className="md:col-span-2">
          <pre className="overflow-x-auto rounded-lg bg-paper px-3 py-2.5 font-mono text-[0.72rem] leading-relaxed text-gray-700">
            <span className="text-blue-600">SELECT</span> city, SUM(total){'\n'}
            <span className="text-blue-600">FROM</span> orders{'\n'}
            <span className="text-blue-600">GROUP BY</span> city;
          </pre>
        </InsideTile>
        <InsideTile {...python} className="md:col-span-2">
          <pre className="overflow-x-auto rounded-lg bg-paper px-3 py-2.5 font-mono text-[0.72rem] leading-relaxed text-gray-700">
            df = tables[<span className="text-saffron-ink">&quot;orders&quot;</span>]{'\n'}
            df.groupby(<span className="text-saffron-ink">&quot;city&quot;</span>).total{'\n'}
            {'  '}.sum().nlargest(5)
          </pre>
        </InsideTile>
        <InsideTile {...charts} className="md:col-span-2">
          {/* a tiny bar glyph */}
          <div aria-hidden="true" className="flex h-14 items-end gap-1.5">
            {[40, 62, 48, 80, 70, 96, 58].map((height, index) => (
              <span
                key={index}
                className={clsx('w-full rounded-t-sm', index === 5 ? 'bg-blue-600' : 'bg-ink/15')}
                style={{ height: `${height}%` }}
              />
            ))}
          </div>
        </InsideTile>
        <InsideTile {...sharing} className="md:col-span-3">
          <div className="flex flex-wrap gap-2">
            {['Public link', 'Embed', 'TV mode', 'PDF', 'Scheduled email'].map((way) => (
              <span key={way} className="rounded-full border border-ink/10 px-3 py-1 text-sm">
                {way}
              </span>
            ))}
          </div>
        </InsideTile>
        <InsideTile {...workflows} className="md:col-span-3">
          <div aria-hidden="true" className="flex items-center gap-2 text-sm font-semibold">
            {['Fetch', 'Clean', 'Python', 'Send'].map((step, index) => (
              <span key={step} className="flex min-w-0 items-center gap-2">
                {index > 0 ? <span className="h-px w-4 flex-none bg-ink/30 sm:w-6" /> : null}
                <span className="truncate rounded-lg border border-ink/15 bg-paper px-2.5 py-1">{step}</span>
              </span>
            ))}
          </div>
        </InsideTile>
      </div>
    </Band>
  );
}

// ── 5. Permissions travel ───────────────────────────────────────────────────────────────────────

function PermissionsDemo(): ReactElement {
  const [viewer, setViewer] = useState<IViewer>(PERMISSIONS.viewers[0]);
  const rows = PERMISSIONS.rows.filter((row) => viewer.regions === null || viewer.regions.includes(row.region));

  return (
    <BoardTile caption="Asking as" className="p-6 sm:p-7">
      <div role="group" aria-label="Who is asking" className="grid gap-2 sm:grid-cols-3">
        {PERMISSIONS.viewers.map((option) => {
          const selected = option.key === viewer.key;
          return (
            <button
              key={option.key}
              type="button"
              aria-pressed={selected}
              onClick={() => setViewer(option)}
              className={clsx(
                'rounded-lg border px-3 py-2.5 text-left transition-colors',
                'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
                selected ? 'border-ink bg-ink text-white' : 'border-ink/12 bg-white text-ink hover:border-ink/35'
              )}
            >
              <span className="block text-sm font-semibold">{option.name}</span>
              <span className={clsx('block text-xs', selected ? 'text-white/65' : 'text-gray-500')}>{option.role}</span>
            </button>
          );
        })}
      </div>

      <p className="mt-6 flex items-center gap-2 text-[0.95rem] font-semibold text-ink">
        <Sparkles className="h-4 w-4 flex-none text-saffron-ink" aria-hidden="true" />
        {PERMISSIONS.question}
      </p>

      <div aria-live="polite" className="mt-4">
        <table className="w-full text-left text-[0.95rem]">
          <caption className="sr-only">
            Revenue by region as {viewer.name} sees it. {viewer.rule}
          </caption>
          <thead>
            <tr className="border-b border-ink/10 font-mono text-[0.68rem] tracking-[0.12em] text-gray-500 uppercase">
              <th scope="col" className="py-2 font-semibold">
                Region
              </th>
              <th scope="col" className="py-2 text-right font-semibold">
                Revenue
              </th>
              <th scope="col" className="py-2 text-right font-semibold">
                Margin
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.region} className="border-b border-ink/5 motion-safe:animate-[site-pin_0.3s_ease-out]">
                <td className="py-2.5 font-medium">{row.region}</td>
                <td className="py-2.5 text-right tabular-nums">{row.revenue}</td>
                <td className="py-2.5 text-right tabular-nums">
                  {viewer.seesMargin ? (
                    row.margin
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-paper-deep px-2 py-0.5 text-xs text-gray-600">
                      <EyeOff className="h-3 w-3" aria-hidden="true" />
                      hidden
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-4 flex items-start gap-2 text-sm text-gray-600">
          <Lock className="mt-0.5 h-3.5 w-3.5 flex-none text-saffron-ink" aria-hidden="true" />
          {viewer.rule}
        </p>
      </div>
    </BoardTile>
  );
}

function Permissions(): ReactElement {
  return (
    <Band tone="white" labelledBy="permissions">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:items-center lg:gap-16">
        <div className="min-w-0">
          <SectionHeading
            id="permissions"
            align="left"
            eyebrow={PERMISSIONS.kicker}
            title={
              <>
                {PERMISSIONS.title} <Accent>{PERMISSIONS.accent}</Accent>
              </>
            }
            lead={PERMISSIONS.lead}
          />
          <p className="mt-6 max-w-[560px] text-[0.98rem] leading-relaxed text-gray-600">{PERMISSIONS.after}</p>
          <ArrowLink href={PERMISSIONS.link.href} className="mt-6">
            {PERMISSIONS.link.label}
          </ArrowLink>
        </div>
        <PermissionsDemo />
      </div>
    </Band>
  );
}

// ── 6. Plugs in ─────────────────────────────────────────────────────────────────────────────────

function SourceChip({ name, file = false }: { name: string; file?: boolean }): ReactElement {
  const Icon = file ? FileSpreadsheet : Database;
  return (
    <span className="inline-flex flex-none items-center gap-2 rounded-xl border border-ink/10 bg-white px-4 py-3 font-medium whitespace-nowrap text-ink">
      <Icon className="h-4 w-4 text-ink/70" aria-hidden="true" />
      {name}
    </span>
  );
}

function Plugs(): ReactElement {
  const sources = (hidden: boolean): ReactNode => [
    ...DATABASES.map((source) => <SourceChip key={`${hidden}-${source.name}`} name={source.name} />),
    ...FILE_TYPES.map((type) => <SourceChip key={`${hidden}-${type}`} name={`${type} file`} file />)
  ];
  return (
    <Band tone="paper" labelledBy="plugs" className="overflow-hidden">
      <SectionHeading id="plugs" eyebrow={PLUGS.kicker} title={PLUGS.title} lead={PLUGS.lead} />
      <Drift label="Databases, warehouses and files it connects to" seconds={55} copy={sources(true)} className="mt-12">
        {sources(false)}
      </Drift>
      <StatRow items={PLUGS.stats} className="mt-16" />
    </Band>
  );
}

// ── 7. Pricing ──────────────────────────────────────────────────────────────────────────────────

function Price(): ReactElement {
  return (
    <Band tone="white" labelledBy="price">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:items-center lg:gap-16">
        <div className="min-w-0">
          <SectionHeading
            id="price"
            align="left"
            eyebrow={PRICE.kicker}
            title={
              <>
                {PRICE.title} <Accent>{PRICE.accent}</Accent>
              </>
            }
            lead={PRICE.lead}
          />
          <CheckList items={PRICE.points} className="mt-7" />
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <ButtonLink href="/pricing" variant="ink" size="lg" arrow>
              See plans and prices
            </ButtonLink>
            <StartFreeButton size="lg" variant="outline" arrow={false} />
          </div>
        </div>
        <PriceCalculator />
      </div>
    </Band>
  );
}

// ── 8. Fair questions ───────────────────────────────────────────────────────────────────────────

function Faq(): ReactElement {
  return (
    <Band tone="paper" labelledBy="faq">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-16">
        <div className="min-w-0 lg:sticky lg:top-28 lg:self-start">
          <Eyebrow>{FAQ_HEADING.kicker}</Eyebrow>
          <h2
            id="faq"
            className="mt-4 font-brand text-[2rem] leading-[1.06] font-bold tracking-[-0.02em] text-ink sm:text-[2.75rem]"
          >
            {FAQ_HEADING.title}
          </h2>
          <p className="mt-4 text-[1.0625rem] leading-relaxed text-gray-600">
            <RichText text={FAQ_HEADING.lead} />
          </p>
        </div>
        <Accordion items={FAQ} className="min-w-0" />
      </div>
    </Band>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function HomePage(): ReactElement {
  usePageMeta({
    ...PAGES.home,
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: PRODUCT_NAME,
      url: siteHref('/'),
      applicationCategory: 'BusinessApplication',
      operatingSystem: 'Web browser',
      description: PAGES.home.description,
      featureList: GLANCE.map((row) => `${row.label}: ${row.value}`)
    }
  });
  return (
    <>
      <Hero />
      <Asked />
      <Moves />
      <Inside />
      <Permissions />
      <Plugs />
      <Price />
      <Faq />
    </>
  );
}
