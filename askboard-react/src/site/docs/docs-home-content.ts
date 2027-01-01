/**
 * What the docs home shows (plan 12, 3.30), in our words. Guide titles and lines come from the pages' front
 * matter (docs-content.ts); this file only says which pages go where, and the words of the home page itself.
 * Every link here is checked by docs.test.ts: the page must exist, and so must the heading an anchor points to.
 */
import {
  BookOpen,
  FileClock,
  KeyRound,
  MessagesSquare,
  Plug,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Users,
  Wrench,
  type LucideIcon
} from 'lucide-react';

export const DOCS_HOME = {
  title: 'Askboard documentation',
  lead:
    'Step-by-step guides to connecting your data, building charts and boards, asking questions with AI, and ' +
    'deciding who sees what. Every label and limit in these guides is the one the app shows.',
  description:
    'Guides for Askboard: connect a database or upload a file, explore it in the SQL editor, build datasets, ' +
    'charts and boards, share them, put questions to Ask AI, and run your workspace.',
  startLabel: 'Start with the quickstart',
  startHref: '/docs/quickstart',
  conceptsLabel: 'How Askboard fits together',
  conceptsHref: '/docs/concepts'
};

/** The app's sidebar items, in the app's order (features/shell/nav.ts), for the "Where it is in the app" panel. */
export const APP_SIDEBAR: { heading: string; items: string[] }[] = [
  { heading: 'ASK & SEE', items: ['Home', 'Ask AI', 'Boards', 'Team chat', 'Charts'] },
  { heading: 'DATA', items: ['Sources', 'Datasets', 'SQL editor', 'Python editor'] },
  {
    heading: 'AUTOMATE',
    items: ['Automations', 'Query library', 'Data glossary', 'Run history', 'Alerts & digests']
  },
  { heading: 'TEAM & SECURITY', items: ['Team & roles', 'Access rules', 'Settings'] }
];

export interface IStop {
  name: string;
  /** What happens at this stop, one or two sentences. */
  summary: string;
  /** The guides to read here (slugs). */
  guides: string[];
  /** The app's sidebar items this stop happens in (labels from APP_SIDEBAR). */
  inApp: string[];
}

/** "Follow your data": the five stops every analysis passes. */
export const STOPS: IStop[] = [
  {
    name: 'Connect',
    summary:
      'Start here: link a database or warehouse (PostgreSQL, MySQL, Snowflake, BigQuery and more), or upload ' +
      'a file in CSV, Excel, JSON, Parquet or SQLite format.',
    guides: ['connect-a-database', 'upload-a-file'],
    inApp: ['Sources']
  },
  {
    name: 'Explore',
    summary:
      'Look at the tables and work out the question. Write SQL in the SQL editor or pandas in the Python editor, and keep the ' +
      'queries worth keeping.',
    guides: ['sql-lab', 'python-lab', 'saved-queries-and-history'],
    inApp: ['SQL editor', 'Python editor', 'Query library', 'Run history']
  },
  {
    name: 'Model',
    summary:
      'Name the data once as a dataset, from a table or a query, and give it the metrics and column settings ' +
      'every chart built on it will share.',
    guides: ['datasets', 'dataset-editor'],
    inApp: ['Datasets']
  },
  {
    name: 'Visualize',
    summary: 'Turn a dataset into charts, then lay charts out on a board with filters people can change.',
    guides: ['charts', 'chart-types', 'dashboards'],
    inApp: ['Charts', 'Boards']
  },
  {
    name: 'Share & automate',
    summary:
      'Share boards with colleagues, a public link or your own site, get told when a number changes, and ' +
      'move data on a schedule.',
    guides: ['sharing-and-embedding', 'alerts-and-reports', 'workflows'],
    inApp: ['Boards', 'Alerts & digests', 'Automations']
  }
];

export interface ICard {
  title: string;
  description: string;
  href: string;
  icon: LucideIcon;
}

/** "Work with AI": four cards. */
export const AI_CARDS: ICard[] = [
  {
    title: 'Ask questions with Ask AI',
    description:
      'Put questions to your data in plain English and get back answers and charts, each with the query that produced it.',
    href: '/docs/insight-ai',
    icon: Sparkles
  },
  {
    title: 'Ask AI: example questions and answers',
    description: 'Questions that work well, what comes back, and how to phrase a question so the answer is right.',
    href: '/docs/insight-ai-questions',
    icon: MessagesSquare
  },
  {
    title: 'AI connectors (MCP): how they work',
    description: 'Use your workspace from Claude, ChatGPT, Gemini or a command-line client, with your own permissions.',
    href: '/docs/ai-connectors',
    icon: Plug
  },
  {
    title: 'MCP tools, toolsets and prompts',
    description: 'Every tool, toolset, prompt and resource the Askboard MCP server offers.',
    href: '/docs/mcp-tools',
    icon: Wrench
  }
];

/** "Popular tasks": eight rows, each straight to the right section. */
export const POPULAR_TASKS: { label: string; href: string }[] = [
  { label: 'Connect PostgreSQL, MySQL or Snowflake', href: '/docs/connect-a-database#add-a-connection' },
  { label: 'Turn a SQL editor query into a dataset', href: '/docs/sql-lab#save-a-query-as-a-dataset' },
  { label: 'Define a metric, such as gross margin, on a dataset', href: '/docs/dataset-editor#metrics' },
  { label: 'Add a filter to a board', href: '/docs/dashboards#add-filters' },
  { label: 'Share a board with a public link', href: '/docs/sharing-and-embedding#public-links' },
  { label: 'Email a digest every Monday', href: '/docs/alerts-and-reports#scheduled-digests' },
  { label: 'Show each region only its own rows', href: '/docs/row-and-column-security#create-a-row-rule' },
  { label: 'Connect Claude Code to Askboard', href: '/docs/mcp-connect-clients#claude-code' }
];

/** "Run your workspace": five rows with icons. */
export const RUN_WORKSPACE: ICard[] = [
  {
    title: 'Members, roles and permissions',
    description:
      'Invite people or create them yourself, use the built-in roles, and make custom roles limited to the data they need.',
    href: '/docs/members-and-roles',
    icon: Users
  },
  {
    title: 'Access rules for rows and columns',
    description: 'Access rules limit the rows each role or member can see, and keep sensitive columns hidden.',
    href: '/docs/row-and-column-security',
    icon: ShieldCheck
  },
  {
    title: 'Workspace settings: general and regional',
    description: 'Your plan and its limits, and the workspace name, address, time zone, fiscal year and currency.',
    href: '/docs/workspace-settings',
    icon: SlidersHorizontal
  },
  {
    title: 'Audit trail',
    description: 'See who signed in, changed permissions, read data or changed settings, and export the record.',
    href: '/docs/audit-log',
    icon: FileClock
  },
  {
    title: 'Your account: profile, password and two-step sign-in',
    description:
      'Update your name or password, turn on sign-in codes from an authenticator app, and store your recovery codes.',
    href: '/docs/account-security',
    icon: KeyRound
  }
];

export const HELP_BAND = {
  title: 'Something not working?',
  glossaryLabel: 'Read the glossary',
  glossaryHref: '/docs/concepts#glossary',
  troubleshootingHref: '/docs/troubleshooting',
  icon: BookOpen
};
