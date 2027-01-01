/**
 * Files and APIs: the five upload types on one family page, and the automation API step for sources that have
 * no connector of their own.
 *
 * Sources: the file types of the registry (askboard-server/app/connections/registry.py) and how uploads are
 * checked and stored (app/connections/files.py, app/sqllab/checker.py); the API step's fields
 * (app/workflows/catalog.py), its address check and secrets (executors.py, service.py).
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import { GUIDE, UPDATED } from './shared';
import { IIntegration } from './types';

const files: IIntegration = {
  slug: 'files',
  name: 'File uploads',
  metaTitle: 'CSV, Excel, JSON, Parquet and SQLite uploads',
  summary:
    'Turn an uploaded CSV, Excel workbook, JSON, Parquet or SQLite file into tables, then query, chart and share them like a database connection.',
  updated: UPDATED,
  group: 'files',
  kind: 'Upload',
  mark: { icon: 'file-spreadsheet' },
  keywords: ['csv', 'tsv', 'excel', 'xlsx', 'xls', 'json', 'jsonl', 'ndjson', 'parquet', 'sqlite', 'db', 'upload'],
  covers: ['CSV', 'Excel', 'JSON', 'Parquet', 'SQLite'],
  title: 'Drop a file,',
  accent: 'get a table',
  lead: `No database handy? A spreadsheet export or a database file works too. ${PRODUCT_NAME} checks it, turns it into tables and gives it a connection of its own.`,
  glance: [
    ['Type', 'Upload'],
    ['Data', 'Stored until you replace it'],
    ['Formats', 'CSV, Excel, JSON, Parquet, SQLite'],
    ['Size', 'Up to 200 MB by default'],
    ['Queried with', 'DuckDB, over Parquet']
  ],
  uses: [
    {
      icon: 'file-spreadsheet',
      title: 'Five kinds of file',
      text: 'CSV (comma or tab separated), Excel (.xlsx and .xls), JSON (an array or JSON Lines), Parquet, and whole SQLite databases.'
    },
    {
      icon: 'table',
      title: 'Tables, named for you',
      text: 'CSV, JSON and Parquet give one table; Excel gives one per sheet with data; SQLite keeps its own table names and leaves views out.'
    },
    {
      icon: 'terminal',
      title: 'Queried like a database',
      text: 'Files are stored as Parquet and queried with DuckDB, so the SQL editor, datasets, charts and row rules work as they do on a server.'
    }
  ],
  needs: {
    lead: 'Each upload is a connection of its own, and the form is short.',
    fields: [
      {
        name: 'Type',
        note: 'Pick the format (CSV, Excel, JSON, Parquet or SQLite) under Files when you add a source.',
        required: true
      },
      {
        name: 'The file',
        note: 'Drop it on the upload area or browse for it. Up to 200 MB, unless your administrator set another limit.',
        required: true
      },
      {
        name: 'Name',
        note: 'Empty takes the file name. It also names the table, and any character other than a letter, digit or underscore becomes an underscore there.'
      }
    ],
    hint: 'Put column names on the first row, keep each column to a single type of value, and remove total rows and notes around the data.'
  },
  current: {
    eyebrow: 'How data stays current',
    title: 'Fixed until',
    accent: 'you replace it',
    text: "An uploaded file doesn't change on its own. To refresh it, edit the connection and drop in the newer file. If the columns changed, you see which were added, removed or retyped before you finish.",
    mode: 'upload',
    points: [
      'CSV text is read correctly in UTF-8, in the Windows encoding Excel saves, and in UTF-16.',
      'Table names are set once, so renaming the connection never breaks a chart.',
      'For data that changes every day, connect its database instead, or let an automation load the file.'
    ]
  },
  security: [
    'Every file is checked against the type you picked before anything is saved, and an empty file is refused.',
    'Files are stored as Parquet in storage that belongs to your workspace alone, and the original upload is not kept.',
    "Queries on a file can't reach the disk or the network: file-reading functions, ATTACH, COPY and the like are refused.",
    'Row and column rules apply to files exactly as they do to databases.'
  ],
  steps: [
    {
      title: 'Prepare the file',
      text: 'Column names on the first row, a single type of value in each column, real dates, and no totals or notes.'
    },
    {
      title: 'Pick the type',
      text: 'Open Sources, choose Add source, and pick the matching type under Files.'
    },
    {
      title: 'Drop it in and name it',
      text: 'Drop the file on the upload area. The name you give becomes the table name, so keep it short.'
    },
    {
      title: 'Connect',
      text: 'The file is checked, read and saved, and the connection appears on the Sources page, ready for a dataset.'
    }
  ],
  guides: [GUIDE.upload, GUIDE.datasets, GUIDE.sqlLab],
  related: ['google-sheets', 'microsoft-excel', 'rest-apis']
};

const restApis: IIntegration = {
  slug: 'rest-apis',
  name: 'REST and GraphQL APIs',
  summary:
    'Pull records from any REST or GraphQL endpoint with an automation step, follow its pages, and store them on a schedule.',
  updated: UPDATED,
  group: 'files',
  kind: 'Automation step',
  mark: { icon: 'code' },
  keywords: ['api', 'rest', 'graphql', 'webhook', 'http', 'json', 'endpoint'],
  title: 'Pull from any API',
  accent: 'on a schedule',
  lead: "For a source with no connector, an automation's API step calls the endpoint, follows its pages, and hands the records on to be cleaned, joined and stored where charts can read them.",
  glance: [
    ['Type', 'Automation input step'],
    ['Data', 'Loaded on every run'],
    ['Methods', 'GET or POST'],
    ['Sign-in', 'Bearer token, API key header or Basic'],
    ['Pages', 'Next link, page number or cursor']
  ],
  uses: [
    {
      icon: 'globe',
      title: 'REST or GraphQL',
      text: 'GET or POST to any https endpoint. For GraphQL, send the query in the body as {"query": "..."}.'
    },
    {
      icon: 'workflow',
      title: 'Shape it on the way',
      text: 'Filter, join, deduplicate or reshape the records in the next steps, visually or with a pandas function.'
    },
    {
      icon: 'database',
      title: 'Store it for charts',
      text: 'End with Store to Database or a workspace dataset, then chart it like any other source.'
    }
  ],
  needs: {
    lead: "The API step's settings, in the automation builder.",
    fields: [
      { name: 'Endpoint URL', note: 'An https address, such as https://api.company.com/orders.', required: true },
      { name: 'HTTP Method', note: 'GET (the default) or POST.' },
      { name: 'Authentication Type', note: 'None, Bearer token, API key header or Basic auth.' },
      { name: 'Headers, Query Parameters, Body', note: 'Optional, each written as JSON. The body is for POST.' },
      {
        name: 'Records Path',
        note: 'Where the list of records sits in the reply, such as data.items. Empty when the reply is the list.'
      },
      {
        name: 'Pagination',
        note: 'None, Next link in reply, Page number or Cursor, up to 50 pages (10 by default).'
      },
      { name: 'Request Timeout', note: '1 to 120 seconds, 30 by default.' }
    ],
    hint: 'The endpoint must be https and on the public internet, unless your installation allows private addresses.'
  },
  current: {
    eyebrow: 'How data stays current',
    title: 'Fresh on every run',
    accent: 'of the automation',
    text: 'The endpoint is called each time the automation runs, on its schedule or when someone runs it by hand. What the last step stores is what charts read until the next run.',
    mode: 'sync',
    points: [
      'Schedule it from every few minutes to monthly, or with a cron pattern, once the automation is published.',
      "A failed run is tried again, three times by default, and every run is listed with each step's status.",
      'Output steps can email, post to Slack or message on WhatsApp when a run succeeds or fails.'
    ]
  },
  security: [
    'Tokens, API keys and passwords are taken out of the automation when it is saved and kept encrypted on their own.',
    'The address is checked before every call: private and internal addresses are refused, and only https is allowed unless your installation allows private networks.',
    'A dry run skips the API step, so testing a change never calls the endpoint.',
    'An automation saved by Ask AI or an AI client needs a person to approve it before it can be published.'
  ],
  steps: [
    {
      title: 'Start an automation',
      text: 'Open Automations, create one and put an API step on the canvas as its input.'
    },
    {
      title: 'Point it at the endpoint',
      text: 'Enter the URL, method and authentication, then the records path and how pages are followed.'
    },
    {
      title: 'Add the rest',
      text: 'Clean or join the records, and end with Store to Database or a dataset so charts can read them.'
    },
    {
      title: 'Run, then schedule',
      text: 'Run it once by hand, check the run, then set a schedule and publish.'
    }
  ],
  guides: [GUIDE.workflows, GUIDE.datasets, GUIDE.alerts],
  related: ['files', 'postgresql', 'slack']
};

/** The upload formats, for the index's counts ("five kinds of file"). */
export const FILE_FORMATS: string[] = files.covers ?? [];

export const FILE_INTEGRATIONS: IIntegration[] = [files, restApis];
