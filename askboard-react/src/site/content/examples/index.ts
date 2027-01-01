/**
 * The live examples (plan 12, 3.17), in the order of plan 05, 3.37. All seven are published by the examples
 * seed in this build. In SaaS metrics and Inventory and stock, the chart types this build doesn't draw yet
 * (Cohort retention, Bullet) show their data as a table until the next batch of chart types.
 */
import { BUDGET_VS_ACTUAL } from './budget-vs-actual';
import { CUSTOMER_SUPPORT } from './customer-support';
import { INVENTORY } from './inventory';
import { MARKETING_CAMPAIGNS } from './marketing-campaigns';
import { ONLINE_STORE } from './online-store';
import { SAAS_METRICS } from './saas-metrics';
import { SALES_PIPELINE } from './sales-pipeline';
import { IconName } from '../types';
import { IExample } from './types';

export type { IExample } from './types';

const ALL: IExample[] = [
  SALES_PIPELINE,
  SAAS_METRICS,
  ONLINE_STORE,
  BUDGET_VS_ACTUAL,
  MARKETING_CAMPAIGNS,
  CUSTOMER_SUPPORT,
  INVENTORY
];

/** The examples the site lists and links to. */
export const EXAMPLES: IExample[] = ALL.filter((example) => example.published);

export function exampleBySlug(slug: string | undefined): IExample | undefined {
  return EXAMPLES.find((example) => example.slug === slug);
}

/**
 * The example's preview picture: the top of its real board, 960 x 600, rendered by `npm run site:thumbnails`
 * (scripts/example-thumbnails.mjs). Shown on its card and behind the live frame while the board loads.
 */
export const EXAMPLE_PREVIEW_SIZE = { width: 960, height: 600 };
export const examplePreviewSrc = (slug: string): string => `/site/examples/${slug}.jpg`;

/** The next two examples in list order, wrapping round ("More live examples"). */
export function nextExamples(example: IExample, count = 2): IExample[] {
  const at = EXAMPLES.indexOf(example);
  return Array.from(
    { length: Math.min(count, EXAMPLES.length - 1) },
    (_, step) => EXAMPLES[(at + step + 1) % EXAMPLES.length]
  );
}

/** The teams the gallery can be filtered by: each example's category, in list order, without repeats. */
export const EXAMPLE_TEAMS: string[] = [...new Set(EXAMPLES.map((example) => example.category))];

export const EXAMPLES_INDEX = {
  kicker: 'Live boards',
  title: 'Real boards you can',
  accent: 'click around in',
  lead: 'Each one is a real board in this product, built on made-up sample data. Open any of them, click the filters and hover the charts, with no account and no sign-up.',
  galleryTitle: 'Pick a board',
  galleryLead: 'Filter by the team it was made for. Every board opens live, right here, and full screen if you like.',
  askTitle: 'Rather ask than click?',
  askLead:
    'On your own data, Ask AI answers questions like these in plain English, and shows the SQL behind every answer.',
  buildTitle: 'Made with the steps you would use',
  buildLead:
    'A file or a database, a few datasets, some charts on a board, a public link. Each board page lists its own steps; these are the guides for each one.'
};

/** The guides under "How it was built" on every example page, and at the foot of the gallery. */
export const BUILD_GUIDES = [
  { label: 'Upload a file (CSV, Excel, JSON, Parquet, SQLite)', href: '/docs/upload-a-file' },
  { label: 'Build a chart', href: '/docs/charts' },
  { label: 'Chart types reference', href: '/docs/chart-types' },
  { label: 'Build and use boards', href: '/docs/dashboards' },
  { label: 'Share, embed and export boards', href: '/docs/sharing-and-embedding' }
];

/** The icon on each example's card header. */
export const EXAMPLE_ICONS: Record<string, IconName> = {
  'sales-pipeline': 'chart',
  'saas-metrics': 'refresh',
  'online-store': 'globe',
  'budget-vs-actual': 'scale',
  'marketing-campaigns': 'zap',
  'customer-support': 'message',
  inventory: 'warehouse'
};
