/**
 * Solutions `/solutions` (plan 12, 3.13): what changes for a team that moves its reporting here. In page
 * order: the hero with Monday's report before and after, the three ways teams arrive (routes), the first jobs
 * they hand over (use cases), who uses what (teams), the three steps, how it adds up against the usual BI setup
 * with the real Team price (compare), and the common questions. Every sentence describes what our build does;
 * prices come from prices.ts.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import {
  APP_LIST,
  CHART_TYPE_COUNT,
  DATABASE_COUNT,
  DATABASE_LIST,
  FILE_LIST,
  FILE_TYPES,
  listText,
  MCP_CLIENTS,
  PYTHON_PACKAGES,
  TRIAL_DAYS
} from './facts';
import { PRICES, priceText, TEAM } from './prices';
import { ICompareRow, IFaq, ILink } from './types';

const TEAM_MONTHLY = priceText(PRICES.teamMonthly);
const EXTRA_MEMBER = priceText(PRICES.extraMember);

export const HERO = {
  eyebrow: 'Solutions',
  title: "Retire Monday's spreadsheet. Keep one board that is",
  accent: 'always current',
  lead: `Stop running the same query every week and pasting it into a fresh file. ${PRODUCT_NAME} keeps one live board per subject, answers follow-up questions in plain English, and tells you when a number moves.`,
  before: {
    caption: 'Monday, today',
    note: "Someone runs the queries by hand and pastes the results into this week's copy of the file."
  },
  after: {
    caption: `Monday, on ${PRODUCT_NAME}`,
    note: 'One live board everyone opens, and a question bar for the follow-ups.'
  },
  questions: ['Which region is furthest behind target this month?', 'Why did returns go up in October?']
};

// ── Routes in ───────────────────────────────────────────────────────────────────────────────────

export interface IRoute {
  title: string;
  today: string;
  checks: string[];
}

export const ROUTES = {
  eyebrow: 'Where you are starting from',
  title: 'Three ways teams arrive, and what changes for each',
  lead: 'Most reporting starts in a spreadsheet, in queries someone runs by hand, or in a BI tool that slowly grew into five tools. Find the row that sounds like your week.',
  todayLabel: 'Today',
  withLabel: `On ${PRODUCT_NAME}`,
  items: [
    {
      title: 'From spreadsheets',
      today:
        "Each report is a copy of last week's file with new numbers pasted in. Formulas break, versions multiply, and nobody is sure which total is right.",
      checks: [
        `Upload the same files (${FILE_TYPES.join(', ')}), or connect the database behind them`,
        'One board that updates itself instead of a file per meeting',
        'Filters instead of a tab for every region and month'
      ]
    },
    {
      title: 'From queries someone runs by hand',
      today:
        'An analyst runs the queries, exports the results and answers each follow-up by hand, so questions wait in a queue.',
      checks: [
        'Saved queries become datasets that anyone can chart',
        'Business users ask their own follow-ups, in plain English',
        'Row and column rules decide who sees what, without separate exports'
      ]
    },
    {
      title: 'From a BI tool that grew into five',
      today:
        'Dashboards live in one tool, SQL in another, Python in a notebook and alerts in a script, each with its own logins and its own bill.',
      checks: [
        'Boards, SQL, Python, AI and alerts in one workspace',
        `One Team plan: ${TEAM_MONTHLY} a month covers ${TEAM.members} members`,
        `Your AI clients (${listText(MCP_CLIENTS.slice(0, 3))}) on the same permissions`,
        'Nothing to install: it runs in the browser'
      ]
    }
  ] as IRoute[],
  more: 'The [tally further down](#compare) goes through it topic by topic.'
};

// ── First jobs ──────────────────────────────────────────────────────────────────────────────────

export interface IUseCase {
  title: string;
  text: string;
  checks: string[];
  link: ILink;
  mock: 'ask' | 'dashboard' | 'alert' | 'workflow';
  /** wide tiles carry their picture; narrow ones are words only */
  wide: boolean;
}

export const USE_CASES = {
  eyebrow: 'First jobs',
  title: 'The four jobs teams hand over first',
  lead: 'Nobody moves everything on day one. These are the jobs that usually go first, because they eat the most hours.',
  items: [
    {
      title: 'Answer the question behind the report',
      text: 'When a number looks odd, ask why in plain English. Ask AI finds the dataset, writes the SQL, and answers with the numbers and the query, so the next question takes seconds rather than a ticket.',
      checks: [
        'Answers with the SQL they came from',
        'Only the data the asker may read',
        'A chart when you ask for one'
      ],
      link: { label: 'How Ask AI works', href: '/docs/insight-ai' },
      mock: 'ask',
      wide: true
    },
    {
      title: 'One live board instead of a file per meeting',
      text: "Build the weekly numbers once. Everyone opens the same board, filters it to their region or month, and sees today's data without asking for an export.",
      checks: [
        `${CHART_TYPE_COUNT} chart types, maps and KPI cards included`,
        'Filters that narrow every chart together',
        'Share by link, embed it or download a PDF'
      ],
      link: { label: 'Build a board', href: '/docs/dashboards' },
      mock: 'dashboard',
      wide: false
    },
    {
      title: 'Hear about it when something changes',
      text: 'Alerts watch a chart and speak up when a condition is met; digests deliver the numbers on a timetable. Nobody has to remember to look.',
      checks: [
        'Email, Slack and WhatsApp',
        'Check a condition against the data before saving',
        'Digests as CSV, PDF or an image'
      ],
      link: { label: 'Set up alerts and digests', href: '/docs/alerts-and-reports' },
      mock: 'alert',
      wide: false
    },
    {
      title: 'Automate the routine data work',
      text: 'An automation reads from a database, a file or an API, cleans and joins the rows, runs a Python step when needed, and stores or sends the result on a schedule.',
      checks: ['Steps you connect on a canvas', 'A Python step for custom logic', 'Every run logged with its rows'],
      link: { label: 'Build an automation', href: '/docs/workflows' },
      mock: 'workflow',
      wide: true
    }
  ] as IUseCase[]
};

// ── Who uses what ───────────────────────────────────────────────────────────────────────────────

export interface ITeamCard {
  title: string;
  promise: string;
  checks: string[];
}

export const TEAMS = {
  eyebrow: 'Who uses what',
  title: 'Everyone who touches the numbers, on the same boards',
  lead: 'One workspace, used differently by each team. Here is what each one tends to reach for.',
  items: [
    {
      title: 'Founders and managers',
      promise: 'See how the business is doing without waiting for a report.',
      checks: [
        'Live boards for every meeting',
        'Ask follow-up questions yourself',
        'A digest in your inbox each Monday'
      ]
    },
    {
      title: 'Sales and operations',
      promise: 'Track pipeline, orders and stock as they change.',
      checks: ['Filters by region, owner or product', 'Alerts when a target slips', 'Boards on the office TV']
    },
    {
      title: 'Finance',
      promise: 'Compare spend with budget without rebuilding the sheet.',
      checks: [
        'Budget against actual by month',
        'Digests as PDF or CSV on a schedule',
        'Sensitive columns hidden by role'
      ]
    },
    {
      title: 'Analysts',
      promise: 'Write SQL and Python next to the data, then share the result.',
      checks: [
        'SQL editor with saved queries and history',
        `Python editor with ${listText(PYTHON_PACKAGES.slice(0, 3))}`,
        'Results become datasets others can chart'
      ]
    },
    {
      title: 'IT and data owners',
      promise: 'Give people access to data without losing track of it.',
      checks: [
        'Roles you define, limited to chosen resources',
        'Rules that filter rows and hide columns',
        'An audit trail of access and changes'
      ]
    },
    {
      title: 'Product and customer teams',
      promise: 'Follow usage, support load and satisfaction in one place.',
      checks: [
        'Tickets and reply times by agent',
        'Cohorts and churn by signup month',
        'Questions answered in plain English'
      ]
    }
  ] as ITeamCard[]
};

// ── Three steps ─────────────────────────────────────────────────────────────────────────────────

export const STEPS = {
  eyebrow: 'Getting going',
  title: 'Three steps, nothing to install',
  lead: 'It all runs in the browser, so a first board can be up on the day you sign up.',
  items: [
    {
      title: 'Bring your data',
      text: `Connect one of ${DATABASE_COUNT} databases and warehouses, ideally with a read-only user, or upload a file.`,
      link: { label: 'Connect a database', href: '/docs/connect-a-database' }
    },
    {
      title: 'Ask, or build',
      text: 'Ask a question in plain English, or make the charts yourself, and pin them to a board.',
      link: { label: 'Build a board', href: '/docs/dashboards' }
    },
    {
      title: 'Share it, and get told',
      text: 'Share the board by link or embed it, then set alerts and digests so the numbers come to you.',
      link: { label: 'Alerts & digests', href: '/docs/alerts-and-reports' }
    }
  ],
  after: 'The [quickstart](/docs/quickstart) walks through all three.'
};

// ── How it adds up ──────────────────────────────────────────────────────────────────────────────

export const COMPARE = {
  eyebrow: 'Adding it up',
  title: 'The usual BI setup, folded into',
  accent: 'one workspace',
  lead: 'How the parts compare with the way BI tools are usually bought and run. For a named tool, the comparison pages go through it with sources.',
  caption: `${PRODUCT_NAME} compared with typical BI tools`,
  theirsLabel: 'Typical BI tools',
  rows: [
    {
      topic: 'How it is priced',
      theirs: 'A price per user, often split into viewer and creator seats',
      ours: `One Team plan: ${TEAM_MONTHLY} a month for ${TEAM.members} members, then ${EXTRA_MEMBER} for each extra member. No seat types.`
    },
    {
      topic: 'Everything in one place',
      theirs: 'Dashboards in one tool; SQL, Python and alerts elsewhere',
      ours: 'Boards, the SQL and Python editors, Ask AI, alerts and automations in one workspace'
    },
    {
      topic: 'Python',
      theirs: 'A separate notebook or a paid add-on',
      ours: `Python editor in the browser with ${listText(PYTHON_PACKAGES.slice(0, 4))} and more`
    },
    {
      topic: 'AI assistant',
      theirs: "Often a paid add-on, with answers you can't always trace",
      ours: 'Ask AI on your own AI key, with the SQL behind every answer'
    },
    {
      topic: 'AI clients over MCP',
      theirs: 'Rare, or limited to reading',
      ours: `A built-in MCP server for ${listText(MCP_CLIENTS.slice(0, 3))} and more; each client acts as the signed-in member`
    },
    {
      topic: 'Row and column-level security',
      theirs: 'Often only on the top tier',
      ours: 'Included, and applied to charts, downloads and AI answers'
    },
    {
      topic: 'Alerts and scheduled reports',
      theirs: 'Email only, or an extra product',
      ours: 'Email, Slack and WhatsApp, as CSV, PDF or an image'
    },
    {
      topic: 'Getting started',
      theirs: 'A desktop app to install, or a long set-up',
      ours: `In the browser: connect one of ${DATABASE_COUNT} databases or upload a file`
    }
  ] as ICompareRow[],
  /** The price strip under the tally (before GST). */
  price: {
    title: 'What it costs',
    items: [
      { value: TEAM_MONTHLY, label: `a month for the first ${TEAM.members} members` },
      { value: EXTRA_MEMBER, label: 'a month for each member after that' },
      { value: priceText(PRICES.teamYearly), label: 'a year if you pay yearly: two months free' },
      { value: `${TRIAL_DAYS} days`, label: 'free with every feature, and no card' }
    ],
    note: 'Prices in Indian rupees, before 18% GST.'
  },
  links: [
    { label: 'See the full pricing', href: '/pricing' },
    { label: `Compare ${PRODUCT_NAME} with Power BI, Tableau, Metabase and more`, href: '/compare' }
  ] as ILink[]
};

// ── Questions ───────────────────────────────────────────────────────────────────────────────────

export const FAQ: IFaq[] = [
  {
    question: `Why choose ${PRODUCT_NAME} over other BI tools?`,
    answer: [
      "Because the parts a team needs sit together: boards, the SQL and Python editors, an AI assistant you can check, AI clients over MCP, and alerts, all under one set of permissions. You don't stitch tools together or pay for each one separately."
    ]
  },
  {
    question: 'How does the pricing compare with tools priced per user?',
    answer: [
      `The Team plan is ${TEAM_MONTHLY} a month and covers ${TEAM.members} members; each member after that is ${EXTRA_MEMBER} a month, and paying yearly gives two months free. There are no separate viewer and creator seats, and people outside the team can open a board by public link without an account. Prices are before GST; see the [pricing page](/pricing).`
    ]
  },
  {
    question: 'Can it run Python?',
    answer: [
      `Yes. The Python editor runs Python in a sandbox next to your data, with ${listText(PYTHON_PACKAGES)} ready to import, and an automation can run a Python step on a schedule.`
    ]
  },
  {
    question: 'Do I need to install anything?',
    answer: [
      'No. Everything runs in the browser. Your database needs to accept a connection from the workspace, ideally with a read-only user.'
    ]
  },
  {
    question: 'Which databases does it support?',
    answer: [`${DATABASE_LIST}, plus ${FILE_LIST} file uploads and synced copies of ${APP_LIST}.`]
  }
];
