/**
 * The home page's words. Every number comes from facts.ts or prices.ts, so a change there shows up here.
 *
 * The page tells one story, "ask a question, get a board": the hero acts it out, then real questions people
 * ask, the four moves from question to board, a board of what's inside, permissions that travel with the data,
 * what it plugs into, the price, and the questions people ask before they try it.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import {
  APP_LIST,
  CHART_TYPE_COUNT,
  DATABASE_COUNT,
  DATABASE_LIST,
  DELIVERY_CHANNELS,
  DRAWN_CHART_TYPES,
  FILE_LIST,
  FILE_TYPES,
  INSIGHT_AI_PROVIDER,
  listText,
  MCP_CLIENTS,
  PYTHON_PACKAGES,
  TRIAL_DAYS
} from './facts';
import { priceText, PRICES, TEAM } from './prices';
import { IFaq } from './types';

// ── Hero ────────────────────────────────────────────────────────────────────────────────────────

export const HERO = {
  kicker: 'Business intelligence you can talk to',
  title: 'Ask a question.',
  accent: 'Get a board.',
  lead: `${PRODUCT_NAME} connects to your database or spreadsheet, answers plain-English questions with charts you can check, and keeps every answer on a live board your whole team can open.`,
  note: `${TRIAL_DAYS} days free, no card. Your data stays where it lives.`
};

// ── Questions people ask ────────────────────────────────────────────────────────────────────────

export const ASKED = {
  kicker: 'Questions, not queries',
  title: "Ask it the way you'd ask a colleague.",
  lead: `No query language to learn and no ticket for the data team. Type the question; ${PRODUCT_NAME} finds the dataset that can answer it, writes the SQL, runs it under your permissions, and shows its working.`
};

/** Two rows of example questions, each tagged with the team that tends to ask it. */
export const QUESTION_ROWS: { team: string; question: string }[][] = [
  [
    { team: 'Sales', question: 'Which reps closed the most deals this month?' },
    { team: 'Finance', question: 'How did gross margin move quarter on quarter?' },
    { team: 'Ops', question: 'Which warehouse ships late most often?' },
    { team: 'Marketing', question: 'Which campaign brought the cheapest sign-ups?' },
    { team: 'Founder', question: 'What is our revenue run-rate right now?' },
    { team: 'Support', question: 'Which issues take longest to resolve?' },
    { team: 'Product', question: 'How many people used the app every week?' }
  ],
  [
    { team: 'Finance', question: 'Which customers owe us for more than 60 days?' },
    { team: 'Sales', question: 'What is our win rate by lead source?' },
    { team: 'Ops', question: 'What is the average delivery time by city?' },
    { team: 'Marketing', question: 'How many trials turned into paying customers last week?' },
    { team: 'HR', question: 'How has headcount changed by team this year?' },
    { team: 'Founder', question: 'Which city is growing fastest?' },
    { team: 'Support', question: 'How many tickets came in per channel today?' }
  ]
];

// ── From question to board ──────────────────────────────────────────────────────────────────────

export interface IMove {
  number: string;
  title: string;
  text: string;
  link: { label: string; href: string };
}

export const MOVES = {
  kicker: 'How it works',
  title: 'Four moves from a question to a board.',
  lead: 'Everything happens in the browser. Nothing to install, nothing to copy out of your database.',
  items: [
    {
      number: '01',
      title: 'Connect',
      text: `Point ${PRODUCT_NAME} at one of ${DATABASE_COUNT} databases and warehouses, or drop in a file: ${FILE_LIST}. Passwords are encrypted and never shown again.`,
      link: { label: 'Connect a database', href: '/docs/connect-a-database' }
    },
    {
      number: '02',
      title: 'Ask',
      text: 'Type a question in plain English, or build the chart yourself if you know exactly what you want.',
      link: { label: 'How asking works', href: '/features/insight-ai' }
    },
    {
      number: '03',
      title: 'Check',
      text: 'Every answer shows the dataset it read and the SQL it ran, so anyone can see where a number came from.',
      link: { label: 'Answers you can check', href: '/docs/insight-ai' }
    },
    {
      number: '04',
      title: 'Pin and share',
      text: `Pin the answer to a board. Share it as a link, put it in your own site, or have it sent by ${listText(DELIVERY_CHANNELS)} on a schedule.`,
      link: { label: 'Boards and sharing', href: '/docs/dashboards' }
    }
  ] as IMove[]
};

// ── What's inside ───────────────────────────────────────────────────────────────────────────────

export const INSIDE = {
  kicker: "What's inside",
  title: 'One workspace, several ways in.',
  lead: 'Business people ask and click; analysts write SQL and Python. Everyone works on the same data, under the same rules.',
  ai: {
    title: 'Answers that show their working',
    text: `Ask in plain English and get the figure, a chart and the SQL behind it. It runs on your own ${INSIGHT_AI_PROVIDER} key and only reads what you may read.`,
    href: '/features/insight-ai',
    question: 'Which product lines lost money last month?',
    answer: 'Two of nine: Outdoor (-₹1.2L) and Toys (-₹40k). Returns explain most of the Outdoor loss.'
  },
  mcp: {
    title: 'Ask from the AI app you already use',
    text: `Connect ${listText(MCP_CLIENTS.filter((client) => !client.includes(' ')))} over MCP. Each person signs in as themselves.`,
    href: '/features/mcp'
  },
  alerts: {
    title: 'Hear about it when a number moves',
    text: `Set a rule on any chart or dataset. When it trips, a message arrives by ${listText(DELIVERY_CHANNELS)}.`,
    href: '/features/alerts-and-reports',
    message: 'Refunds passed ₹50,000 today. Open the board to see which orders.'
  },
  sql: {
    title: 'A real SQL editor',
    text: 'Tabs, saved queries, history and query plans, with your row rules applied.',
    href: '/features/sql-and-python'
  },
  python: {
    title: 'Python when SQL runs out',
    text: `A sandbox with ${PYTHON_PACKAGES.slice(0, 3).join(', ')} and more, reading only what your role may read.`,
    href: '/features/sql-and-python'
  },
  charts: {
    title: `${CHART_TYPE_COUNT} chart types`,
    text: `${DRAWN_CHART_TYPES.slice(0, 5).join(', ')} and more, with filters that narrow a whole board at once.`,
    href: '/docs/chart-types'
  },
  sharing: {
    title: 'Share without a seat',
    text: 'Public links, embeds in your own site, TV mode and PDF. Viewers never need an account.',
    href: '/docs/sharing-and-embedding'
  },
  workflows: {
    title: 'Automations on a timer',
    text: 'Fetch, clean, reshape and send data in steps you draw on a canvas.',
    href: '/docs/workflows'
  }
};

// ── Permissions ─────────────────────────────────────────────────────────────────────────────────

export interface IViewer {
  key: string;
  name: string;
  role: string;
  /** what the rule says, in plain words */
  rule: string;
  /** the regions this person may see; null = all */
  regions: string[] | null;
  /** whether the margin column is visible */
  seesMargin: boolean;
}

export const PERMISSIONS = {
  kicker: 'Permissions travel',
  title: 'Same question.',
  accent: 'Different answers.',
  lead: 'Rules about rows and columns sit on the data itself, so they apply wherever the data shows up: on a board, in a download, in SQL, in Python and in every AI answer.',
  question: 'What was revenue by region last month?',
  viewers: [
    {
      key: 'finance',
      name: 'Meera',
      role: 'Finance lead',
      rule: 'Sees every region and the margin column.',
      regions: null,
      seesMargin: true
    },
    {
      key: 'north',
      name: 'Arjun',
      role: 'North region manager',
      rule: 'Sees North only. Margin is hidden from his role.',
      regions: ['North'],
      seesMargin: false
    },
    {
      key: 'agency',
      name: 'Partner agency',
      role: 'Embedded board, no account',
      rule: 'Sees West and South through an embed. No margin.',
      regions: ['West', 'South'],
      seesMargin: false
    }
  ] as IViewer[],
  rows: [
    { region: 'North', revenue: '₹48.2L', margin: '31%' },
    { region: 'West', revenue: '₹41.6L', margin: '28%' },
    { region: 'South', revenue: '₹36.9L', margin: '26%' },
    { region: 'East', revenue: '₹29.4L', margin: '24%' }
  ],
  after:
    'Roles you define, scoped to chosen sources, datasets and boards. Two-step sign-in. A log of who signed in and what they read.',
  link: { label: 'How security works', href: '/security' }
};

// ── Connectors and numbers ──────────────────────────────────────────────────────────────────────

export const PLUGS = {
  kicker: 'Plugs in',
  title: 'Works with what you already run.',
  lead: `${PRODUCT_NAME} queries your database where the data lives. No pipelines to build and no copy to keep in sync, unless you ask for one.`,
  stats: [
    { value: String(DATABASE_COUNT), label: 'databases and warehouses' },
    { value: String(FILE_TYPES.length), label: `file formats: ${FILE_LIST}` },
    { value: String(CHART_TYPE_COUNT), label: 'chart types' },
    { value: String(DELIVERY_CHANNELS.length), label: `ways to deliver: ${listText(DELIVERY_CHANNELS)}` }
  ]
};

// ── Price ───────────────────────────────────────────────────────────────────────────────────────

export const PRICE = {
  kicker: 'Pricing',
  title: 'One price for the team.',
  accent: 'Not per seat.',
  lead: `${priceText(PRICES.teamMonthly)} a month covers ${TEAM.members} people, and each extra person is ${priceText(PRICES.extraMember)}. Anyone who only opens a shared board, link or embed is free. Every feature is in every plan.`,
  points: [
    `${TRIAL_DAYS} days free with every feature, no card`,
    'Two months free when you pay yearly',
    'Prices in rupees, before 18% GST'
  ]
};

// ── FAQ ─────────────────────────────────────────────────────────────────────────────────────────

export const FAQ_HEADING = {
  kicker: 'Before you try it',
  title: 'Fair questions.',
  lead: 'Still curious? The [docs](/docs) go deeper, or [write to us](/contact).'
};

export const FAQ: IFaq[] = [
  {
    question: `What is ${PRODUCT_NAME}, in one line?`,
    answer: [
      `A web app that turns your databases and spreadsheets into live boards, and answers plain-English questions about them with SQL you can check, in ${PRODUCT_NAME} itself or from Claude, ChatGPT and Gemini.`
    ]
  },
  {
    question: 'Do I need to know SQL?',
    answer: [
      'No. Ask in plain English, or build charts by picking columns. If you do know SQL or Python, the SQL and Python editors are there, on the same data and under the same permissions.'
    ]
  },
  {
    question: 'How do I know an AI answer is right?',
    answer: [
      'Every answer lists the dataset it read and the SQL it ran, so you can check it, or ask an analyst to. Your team can also save checked answers to common questions, and those are reused as they are. More in [how answers work](/features/insight-ai).'
    ]
  },
  {
    question: 'Will my data be used to train an AI?',
    answer: [
      `No. Questions run on your organization's own ${INSIGHT_AI_PROVIDER} key, under that provider's terms, and ${PRODUCT_NAME} doesn't train any model on your data. The AI only reads what the person asking may read.`
    ]
  },
  {
    question: `Does ${PRODUCT_NAME} copy my data?`,
    answer: [
      "Not unless you ask. Boards query your database live. If you'd rather keep load off the source, import a dataset and it is refreshed every hour, day or week. MongoDB and the apps, such as Google Sheets and TallyPrime, work the other way: connecting one makes a copy in your workspace, refreshed on the schedule you pick."
    ]
  },
  {
    question: 'Which databases does it connect to?',
    answer: [
      `${DATABASE_LIST}. You can also upload ${FILE_LIST} files and query them like a database, and keep up-to-date copies of data in ${APP_LIST}.`
    ]
  },
  {
    question: 'What happens when the trial ends?',
    answer: [
      "Pick a plan and keep going: everything you built stays. If you don't, the workspace pauses after a short grace period and nothing is deleted. See [pricing](/pricing)."
    ]
  }
];

// ── Used elsewhere ──────────────────────────────────────────────────────────────────────────────

/**
 * A plain fact list about the product: the home page's JSON-LD (SoftwareApplication) and llms-full.txt read it.
 * It is not shown on any page.
 */
export const GLANCE: { label: string; value: string }[] = [
  { label: 'What it is', value: 'A web-based business intelligence workspace for small and mid-sized teams' },
  { label: 'Data sources', value: `${DATABASE_LIST}; ${APP_LIST}, kept as synced copies; ${FILE_LIST} files` },
  { label: 'Visualization', value: `${CHART_TYPE_COUNT} chart types: ${listText(DRAWN_CHART_TYPES)}` },
  {
    label: 'Analysis',
    value: `The SQL editor for writing queries, and the Python editor, a sandbox with ${listText(PYTHON_PACKAGES.slice(0, 4))} and more`
  },
  {
    label: 'AI',
    value: `Plain-English questions answered with SQL you can check, on your own ${INSIGHT_AI_PROVIDER} key; an MCP server for ${listText(MCP_CLIENTS)}`
  },
  {
    label: 'Monitoring',
    value: `Condition-based alerts and timed digests, delivered by ${listText(DELIVERY_CHANNELS)}`
  },
  { label: 'Sharing', value: 'Public links, embedded boards, TV mode, PDF export and scheduled digests' },
  {
    label: 'Access control',
    value:
      'Built-in admin and member roles, roles you define and scope to chosen resources, row and column rules, an audit trail'
  },
  {
    label: 'Pricing',
    value: `${TRIAL_DAYS} days free; Team plan ${priceText(PRICES.teamMonthly)} a month for ${TEAM.members} members, ${priceText(PRICES.extraMember)} per extra member, before GST`
  }
];
