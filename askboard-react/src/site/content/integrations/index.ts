/**
 * The integrations: every page under `/integrations/<slug>` (INTEGRATIONS, in index order), the groups the index
 * sorts them into, the three ways data gets in, and the index page's own words.
 *
 * The build script (src/site/build/generate.ts) reads INTEGRATIONS' `slug`, `name`, `summary` and `updated` for
 * the sitemap and llms-full.txt. Each group's pages live in their own file: databases.ts, apps.ts, files.ts,
 * delivery.ts and ai.ts; the words several pages share are in shared.ts, the shapes in types.ts.
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import { IFaq } from '../types';
import { AI_INTEGRATIONS } from './ai';
import { APP_INTEGRATIONS } from './apps';
import { DATABASE_INTEGRATIONS, WAREHOUSE_INTEGRATIONS } from './databases';
import { DELIVERY_INTEGRATIONS } from './delivery';
import { FILE_FORMATS, FILE_INTEGRATIONS } from './files';
import { DataMode, IDataModeInfo, IIntegration, IIntegrationGroup, IntegrationGroupKey } from './types';

export type {
  DataMode,
  IDataModeInfo,
  IIntegration,
  IIntegrationField,
  IIntegrationGroup,
  IntegrationGroupKey,
  IntegrationMark
} from './types';

/** Every integration page, in the index's order. */
export const INTEGRATIONS: IIntegration[] = [
  ...DATABASE_INTEGRATIONS,
  ...WAREHOUSE_INTEGRATIONS,
  ...APP_INTEGRATIONS,
  ...FILE_INTEGRATIONS,
  ...DELIVERY_INTEGRATIONS,
  ...AI_INTEGRATIONS
];

const BY_SLUG = new Map(INTEGRATIONS.map((item) => [item.slug, item]));

export function integrationBySlug(slug: string | undefined): IIntegration | undefined {
  return slug ? BY_SLUG.get(slug) : undefined;
}

/** The index's sections, in page order. */
export const INTEGRATION_GROUPS: IIntegrationGroup[] = [
  {
    key: 'databases',
    label: 'Databases',
    line: 'Relational servers queried live, and MongoDB copied on a schedule, each through a login that only reads.',
    icon: 'server'
  },
  {
    key: 'warehouses',
    label: 'Warehouses and engines',
    line: 'Cloud warehouses, Athena over S3 and ClickHouse, with no data moved.',
    icon: 'warehouse'
  },
  {
    key: 'apps',
    label: 'Spreadsheets and business apps',
    line: 'Sheets, forms, Excel online and your Tally books, copied on a schedule.',
    icon: 'file-spreadsheet'
  },
  {
    key: 'files',
    label: 'Files and APIs',
    line: 'Uploads you replace when they change, and any REST or GraphQL endpoint through an automation.',
    icon: 'layers'
  },
  {
    key: 'delivery',
    label: 'Alerts, digests and embeds',
    line: 'Where the answers go: email, Slack, WhatsApp, and boards inside your own product.',
    icon: 'bell'
  },
  {
    key: 'ai',
    label: 'AI',
    line: 'Claude, ChatGPT, Gemini and any MCP client working in your workspace, plus documents for Ask AI.',
    icon: 'sparkles'
  }
];

export function integrationsIn(group: IntegrationGroupKey): IIntegration[] {
  return INTEGRATIONS.filter((item) => item.group === group);
}

/** The three ways data gets in, in the order the strip shows them. */
export const DATA_MODES: IDataModeInfo[] = [
  {
    key: 'live',
    label: 'Live query',
    tag: 'Nothing copied',
    text: 'Charts, the SQL editor and Ask AI ask the database when they need an answer, so the numbers are as current as the source.'
  },
  {
    key: 'sync',
    label: 'Scheduled sync',
    tag: 'A copy kept current',
    text: 'Apps and MongoDB are read on the schedule you pick, from every 5 minutes to once a day, and the new copy is swapped in whole. A failed run keeps the last good one.'
  },
  {
    key: 'upload',
    label: 'Upload',
    tag: 'Yours until replaced',
    text: 'A file becomes tables in your workspace. Drop in a newer file to refresh it, and see any column changes before you finish.'
  }
];

/** The data pages that use one mode, for the index's strip. */
export function integrationsByMode(mode: DataMode): IIntegration[] {
  return INTEGRATIONS.filter((item) => item.current.mode === mode);
}

// ── The index page's words ──────────────────────────────────────────────────────────────────────

const SOURCE_COUNT = DATABASE_INTEGRATIONS.length + WAREHOUSE_INTEGRATIONS.length;

/** "five", for small counts the lead spells out. */
function spelled(count: number): string {
  const words = 'no one two three four five six seven eight nine ten eleven twelve'.split(' ');
  return words[count] ?? String(count);
}

export const INTEGRATIONS_INDEX = {
  hero: {
    kicker: 'Integrations',
    title: 'Plug in your data,',
    accent: 'send the answers out',
    lead: `${PRODUCT_NAME} reads from ${spelled(SOURCE_COUNT)} databases and warehouses, ${spelled(APP_INTEGRATIONS.length)} business apps and ${spelled(FILE_FORMATS.length)} kinds of file, then sends alerts and digests by email, Slack and WhatsApp. Claude, ChatGPT and Gemini can work in it too.`,
    boardCaption: 'Jump to a group'
  },
  directory: {
    eyebrow: 'The directory',
    title: 'Every integration',
    lead: 'Each one has its own page: what it does here, what to have ready, how the data stays current, and the guide to follow.',
    searchLabel: 'Find an integration',
    searchPlaceholder: 'Try Postgres, xlsx or Slack',
    empty: 'Nothing matches that. Try a database, a file type or a channel, or tell us what you use.'
  },
  modes: {
    eyebrow: 'How data gets in',
    title: 'Three ways in,',
    accent: 'one way to work',
    lead: 'However the data arrives, it ends up the same: tables you query in the SQL editor, build datasets on, chart, and guard with row and column rules.'
  },
  safety: {
    eyebrow: 'Safe by default',
    title: 'Built to read,',
    accent: 'not to write',
    items: [
      {
        title: 'Read-only by design',
        text: 'Queries are parsed before they run and anything that writes is refused. PostgreSQL, MySQL and MariaDB sessions also open read-only.'
      },
      {
        title: 'Secrets sealed',
        text: "Passwords, keys and tokens are encrypted with your workspace's own key and never sent back to the browser."
      },
      {
        title: 'Private networks guarded',
        text: 'Hosts on private or internal addresses are refused unless your installation allows them.'
      },
      {
        title: 'Tested step by step',
        text: 'Test connection checks the address, the network, encryption, sign-in, the database and the schema, and names the step that fails.'
      }
    ]
  },
  faq: [
    {
      question: `Does ${PRODUCT_NAME} copy my database?`,
      answer: [
        'Not your SQL databases. Those and the warehouses are queried live: each chart, SQL editor query or Ask AI answer asks the source.',
        'MongoDB is the exception. It speaks no SQL, so each collection is copied as a table on the schedule you pick, and charts read the copy.',
        'Apps and uploaded files are different. Google Sheets, Google Forms, Excel online, TallyPrime and Tally forms are kept as tables in storage that belongs to your workspace, refreshed by syncs; uploads are refreshed by a newer file.'
      ]
    },
    {
      question: 'Can it change data in my database?',
      answer: [
        'Not unless an admin allows it. Every query is checked before it runs, and anything that writes is refused while Allow DDL and DML is off, its default. Connect with a login that can only read and the database enforces the same thing itself.'
      ]
    },
    {
      question: 'My database is on a private network. Can I still connect?',
      answer: [
        "Private and internal addresses are refused unless whoever runs your installation allows them. Otherwise, connect through the database's public host name and let its port accept connections from the app."
      ]
    },
    {
      question: 'Which AI does Ask AI use?',
      answer: [
        "Ask AI answers through Anthropic's Claude models, with your organization's own key, so its requests are billed to your account.",
        'Separately, Claude, ChatGPT and Gemini can connect to your workspace as MCP clients, using the AI account of the person chatting.'
      ]
    },
    {
      question: "The source I need isn't listed. What now?",
      answer: [
        'If it has a REST or GraphQL API, an automation can pull it on a schedule. If it can export CSV, Excel or JSON, upload the file. If the data also lands in one of the databases above, connect that instead.'
      ]
    }
  ] satisfies IFaq[],
  missing: {
    title: "Don't see yours?",
    text: 'Tell us which source you need and what you would like to see from it.',
    link: { label: 'Ask for an integration', href: '/contact' }
  }
};
