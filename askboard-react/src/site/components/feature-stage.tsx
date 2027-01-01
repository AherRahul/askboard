/**
 * The board under each feature page's headline: the feature acted out as a few answers pinned on a board,
 * instead of a screenshot in a browser window.
 *
 * Each feature gets its own arrangement on a 12-column board (a stack on phones):
 * - Ask AI: the ask bar typing a question, the answer with its chart, the SQL it ran, and what it leaned on.
 * - AI connectors: the AI client's chat, the connection as the workspace sees it, and the clients with set-up
 *   steps.
 * - Row and column security: the rule, then one dataset as two different people see it.
 * - Alerts & digests: the alert form, where it lands, and a digest's timetable.
 * - SQL and Python: the SQL editor, the Python editor, and what happens to the result.
 *
 * Everything on the board is example data and the board says so. The sketches are images with a description
 * (mocks.tsx); the tiles' own text is plain text, so it reads in order.
 */
import clsx from 'clsx';
import { ArrowRight, AtSign, Hash, Mail, MessageCircle } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import type { FeatureSlug } from '../content/features';
import { MCP_CLIENTS } from '../content/facts';
import { AskBar, BoardTile } from './brand';
import { useTypedQuestions } from './use-typed-questions';
import { MockSketch } from './mocks';
import { PreviewBarChart } from './product-preview/preview-charts';
import { IPreviewExample } from './product-preview/preview-examples';

// ── The board ───────────────────────────────────────────────────────────────────────────────────

/** The board itself: a frosted panel with a top strip (what it shows, and "Example data"). */
function Board({ label, children, className }: { label: string; children: ReactNode; className?: string }): ReactElement {
  return (
    <div
      className={clsx(
        'rounded-[1.6rem] border border-ink/10 bg-white/70 p-3 shadow-xl backdrop-blur-sm sm:p-5',
        className
      )}
    >
      <div className="flex items-center justify-between gap-3 px-1 pb-3">
        <span className="min-w-0 truncate rounded-full bg-paper px-3 py-1 text-xs font-medium text-gray-600">
          {label}
        </span>
        <span className="flex-none font-mono text-[0.66rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
          Example data
        </span>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-12">{children}</div>
    </div>
  );
}

/** A small pill inside a tile (a role, a channel, a toolset). `on` marks the chosen ones. */
function Pill({ children, on = false }: { children: ReactNode; on?: boolean }): ReactElement {
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium',
        on ? 'border-ink bg-ink text-white' : 'border-ink/15 bg-white text-gray-600'
      )}
    >
      {children}
    </span>
  );
}

/** Monospace code on ink that wraps instead of running off a phone screen. */
function CodeBlock({ children }: { children: ReactNode }): ReactElement {
  return (
    <pre className="rounded-lg bg-ink px-4 py-3 font-mono text-[0.75rem] leading-relaxed whitespace-pre-wrap text-white/90 [overflow-wrap:anywhere]">
      {children}
    </pre>
  );
}

const kw = (text: string): ReactElement => <span className="text-blue-300">{text}</span>;

// ── Ask AI ──────────────────────────────────────────────────────────────────────────────────────

const CATEGORY_QUESTION = 'Which product categories brought in the most revenue last quarter?';

const CATEGORIES: IPreviewExample = {
  kind: 'bar',
  chip: 'Revenue by category',
  question: CATEGORY_QUESTION,
  sql: '',
  title: 'Revenue by category, last quarter',
  points: [
    { label: 'Skincare', value: 38 },
    { label: 'Haircare', value: 24 },
    { label: 'Bath', value: 17 },
    { label: 'Fragrance', value: 13 },
    { label: 'Gifts', value: 8 }
  ],
  format: (value) => `${value}%`,
  scale: { max: 40, ticks: [0, 10, 20, 30, 40] }
};

function InsightStage(): ReactElement {
  const questions = [CATEGORY_QUESTION];
  const { text, done } = useTypedQuestions(questions, { holdMs: 5000 });
  return (
    <Board label="Ask AI · shop_db">
      <div className="min-w-0 md:col-span-12">
        <AskBar text={text} fullQuestion={CATEGORY_QUESTION} done={done} />
      </div>
      <BoardTile caption="The answer" className="md:col-span-7">
        <p className="font-brand text-[1.15rem] leading-snug font-semibold text-ink">
          Skincare leads with 38% of revenue, then Haircare at 24%.
        </p>
        <div className="mt-3">
          <PreviewBarChart example={CATEGORIES} />
        </div>
      </BoardTile>
      <div className="grid min-w-0 gap-4 md:col-span-5">
        <BoardTile caption="The SQL it ran">
          <CodeBlock>
            {kw('SELECT')} category, {kw('SUM')}(revenue) {kw('AS')} revenue{'\n'}
            {kw('FROM')} orders{'\n'}
            {kw('WHERE')} quarter = {"'2026-Q3'"}{'\n'}
            {kw('GROUP BY')} category {kw('ORDER BY')} revenue {kw('DESC')}
          </CodeBlock>
        </BoardTile>
        <BoardTile caption="What it leaned on">
          <ul className="space-y-2 text-sm text-gray-700">
            <li className="flex gap-2">
              <span className="font-mono text-xs font-semibold text-gray-500">DATASET</span> orders, which you may read
            </li>
            <li className="flex gap-2">
              <span className="font-mono text-xs font-semibold text-gray-500">COLUMN</span> revenue: net of refunds
            </li>
            <li className="flex gap-2">
              <span className="font-mono text-xs font-semibold text-gray-500">RULES</span> yours, applied
            </li>
          </ul>
        </BoardTile>
      </div>
    </Board>
  );
}

// ── AI connectors (MCP) ─────────────────────────────────────────────────────────────────────────

function McpStage(): ReactElement {
  return (
    <Board label="AI connectors · your workspace">
      <BoardTile caption="In the AI client" className="md:col-span-7">
        <MockSketch name="mcp" flush />
      </BoardTile>
      <div className="grid min-w-0 gap-4 md:col-span-5">
        <BoardTile caption="The connection">
          <p className="flex items-center gap-2 text-sm text-gray-700">
            <AtSign className="h-4 w-4 flex-none text-blue-600" aria-hidden="true" />
            <span className="min-w-0 truncate">Acting as priya@acme.test</span>
          </p>
          <p className="mt-4 font-mono text-[0.7rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">
            Access level
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Pill on>Read</Pill>
            <Pill>Write</Pill>
            <Pill>Admin</Pill>
          </div>
          <p className="mt-4 font-mono text-[0.7rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">
            Toolsets
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Pill on>Core</Pill>
            <Pill on>Charts</Pill>
            <Pill on>Boards</Pill>
            <Pill on>Schedules</Pill>
            <Pill>+7 more</Pill>
          </div>
        </BoardTile>
        <BoardTile caption="Set-up steps for">
          <div className="flex flex-wrap gap-1.5">
            {MCP_CLIENTS.map((client) => (
              <Pill key={client}>{client}</Pill>
            ))}
          </div>
        </BoardTile>
      </div>
    </Board>
  );
}

// ── Row and column security ─────────────────────────────────────────────────────────────────────

const DEALS: [string, string, string, string][] = [
  ['Harbourview Finance', 'Europe', '₹40.2L', '31%'],
  ['Kestrel Foods', 'India', '₹26.6L', '24%'],
  ['Larkspur Textiles', 'Europe', '₹18.9L', '28%'],
  ['Bluepeak Health', 'India', '₹16.1L', '19%']
];

/** One person's view of the deals: the rows and columns their rules leave. */
function DealsView({ who, rows, showMargin }: { who: string; rows: typeof DEALS; showMargin: boolean }): ReactElement {
  return (
    <div className="min-w-0">
      <p className="text-sm font-semibold text-ink">{who}</p>
      <div className="mt-2 overflow-hidden rounded-lg border border-ink/10">
        <table className="w-full border-collapse text-left text-[0.75rem]">
          <thead>
            <tr className="bg-paper text-gray-500">
              <th className="px-2.5 py-1.5 font-semibold">account</th>
              <th className="px-2.5 py-1.5 font-semibold">amount</th>
              {showMargin ? <th className="px-2.5 py-1.5 font-semibold">margin</th> : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row[0]} className="border-t border-ink/[0.06]">
                <td className="max-w-0 truncate px-2.5 py-1.5 text-gray-800">{row[0]}</td>
                <td className="px-2.5 py-1.5 text-gray-800 tabular-nums">{row[2]}</td>
                {showMargin ? <td className="px-2.5 py-1.5 text-gray-800 tabular-nums">{row[3]}</td> : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RlsStage(): ReactElement {
  return (
    <Board label="Dataset · Won deals">
      <BoardTile caption="The rules" className="md:col-span-5">
        <p className="text-xs font-semibold text-gray-500">Row rule</p>
        <p className="mt-1 rounded-lg bg-paper px-3 py-2 font-mono text-sm text-ink">region = &apos;Europe&apos;</p>
        <p className="mt-4 text-xs font-semibold text-gray-500">Column rule</p>
        <p className="mt-1 rounded-lg bg-paper px-3 py-2 font-mono text-sm text-ink">hide margin</p>
        <p className="mt-4 text-xs font-semibold text-gray-500">Both apply to</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          <Pill on>Regional analyst</Pill>
        </div>
      </BoardTile>
      <BoardTile caption="One dataset, two people" className="md:col-span-7">
        <div className="grid gap-5 sm:grid-cols-2">
          <DealsView who="Sales lead sees" rows={DEALS} showMargin />
          <DealsView
            who="Regional analyst sees"
            rows={DEALS.filter((row) => row[1] === 'Europe')}
            showMargin={false}
          />
        </div>
        <p className="mt-4 text-sm text-gray-600">
          The same rules hold in every chart, download, public link and AI answer built on this dataset.
        </p>
      </BoardTile>
    </Board>
  );
}

// ── Alerts and digests ──────────────────────────────────────────────────────────────────────────

/** One delivery as it lands: the channel's icon, where, and the first line. */
function Delivery({ icon, where, line }: { icon: ReactNode; where: string; line: string }): ReactElement {
  return (
    <li className="flex min-w-0 gap-3 rounded-lg border border-ink/10 bg-paper px-3 py-2.5">
      <span className="grid h-8 w-8 flex-none place-items-center rounded-lg bg-ink text-white">{icon}</span>
      <span className="min-w-0">
        <span className="block truncate text-xs font-semibold text-gray-500">{where}</span>
        <span className="block text-sm text-ink">{line}</span>
      </span>
    </li>
  );
}

function AlertsStage(): ReactElement {
  return (
    <Board label="Chart · Revenue by month">
      <BoardTile caption="The alert" className="md:col-span-6">
        <MockSketch name="alert" flush />
      </BoardTile>
      <div className="grid min-w-0 gap-4 md:col-span-6">
        <BoardTile caption="Where it lands">
          <ul className="space-y-2">
            <Delivery
              icon={<Mail className="h-4 w-4" aria-hidden="true" />}
              where="Email · sales-leads@example.com"
              line="Revenue below target: 2,38,400 so far today"
            />
            <Delivery
              icon={<Hash className="h-4 w-4" aria-hidden="true" />}
              where="Slack · #sales"
              line="Revenue below target, with a link to the chart"
            />
          </ul>
        </BoardTile>
        <BoardTile caption="And a digest on a timetable">
          <p className="font-brand text-[1.05rem] font-semibold text-ink">Weekly sales overview</p>
          <p className="mt-1 flex items-center gap-1.5 text-sm text-gray-600">
            <MessageCircle className="h-4 w-4 flex-none text-gray-400" aria-hidden="true" />
            Mondays at 09:00 by email and WhatsApp, whether or not anything changed
          </p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            <Pill>CSV</Pill>
            <Pill on>PDF</Pill>
            <Pill>Image</Pill>
          </div>
        </BoardTile>
      </div>
    </Board>
  );
}

// ── SQL and Python ──────────────────────────────────────────────────────────────────────────────

function LabsStage(): ReactElement {
  const after = ['Save the result as a dataset', 'Chart it on a board', 'Ask about it in Ask AI'];
  return (
    <Board label="SQL and Python editors · sales_db">
      <BoardTile caption="SQL editor" className="md:col-span-6">
        <MockSketch name="sql" flush />
      </BoardTile>
      <BoardTile caption="Python editor" className="md:col-span-6">
        <MockSketch name="python" flush />
      </BoardTile>
      <BoardTile caption="Then" className="md:col-span-12">
        <ol className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
          {after.map((step, index) => (
            <li key={step} className="flex items-center gap-2">
              <span className="rounded-full border border-ink/15 bg-paper px-3 py-1 text-sm font-medium text-ink">
                {step}
              </span>
              {index < after.length - 1 ? (
                <ArrowRight className="hidden h-4 w-4 text-gray-400 sm:block" aria-hidden="true" />
              ) : null}
            </li>
          ))}
        </ol>
      </BoardTile>
    </Board>
  );
}

// ── The stage ───────────────────────────────────────────────────────────────────────────────────

const STAGES: Record<FeatureSlug, () => ReactElement> = {
  'insight-ai': InsightStage,
  mcp: McpStage,
  'row-level-security': RlsStage,
  'alerts-and-reports': AlertsStage,
  'sql-and-python': LabsStage
};

/** The feature's board. The figure is labelled as an example so nobody mistakes it for real figures. */
export function FeatureStage({ slug, className }: { slug: FeatureSlug; className?: string }): ReactElement {
  const Stage = STAGES[slug];
  return (
    <figure className={clsx('m-0 min-w-0', className)} aria-label="An example of the feature at work, on sample data">
      <Stage />
    </figure>
  );
}
