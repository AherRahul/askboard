/**
 * The home hero's live board: the product's idea acted out in one picture.
 *
 * An ask bar types three questions in turn. When a question is "sent", the board answers: the tile that answers
 * it lights up (cobalt ring, a "Just answered" chip), a one-line answer appears under the bar with the SQL it
 * ran, and the other tiles stay pinned as earlier answers. The three tiles are a bar chart, a line chart and a
 * single number, drawn with the site's light preview charts (product-preview/preview-charts.tsx).
 *
 * The data is made up and the board says so ("Example data"). For screen readers the bar's text is in an
 * sr-only line, each chart has its own summary, and the answer line is a polite live region.
 */
import clsx from 'clsx';
import { Database } from 'lucide-react';
import { ReactElement } from 'react';
import { AskBar, BoardTile } from './brand';
import { useTypedQuestions } from './use-typed-questions';
import { PreviewBarChart, PreviewLineChart } from './product-preview/preview-charts';
import { IPreviewExample } from './product-preview/preview-examples';

interface IAsk {
  /** which tile answers it */
  tile: 'growth' | 'orders' | 'repeat';
  question: string;
  answer: string;
  sql: string;
}

const ASKS: IAsk[] = [
  {
    tile: 'growth',
    question: 'Which region grew fastest this quarter?',
    answer: 'West grew fastest: revenue up 18% on last quarter.',
    sql: 'SELECT region, ROUND(100.0 * (q3 - q2) / q2) AS growth FROM revenue_by_quarter ORDER BY growth DESC'
  },
  {
    tile: 'orders',
    question: 'How many orders did we take each month this year?',
    answer: 'Orders climbed most months; December was the busiest at 2,080.',
    sql: "SELECT DATE_TRUNC('month', ordered_at) AS month, COUNT(*) AS orders FROM orders GROUP BY 1 ORDER BY 1"
  },
  {
    tile: 'repeat',
    question: 'What share of customers came back for a second order?',
    answer: '38.4% of customers ordered again within twelve months.',
    sql: 'SELECT ROUND(100.0 * AVG(CASE WHEN orders > 1 THEN 1 ELSE 0 END), 1) AS repeat_rate FROM customers'
  }
];

const QUESTIONS = ASKS.map((ask) => ask.question);

const percent = (value: number): string => `${value}%`;
const count = (value: number): string => value.toLocaleString('en-IN');

const GROWTH: IPreviewExample = {
  kind: 'bar',
  chip: 'Growth by region',
  question: ASKS[0].question,
  sql: ASKS[0].sql,
  title: 'Revenue growth by region, this quarter',
  points: [
    { label: 'West', value: 18 },
    { label: 'North', value: 12 },
    { label: 'South', value: 9 },
    { label: 'East', value: 6 },
    { label: 'Central', value: 3 }
  ],
  format: percent,
  scale: { max: 20, ticks: [0, 5, 10, 15, 20] }
};

const ORDERS: IPreviewExample = {
  kind: 'line',
  chip: 'Orders per month',
  question: ASKS[1].question,
  sql: ASKS[1].sql,
  title: 'Orders per month, this year',
  points: [
    { label: 'Jan', value: 1240 },
    { label: 'Feb', value: 1180 },
    { label: 'Mar', value: 1390 },
    { label: 'Apr', value: 1460 },
    { label: 'May', value: 1420 },
    { label: 'Jun', value: 1580 },
    { label: 'Jul', value: 1610 },
    { label: 'Aug', value: 1700 },
    { label: 'Sep', value: 1760 },
    { label: 'Oct', value: 1840 },
    { label: 'Nov', value: 1930 },
    { label: 'Dec', value: 2080 }
  ],
  format: count,
  scale: { max: 2400, ticks: [0, 800, 1600, 2400] }
};

/** The highlight a tile wears while it is the latest answer. */
function litClass(lit: boolean): string {
  return clsx(
    'rounded-xl transition-[box-shadow,opacity,transform] duration-500',
    lit ? 'ring-2 ring-blue-600 ring-offset-2 ring-offset-paper' : 'opacity-[0.88]'
  );
}

function JustAnswered({ show }: { show: boolean }): ReactElement | null {
  if (!show) return null;
  return (
    <span className="absolute -top-3 left-4 z-10 rounded-full bg-blue-600 px-2.5 py-0.5 text-[0.7rem] font-semibold text-white shadow-sm motion-safe:animate-[site-pin_0.35s_ease-out]">
      Just answered
    </span>
  );
}

export function HeroBoard(): ReactElement {
  const { index, text, done } = useTypedQuestions(QUESTIONS);
  const ask = ASKS[index];
  // a tile lights up once its question has been sent (typed out)
  const lit = done ? ask.tile : null;

  return (
    <div className="rounded-[1.6rem] border border-ink/10 bg-white/70 p-3 shadow-xl backdrop-blur-sm sm:p-5">
      {/* the board's top strip: a source chip and the example-data note */}
      <div className="flex items-center justify-between gap-3 px-1 pb-3">
        <span className="inline-flex min-w-0 items-center gap-2 rounded-full bg-paper px-3 py-1 text-xs font-medium text-gray-600">
          <Database className="h-3.5 w-3.5 flex-none text-blue-600" aria-hidden="true" />
          <span className="truncate">shop_db · orders, customers</span>
        </span>
        <span className="flex-none font-mono text-[0.66rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
          Example data
        </span>
      </div>

      <AskBar text={text} fullQuestion={ask.question} done={done} />

      {/* the answer line and the SQL behind it */}
      <div className="mt-3 min-h-[3.4rem] px-2" aria-live="polite">
        {done ? (
          <div className="motion-safe:animate-[site-pin_0.35s_ease-out]">
            <p className="text-[0.95rem] font-semibold text-ink">{ask.answer}</p>
            <p className="mt-1 truncate font-mono text-[0.72rem] text-gray-500">
              <span className="mr-1.5 rounded bg-saffron-soft px-1.5 py-px font-semibold text-saffron-ink">SQL</span>
              {ask.sql}
            </p>
          </div>
        ) : (
          <p className="pt-1 text-sm text-gray-400">Thinking about which dataset can answer that...</p>
        )}
      </div>

      {/* the board: three pinned answers */}
      <div className="mt-2 grid gap-4 md:grid-cols-12">
        <div className={clsx('relative md:col-span-5', litClass(lit === 'growth'))}>
          <JustAnswered show={lit === 'growth'} />
          <BoardTile caption="Growth by region" className="h-full">
            <PreviewBarChart example={GROWTH} />
          </BoardTile>
        </div>
        <div className={clsx('relative md:col-span-4', litClass(lit === 'orders'))}>
          <JustAnswered show={lit === 'orders'} />
          <BoardTile caption="Orders per month" className="h-full">
            <PreviewLineChart example={ORDERS} />
          </BoardTile>
        </div>
        <div className={clsx('relative md:col-span-3', litClass(lit === 'repeat'))}>
          <JustAnswered show={lit === 'repeat'} />
          <BoardTile caption="Repeat customers" className="h-full">
            <p className="font-brand text-[3rem] leading-none font-bold tracking-tight text-ink">
              38.4<span className="text-[0.55em] text-gray-500">%</span>
            </p>
            <p className="mt-2 text-sm text-gray-600">ordered again within 12 months</p>
            <p className="mt-4 inline-flex w-fit items-center gap-1 rounded-full bg-paper-deep px-2 py-0.5 text-xs font-semibold text-green-800">
              +3.1 pts on last year
            </p>
          </BoardTile>
        </div>
      </div>
    </div>
  );
}
