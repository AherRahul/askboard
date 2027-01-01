/**
 * The features index `/features` (plan 12, 3.15) and the five feature pages, in display order.
 *
 * FEATURES_INDEX holds the index page's own words: the hero, the map of how the parts fit together (your data
 * on the left, the tools in the middle, what goes out on the right, the rules under all of it), the list of the
 * five parts, the ink band of what they share, and the "where to next" links.
 */
import { IFeature } from './types';
import { ALERTS_AND_REPORTS } from './alerts-and-reports';
import { INSIGHT_AI } from './insight-ai';
import { MCP } from './mcp';
import { ROW_LEVEL_SECURITY } from './row-level-security';
import { SQL_AND_PYTHON } from './sql-and-python';
import { PRODUCT_NAME } from '../../../shared/brand';
import { CHART_TYPE_COUNT, DATABASE_COUNT, FILE_TYPES, MCP_CLIENTS, TRIAL_DAYS } from '../facts';
import { PRICES, priceText, TEAM } from '../prices';

export type { FeatureSlug, IFeature, IFeatureMoment } from './types';

export const FEATURES: IFeature[] = [INSIGHT_AI, MCP, ROW_LEVEL_SECURITY, ALERTS_AND_REPORTS, SQL_AND_PYTHON];

export function featureBySlug(slug: string | undefined): IFeature | undefined {
  return FEATURES.find((feature) => feature.slug === slug);
}

export const FEATURES_INDEX = {
  eyebrow: 'The product',
  title: 'Five parts that work under one set of',
  accent: 'rules',
  lead: `${PRODUCT_NAME} is five tools that share one copy of your data and one set of rules. Ask in plain English, work in SQL and Python, bring your own AI client, decide who sees which rows, and hear about it when a number moves.`,

  /** The map under the hero: three columns joined by arrows, and the rules running under all of them. */
  map: {
    label: 'How the parts of the product fit together',
    data: {
      step: 'Your data',
      title: `${DATABASE_COUNT} databases and warehouses, or a file`,
      files: FILE_TYPES.join(' · '),
      link: { label: 'Connect a database', href: '/docs/connect-a-database' }
    },
    work: { step: 'Ask and work' },
    out: {
      step: 'Share and keep watch',
      dashboards: {
        name: 'Boards',
        title: 'Pin the answers to a board',
        text: 'Filter every chart together, share it by link, embed it, or download a PDF.',
        href: '/docs/dashboards'
      }
    },
    rules: { step: 'Under all of it' }
  },

  list: {
    eyebrow: 'Five parts',
    title: 'Each part, and what it is for',
    lead: 'Every part has its own page with the details, the three set-up steps and the questions people ask before switching it on.',
    open: 'Open the page'
  },

  shared: {
    eyebrow: 'Underneath',
    title: 'What all five have in common',
    lead: 'The parts are not separate products bolted together. They read the same datasets, answer to the same roles, and leave their marks in the same logs.',
    stats: [
      { value: String(CHART_TYPE_COUNT), label: 'chart types to pin on a board' },
      { value: String(DATABASE_COUNT), label: 'databases and warehouses to connect' },
      { value: String(FILE_TYPES.length), label: 'file types you can upload' },
      { value: String(MCP_CLIENTS.length), label: 'AI clients with set-up steps' }
    ],
    points: [
      'One set of roles and row and column rules, applied in every part',
      'Runs in the browser, with nothing to install',
      `AI on your organization's own key, and ${PRODUCT_NAME} trains no model on your data`,
      'Every AI action listed in the AI log, with undo where it applies',
      'A log of every sign-in, every change to who may see what, and every read'
    ]
  },

  next: {
    eyebrow: 'Where to next',
    title: 'Seen enough parts? See them work together.',
    links: [
      {
        label: 'Open a live board',
        text: 'Click around a real board on sample data. No sign-up.',
        href: '/examples'
      },
      {
        label: 'Compare with your current tool',
        text: 'Power BI, Tableau, Metabase and more, topic by topic.',
        href: '/compare'
      },
      {
        label: 'See what it costs',
        text: `The Team plan is ${priceText(PRICES.teamMonthly)} a month for ${TEAM.members} members, after a free ${TRIAL_DAYS}-day trial.`,
        href: '/pricing'
      }
    ]
  }
};
