/**
 * Product pictures drawn in HTML: small sketches of our own screens (the connector picker, a board, the
 * alert form, the SQL editor, the Python editor, an automation, an AI client using our MCP server, a row rule, the role editor,
 * an approval). They show only things our build really has, with made-up sample numbers, and each is one image
 * to assistive technology (role="img" with a description).
 *
 * They wear the website's look around the product's own colours: ink hairlines and paper fills, titles in the
 * heading face, code on ink, while the app's cobalt stays on its buttons, bars and selected chips (that part is
 * what the product really looks like).
 *
 * Two ways to show one:
 * - ProductMock: the sketch in a browser window (or bare in a bordered box with `framed={false}`).
 * - MockSketch: the bare sketch with no frame and no border, for a picture pinned inside a BoardTile.
 */
import clsx from 'clsx';
import { CircleCheck, Play, Search, Sparkles } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { DATABASES } from '../content/facts';
import { BrowserFrame } from './browser-frame';

export type MockName =
  | 'connect'
  | 'ask'
  | 'dashboard'
  | 'alert'
  | 'workflow'
  | 'sql'
  | 'python'
  | 'mcp'
  | 'rls'
  | 'role'
  | 'approval'
  | 'spreadsheet';

/** What each sketch shows, for screen readers. */
const MOCK_LABELS: Record<MockName, string> = {
  connect: 'The Add a source dialog, with relational databases, cloud warehouses and file uploads to pick from.',
  ask: 'Ask AI answering a question with a bar chart and the SQL it ran.',
  dashboard: 'A board with four KPI cards, a monthly trend and a breakdown by region.',
  alert: 'The New alert form: a condition on revenue, a daily check, and email, Slack and WhatsApp delivery.',
  workflow: 'An automation on the canvas: read with SQL, filter, transform with Python, then save a dataset.',
  sql: 'The SQL editor with a query and its result table under it.',
  python: 'The Python editor running pandas on a staged SQL result, with the output table.',
  mcp: 'An AI client calling the MCP server as the signed-in member and showing the answer.',
  rls: 'A row rule, region equals Europe, applied to the Regional analyst role; other regions are hidden.',
  role: 'The role editor: a custom role with read, manage and export rights chosen module by module.',
  approval:
    'An Approve AI action card: an AI client wants to send a digest to a colleague, and the action is on hold until someone approves it.',
  spreadsheet: 'A query typed by hand and a spreadsheet full of broken totals, the way many reports are made today.'
};

// ── Small parts ─────────────────────────────────────────────────────────────────────────────────

function Bars({
  values,
  className,
  tone = 'blue'
}: {
  values: number[];
  className?: string;
  tone?: 'blue' | 'highlight';
}): ReactElement {
  const max = Math.max(...values);
  return (
    <div className={clsx('flex items-end gap-1.5', className)}>
      {values.map((value, index) => (
        <span
          key={index}
          className={clsx('flex-1 rounded-t-[3px]', tone === 'blue' ? 'bg-blue-600' : 'bg-blue-300')}
          style={{ height: `${Math.round((value / max) * 100)}%` }}
        />
      ))}
    </div>
  );
}

function Kpi({ label, value, change }: { label: string; value: string; change: string }): ReactElement {
  return (
    <div className="rounded-md border border-ink/10 bg-white p-2.5">
      <p className="text-[0.625rem] text-gray-500">{label}</p>
      <p className="mt-0.5 font-brand text-[0.95rem] font-extrabold text-ink">{value}</p>
      <p className="text-[0.5625rem] font-semibold text-green-600">{change}</p>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }): ReactElement {
  return (
    <div>
      <p className="text-[0.625rem] font-semibold text-gray-600">{label}</p>
      <div className="mt-1 rounded-md border border-ink/10 bg-white px-2 py-1.5 text-[0.6875rem] text-gray-800">
        {children}
      </div>
    </div>
  );
}

function Chip({ children, on = false }: { children: ReactNode; on?: boolean }): ReactElement {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[0.625rem] font-semibold',
        on ? 'border-blue-200 bg-blue-50 text-blue-700' : 'border-ink/10 bg-white text-gray-500'
      )}
    >
      {on ? <CircleCheck className="h-2.5 w-2.5" /> : null}
      {children}
    </span>
  );
}

function MiniTable({ head, rows, dim = [] }: { head: string[]; rows: string[][]; dim?: number[] }): ReactElement {
  return (
    <table className="w-full border-collapse text-left text-[0.625rem]">
      <thead>
        <tr className="bg-paper text-gray-500">
          {head.map((cell) => (
            <th key={cell} className="px-2 py-1 font-semibold">
              {cell}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr
            key={index}
            className={clsx('border-t border-ink/[0.06]', dim.includes(index) && 'opacity-30 line-through')}
          >
            {row.map((cell, column) => (
              <td key={column} className="px-2 py-1 text-gray-800 tabular-nums">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Code({ children }: { children: ReactNode }): ReactElement {
  return (
    <pre className="overflow-hidden rounded-md bg-ink px-3 py-2.5 font-mono text-[0.625rem] leading-relaxed whitespace-pre text-gray-100">
      {children}
    </pre>
  );
}

const kw = (text: string): ReactElement => <span className="text-blue-300">{text}</span>;
const str = (text: string): ReactElement => <span className="text-saffron">{text}</span>;

// ── The sketches ────────────────────────────────────────────────────────────────────────────────

function ConnectSketch(): ReactElement {
  const groups: [string, string[]][] = [
    ['Relational databases', DATABASES.filter((d) => d.kind === 'Relational database').map((d) => d.name)],
    ['Cloud data warehouses', DATABASES.filter((d) => d.kind === 'Cloud data warehouse').map((d) => d.name)],
    ['Files', ['CSV', 'Excel (.xlsx)', 'JSON', 'Parquet', 'SQLite']]
  ];
  return (
    <div className="space-y-2.5 p-4">
      <p className="font-brand text-sm font-bold text-ink">Add a source</p>
      <div className="flex items-center gap-2 rounded-md border border-ink/10 px-2 py-1.5 text-[0.6875rem] text-gray-400">
        <Search className="h-3 w-3" /> Search sources...
      </div>
      {groups.map(([title, names]) => (
        <div key={title}>
          <p className="text-[0.5625rem] font-bold tracking-wider text-gray-500 uppercase">{title}</p>
          <div className="mt-1 grid grid-cols-3 gap-1.5">
            {names.slice(0, 6).map((name) => (
              <span
                key={name}
                className="truncate rounded-md border border-ink/10 bg-white px-2 py-1.5 text-[0.625rem] font-semibold text-gray-800"
              >
                {name}
              </span>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function AskSketch(): ReactElement {
  return (
    <div className="space-y-2.5 p-4">
      <div className="ml-auto w-fit max-w-[85%] rounded-lg bg-blue-600 px-3 py-1.5 text-[0.6875rem] text-white">
        Which product categories brought in the most revenue last quarter?
      </div>
      <div className="rounded-lg border border-ink/10 bg-white p-3">
        <p className="flex items-center gap-1.5 text-[0.6875rem] font-semibold text-ink">
          <Sparkles className="h-3 w-3 text-blue-600" /> Skincare leads with 38% of revenue, then Haircare.
        </p>
        <Bars values={[38, 24, 17, 13, 8]} className="mt-3 h-20" />
        <div className="mt-1 grid grid-cols-5 text-center text-[0.5625rem] text-gray-500">
          <span>Skincare</span>
          <span>Haircare</span>
          <span>Bath</span>
          <span>Fragrance</span>
          <span>Gifts</span>
        </div>
        <p className="mt-2 rounded bg-paper px-2 py-1 font-mono text-[0.5625rem] text-gray-600">
          SELECT category, SUM(revenue) ... GROUP BY category
        </p>
      </div>
      <div className="rounded-md border border-ink/10 px-2 py-1.5 text-[0.6875rem] text-gray-400">
        Ask about your data...
      </div>
    </div>
  );
}

function DashboardSketch(): ReactElement {
  return (
    <div className="space-y-2 bg-paper p-3">
      <p className="font-brand text-sm font-bold text-ink">Sales overview</p>
      <div className="grid grid-cols-4 gap-2">
        <Kpi label="Revenue" value="₹12.4L" change="+20.4%" />
        <Kpi label="Orders" value="1,176" change="+22.6%" />
        <Kpi label="Avg order" value="₹1,056" change="+1.8%" />
        <Kpi label="Return rate" value="5.8%" change="-0.4 pts" />
      </div>
      <div className="grid grid-cols-[2fr_1fr] gap-2">
        <div className="rounded-md border border-ink/10 bg-white p-2.5">
          <p className="text-[0.625rem] font-semibold text-gray-700">Revenue by month</p>
          <Bars values={[30, 34, 31, 38, 41, 39, 46, 52, 49, 61, 72, 58]} className="mt-2 h-20" />
        </div>
        <div className="rounded-md border border-ink/10 bg-white p-2.5">
          <p className="text-[0.625rem] font-semibold text-gray-700">By region</p>
          <div className="mt-2 space-y-1.5">
            {[92, 70, 55, 38].map((width, index) => (
              <span key={index} className="block h-2.5 rounded-sm bg-blue-600" style={{ width: `${width}%` }} />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function AlertSketch(): ReactElement {
  return (
    <div className="space-y-2.5 p-4">
      <p className="font-brand text-sm font-bold text-ink">New alert</p>
      <Field label="Name">Revenue below target</Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Watch">Revenue by month</Field>
        <Field label="Check">Every day, 09:00</Field>
      </div>
      <Field label="Condition">
        <span className="font-mono">revenue &lt; 250000</span>
      </Field>
      <div>
        <p className="text-[0.625rem] font-semibold text-gray-600">Send to</p>
        <div className="mt-1 flex gap-1.5">
          <Chip on>Email</Chip>
          <Chip on>Slack</Chip>
          <Chip>WhatsApp</Chip>
        </div>
      </div>
      <div className="flex gap-2 pt-1">
        <span className="rounded-md border border-ink/10 px-2 py-1 text-[0.625rem] font-semibold text-gray-700">
          Check against the data
        </span>
        <span className="rounded-md bg-blue-600 px-2 py-1 text-[0.625rem] font-semibold text-white">Create alert</span>
      </div>
    </div>
  );
}

function WorkflowSketch(): ReactElement {
  const nodes = ['SQL source', 'Filter', 'Python', 'Save dataset'];
  return (
    <div className="space-y-3 bg-paper p-4">
      <p className="font-brand text-sm font-bold text-ink">Weekly stock refresh</p>
      <div className="flex items-center gap-1.5">
        {nodes.map((node, index) => (
          <div key={node} className="flex flex-1 items-center gap-1.5">
            <span className="flex-1 rounded-md border border-blue-200 bg-white px-2 py-2 text-center text-[0.625rem] font-semibold text-gray-800 shadow-xs">
              {node}
            </span>
            {index < nodes.length - 1 ? <span className="h-px w-3 flex-none bg-blue-400" /> : null}
          </div>
        ))}
      </div>
      <div className="rounded-md border border-ink/10 bg-white p-2.5 text-[0.625rem] text-gray-600">
        <p className="font-semibold text-gray-800">Runs</p>
        <p className="mt-1 flex justify-between">
          <span>Mon 06:00</span>
          <span className="font-semibold text-green-600">Succeeded, 1,800 rows</span>
        </p>
        <p className="mt-0.5 flex justify-between">
          <span>Sun 06:00</span>
          <span className="font-semibold text-green-600">Succeeded, 1,792 rows</span>
        </p>
      </div>
    </div>
  );
}

function SqlSketch(): ReactElement {
  return (
    <div className="space-y-2.5 p-4">
      <Code>
        {kw('SELECT')} region, {kw('SUM')}(amount) {kw('AS')} bookings{'\n'}
        {kw('FROM')} pipeline_deals{'\n'}
        {kw('WHERE')} stage = {str("'Won'")}
        {'\n'}
        {kw('GROUP BY')} region {kw('ORDER BY')} bookings {kw('DESC')};
      </Code>
      <div className="overflow-hidden rounded-md border border-ink/10">
        <MiniTable
          head={['region', 'bookings']}
          rows={[
            ['North America', '$2,184,300'],
            ['Europe', '$1,612,900'],
            ['India', '$1,288,400'],
            ['Asia Pacific', '$902,100']
          ]}
        />
      </div>
    </div>
  );
}

function PythonSketch(): ReactElement {
  return (
    <div className="space-y-2.5 p-4">
      <Code>
        {kw('import')} pandas {kw('as')} pd{'\n'}
        df = tables[{str("'orders'")}]{'\n'}
        monthly = df.groupby({str("'order_month'")})[{str("'revenue'")}].sum(){'\n'}
        lab.output(monthly.rolling(3).mean())
      </Code>
      <div className="overflow-hidden rounded-md border border-ink/10">
        <MiniTable
          head={['order_month', 'revenue (3-month mean)']}
          rows={[
            ['2026-09', '₹9,84,210'],
            ['2026-10', '₹11,02,540'],
            ['2026-11', '₹12,41,880']
          ]}
        />
      </div>
    </div>
  );
}

function McpSketch(): ReactElement {
  return (
    <div className="space-y-2.5 bg-paper p-4">
      <div className="ml-auto w-fit max-w-[85%] rounded-lg bg-ink px-3 py-1.5 text-[0.6875rem] text-white">
        How many support tickets missed their reply target last month?
      </div>
      <div className="flex items-center gap-1.5 rounded-md border border-blue-200 bg-blue-50 px-2 py-1 text-[0.625rem] text-blue-800">
        <Play className="h-2.5 w-2.5" /> Used a tool: <span className="font-mono">query</span> (read) as priya@acme.test
      </div>
      <div className="rounded-lg border border-ink/10 bg-white p-3 text-[0.6875rem] text-gray-800">
        <p>
          <span className="font-semibold">146 of 1,180 tickets</span> missed their first-reply target, mostly email
          tickets on weekends.
        </p>
        <Bars values={[62, 41, 27, 16]} className="mt-2 h-14" tone="highlight" />
      </div>
    </div>
  );
}

function RlsSketch(): ReactElement {
  return (
    <div className="space-y-2.5 p-4">
      <div className="rounded-md border border-ink/10 bg-white p-2.5">
        <p className="text-[0.625rem] font-semibold text-gray-600">Row rule on dataset: Won deals</p>
        <p className="mt-1 font-mono text-[0.6875rem] text-ink">region = 'Europe'</p>
        <div className="mt-2 flex gap-1.5">
          <Chip on>Regional analyst</Chip>
          <Chip>Everyone else sees all rows</Chip>
        </div>
      </div>
      <p className="text-[0.625rem] font-semibold text-gray-600">What a Regional analyst sees</p>
      <div className="overflow-hidden rounded-md border border-ink/10">
        <MiniTable
          head={['account', 'region', 'amount']}
          rows={[
            ['Harbourview Finance', 'Europe', '$48,200'],
            ['Kestrel Foods', 'North America', '$31,900'],
            ['Larkspur Textiles', 'Europe', '$22,700'],
            ['Bluepeak Health', 'India', '$19,400']
          ]}
          dim={[1, 3]}
        />
      </div>
    </div>
  );
}

function RoleSketch(): ReactElement {
  const modules: [string, boolean, boolean, boolean][] = [
    ['Boards', true, false, true],
    ['Charts', true, true, false],
    ['Datasets', true, false, false],
    ['Sources', false, false, false]
  ];
  return (
    <div className="space-y-2.5 p-4">
      <p className="font-brand text-sm font-bold text-ink">New role</p>
      <Field label="Name">Regional analyst</Field>
      <div className="overflow-hidden rounded-md border border-ink/10">
        <table className="w-full text-left text-[0.625rem]">
          <thead>
            <tr className="bg-paper text-gray-500">
              <th className="px-2 py-1 font-semibold">Module</th>
              <th className="px-2 py-1 font-semibold">Read</th>
              <th className="px-2 py-1 font-semibold">Manage</th>
              <th className="px-2 py-1 font-semibold">Export</th>
            </tr>
          </thead>
          <tbody>
            {modules.map(([name, ...rights]) => (
              <tr key={name} className="border-t border-ink/[0.06]">
                <td className="px-2 py-1 font-semibold text-gray-800">{name}</td>
                {rights.map((on, index) => (
                  <td key={index} className="px-2 py-1">
                    <span
                      className={clsx(
                        'grid h-3 w-3 place-items-center rounded-[3px] border',
                        on ? 'border-blue-600 bg-blue-600 text-white' : 'border-gray-300 bg-white'
                      )}
                    >
                      {on ? <CircleCheck className="h-2 w-2" /> : null}
                    </span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ApprovalSketch(): ReactElement {
  return (
    <div className="bg-paper p-4">
      <div className="space-y-2 rounded-lg border border-ink/10 bg-white p-3">
        <div className="flex items-start justify-between gap-2">
          <p className="font-brand text-[0.75rem] font-bold text-ink">Schedule the digest "Weekly sales overview"</p>
          <span className="rounded-full bg-amber-600/10 px-2 py-0.5 text-[0.5625rem] font-bold text-amber-700">
            Waiting
          </span>
        </div>
        <p className="text-[0.625rem] text-gray-500">Asked by Claude, acting for priya@acme.test</p>
        <div className="rounded-md border border-amber-600/30 bg-amber-600/5 px-2 py-1.5 text-[0.625rem] text-amber-700">
          Why this needs you: it sends data to people other than you.
        </div>
        <p className="text-[0.625rem] text-gray-700">Every Monday at 09:00 to sam@partner.test</p>
        <div className="flex gap-1.5 pt-1">
          <span className="rounded-md bg-blue-600 px-2 py-1 text-[0.625rem] font-semibold text-white">Approve</span>
          <span className="rounded-md border border-ink/10 px-2 py-1 text-[0.625rem] font-semibold text-gray-700">
            Reject
          </span>
        </div>
      </div>
    </div>
  );
}

function SpreadsheetSketch(): ReactElement {
  const rows = [
    ['North', '46,300', '42,150', '48,900', '137,350'],
    ['South', '31,200', '29,640', '#REF!', '#REF!'],
    ['East', '37,480', '35,920', '39,610', '113,010'],
    ['West', '25,730', '23,180', '26,940', '75,850']
  ];
  return (
    <div className="space-y-2 p-3">
      <Code>
        <span className="text-highlight">shop=&gt;</span> {kw('SELECT')} region, {kw('SUM')}(amount){'\n'}
        {kw('FROM')} sales {kw('GROUP BY')} 1;
      </Code>
      <div className="overflow-hidden rounded-md border border-ink/10 bg-white">
        <p className="border-b border-ink/10 bg-paper px-2 py-1 text-[0.5625rem] font-semibold text-gray-600">
          sales_report_FINAL_v3 (2).xlsx
        </p>
        <table className="w-full text-[0.5625rem] tabular-nums">
          <tbody>
            {rows.map((row) => (
              <tr key={row[0]} className="border-t border-ink/[0.06]">
                {row.map((cell, index) => (
                  <td
                    key={index}
                    className={clsx(
                      'px-1.5 py-1',
                      cell === '#REF!' ? 'bg-red-100 font-bold text-red-700' : 'text-gray-700'
                    )}
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const SKETCHES: Record<MockName, () => ReactElement> = {
  connect: ConnectSketch,
  ask: AskSketch,
  dashboard: DashboardSketch,
  alert: AlertSketch,
  workflow: WorkflowSketch,
  sql: SqlSketch,
  python: PythonSketch,
  mcp: McpSketch,
  rls: RlsSketch,
  role: RoleSketch,
  approval: ApprovalSketch,
  spreadsheet: SpreadsheetSketch
};

/** One sketch in a browser window (or bare, for a picture already inside a frame). */
export function ProductMock({
  name,
  framed = true,
  className,
  address,
  shadow = true
}: {
  name: MockName;
  framed?: boolean;
  className?: string;
  address?: string;
  shadow?: boolean;
}): ReactElement {
  const Sketch = SKETCHES[name];
  const body = (
    <div role="img" aria-label={MOCK_LABELS[name]} className="bg-white select-none">
      <Sketch />
    </div>
  );
  return framed ? (
    <BrowserFrame className={className} address={address} shadow={shadow}>
      {body}
    </BrowserFrame>
  ) : (
    <div className={clsx('overflow-hidden rounded-xl border border-ink/10', className)}>{body}</div>
  );
}

/**
 * One sketch with no frame, border or fill of its own, for a picture pinned inside a BoardTile (the tile is the
 * frame). Still one image with its description for screen readers. The sketches' own padding is trimmed with
 * `flush` when the tile's padding is enough.
 */
export function MockSketch({
  name,
  className,
  flush = false
}: {
  name: MockName;
  className?: string;
  flush?: boolean;
}): ReactElement {
  const Sketch = SKETCHES[name];
  return (
    <div
      role="img"
      aria-label={MOCK_LABELS[name]}
      className={clsx('min-w-0 overflow-hidden select-none', flush && '-m-4 [&>div]:bg-transparent', className)}
    >
      <Sketch />
    </div>
  );
}
