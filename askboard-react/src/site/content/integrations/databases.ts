/**
 * The database connections: the five relational databases and MongoDB, then the cloud warehouses, the query
 * engine and the analytical database, in the connector picker's order. All are queried live except MongoDB,
 * which is copied on a schedule.
 *
 * Every field, default port, TLS mode and piece of setup advice is the registry's
 * (askboard-server/app/connections/registry.py). Which engines open a read-only session (PostgreSQL, MySQL,
 * MariaDB) comes from engines.py, and which ones Test connection checks for write rights (PostgreSQL, MySQL,
 * MariaDB, SQL Server, ClickHouse) from tester.py; MongoDB's copy, its limits and its checks from
 * app/connectors/mongodb.py and app/config.py.
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import {
  GUIDE,
  LIVE_CURRENT,
  LIVE_USES,
  liveSteps,
  SEC_GUARD,
  SEC_PARSED,
  SEC_SECRETS,
  SEC_STORAGE,
  SYNC_CURRENT,
  UPDATED,
  USE_ASK,
  USE_QUERY_COPY
} from './shared';
import { IIntegration, IIntegrationField } from './types';

// ── Shared by the host-based forms ──────────────────────────────────────────────────────────────

const LIVE = 'Queried live, nothing copied';
const USER_AND_PASSWORD = 'User name and password';
const HTTPS_ONLY = 'HTTPS, no host or port to open';

/** Host, Port, Database, Username, Password and the TLS box: the shape of every server form. */
function serverFields(port: string, tls: string, database?: IIntegrationField): IIntegrationField[] {
  return [
    { name: 'Host', note: "The server's public host name, such as db.example.com.", required: true },
    { name: 'Port', note: port },
    database ?? { name: 'Database', note: 'The database to open, such as analytics.' },
    { name: 'Username', note: `A login made for ${PRODUCT_NAME} alone.` },
    { name: 'Password', note: 'Stored encrypted.' },
    { name: 'Encrypt the connection (SSL/TLS)', note: tls }
  ];
}

const SERVER_FORM =
  'Enter the host, the database and the login. Leave Port empty for the default. Tick Encrypt the connection (SSL/TLS) if the server asks for it, then pick a mode.';

const READ_ONLY_PG =
  'Connect with a read-only login: GRANT SELECT on the schemas you want to share and no other rights.';
const SELECT_ONLY = 'Connect with a login that holds SELECT and nothing more, on just the databases you want to share.';

const VERIFY_NOTE =
  'With verify-ca the certificate must come from a trusted authority; verify-full also checks that it names the host you entered.';

// ── Relational databases ────────────────────────────────────────────────────────────────────────

const postgresql: IIntegration = {
  slug: 'postgresql',
  name: 'PostgreSQL',
  summary:
    'Connect PostgreSQL with a read-only login and chart its tables live, with nothing copied out of the database.',
  updated: UPDATED,
  group: 'databases',
  kind: 'Relational database',
  mark: { letters: 'Pg' },
  keywords: ['postgres', 'psql', 'supabase', 'neon'],
  title: 'Chart PostgreSQL',
  accent: 'where it lives',
  lead: `Point ${PRODUCT_NAME} at your PostgreSQL server once. From then on the SQL editor, charts, boards and Ask AI read the tables in place, through a session that opens read-only.`,
  glance: [
    ['Type', 'Relational database'],
    ['Data', LIVE],
    ['Default port', '5432'],
    ['TLS modes', 'require, verify-ca, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'terminal',
      title: 'SQL editor on the real tables',
      text: 'Browse schemas, tables and columns, then run SELECT queries in the SQL editor. The system schemas (pg_catalog, information_schema) stay out of the way.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'The form asks for the usual five things, plus whether to insist on encryption.',
    fields: serverFields(
      'Leave it empty for 5432.',
      'Tick it to insist on TLS, then pick require, verify-ca or verify-full. Left unticked, TLS is still used whenever the server offers it.'
    ),
    hint: READ_ONLY_PG
  },
  current: {
    ...LIVE_CURRENT,
    points: [
      ...LIVE_CURRENT.points,
      `Sessions carry the application name ${PRODUCT_NAME}, so they are easy to spot in pg_stat_activity.`
    ]
  },
  security: [
    'Every session opens read-only, and Test connection warns you if the login could still insert, update, delete or create.',
    SEC_PARSED,
    VERIFY_NOTE,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [{ title: 'Make a read-only login', text: READ_ONLY_PG }, ...liveSteps('PostgreSQL', SERVER_FORM)],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['redshift', 'mysql', 'clickhouse']
};

const mysql: IIntegration = {
  slug: 'mysql',
  name: 'MySQL',
  summary: 'Connect MySQL with a SELECT-only login and query it live from the SQL editor, charts, boards and Ask AI.',
  updated: UPDATED,
  group: 'databases',
  kind: 'Relational database',
  mark: { letters: 'My' },
  keywords: ['aurora', 'planetscale'],
  title: 'Put MySQL',
  accent: 'on the board',
  lead: `Connect a MySQL server once and every chart reads from it directly. ${PRODUCT_NAME} signs in with a login that can only SELECT, and opens each session read-only on top of that.`,
  glance: [
    ['Type', 'Relational database'],
    ['Data', LIVE],
    ['Default port', '3306'],
    ['TLS modes', 'require, verify-ca, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'terminal',
      title: "SQL editor in MySQL's own dialect",
      text: 'Queries are checked against MySQL syntax before they run, and the system schemas (mysql, sys, performance_schema) stay hidden from the schema browser.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'Five fields and one box. The database name is optional if the login can see the ones you need.',
    fields: serverFields(
      'Leave it empty for 3306.',
      'Tick it to insist on TLS, then pick require, verify-ca or verify-full. Left unticked, the connection is encrypted whenever the server supports it.'
    ),
    hint: SELECT_ONLY
  },
  current: LIVE_CURRENT,
  security: [
    "Each session opens read-only, and Test connection reads the login's grants and warns you if it holds more than reading rights.",
    SEC_PARSED,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [{ title: 'Make a SELECT-only login', text: SELECT_ONLY }, ...liveSteps('MySQL', SERVER_FORM)],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['mariadb', 'postgresql', 'sql-server']
};

const mariadb: IIntegration = {
  slug: 'mariadb',
  name: 'MariaDB',
  summary: 'Connect MariaDB with a SELECT-only login and chart it live, with the same form and checks as MySQL.',
  updated: UPDATED,
  group: 'databases',
  kind: 'Relational database',
  mark: { letters: 'Ma' },
  keywords: ['maria'],
  title: 'MariaDB, charted',
  accent: 'straight from the source',
  lead: 'MariaDB has its own place in the picker. It signs in the same way as MySQL, reports the MariaDB version it finds, and keeps every session read-only.',
  glance: [
    ['Type', 'Relational database'],
    ['Data', LIVE],
    ['Default port', '3306'],
    ['TLS modes', 'require, verify-ca, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'terminal',
      title: 'SQL editor and the schema browser',
      text: 'Browse databases and tables, run SELECT queries and save the ones worth keeping. Test connection names the MariaDB version it found.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'The same five fields as MySQL, and the same encryption choices.',
    fields: serverFields(
      'Leave it empty for 3306.',
      'Tick it to insist on TLS, then pick require, verify-ca or verify-full. Left unticked, the connection is encrypted whenever the server supports it.'
    ),
    hint: SELECT_ONLY
  },
  current: LIVE_CURRENT,
  security: [
    "Each session opens read-only, and Test connection reads the login's grants and warns you if it holds more than reading rights.",
    SEC_PARSED,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [{ title: 'Make a SELECT-only login', text: SELECT_ONLY }, ...liveSteps('MariaDB', SERVER_FORM)],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['mysql', 'postgresql', 'clickhouse']
};

const sqlServer: IIntegration = {
  slug: 'sql-server',
  name: 'Microsoft SQL Server',
  short: 'SQL Server',
  summary:
    'Connect Microsoft SQL Server with a db_datareader login and query it live in the SQL editor, charts and boards.',
  updated: UPDATED,
  group: 'databases',
  kind: 'Relational database',
  mark: { letters: 'MS' },
  keywords: ['mssql', 'sql server', 'tsql', 't-sql'],
  title: 'SQL Server data',
  accent: 'without the export step',
  lead: 'Stop exporting reports into spreadsheets. Connect Microsoft SQL Server with a login that only reads, and build charts on the live tables in T-SQL.',
  glance: [
    ['Type', 'Relational database'],
    ['Data', LIVE],
    ['Default port', '1433'],
    ['TLS modes', 'require, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'terminal',
      title: 'T-SQL in the SQL editor',
      text: 'Queries are parsed as T-SQL before they run. The system schemas and the built-in database roles are hidden from the schema browser.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'Host, port, database and a login, with encryption requested by default.',
    fields: serverFields(
      'Leave it empty for 1433.',
      'Tick it to require TLS, then pick require or verify-full. Left unticked, encryption is requested but not insisted on.'
    ),
    hint: 'Connect with a login whose only role is db_datareader.'
  },
  current: LIVE_CURRENT,
  security: [
    "Test connection checks the login's database permissions and warns you if it could insert, update, delete or alter.",
    SEC_PARSED,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [
    {
      title: 'Make a reader login',
      text: `Create a login for ${PRODUCT_NAME} whose only database role is db_datareader.`
    },
    ...liveSteps('Microsoft SQL Server', SERVER_FORM)
  ],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['postgresql', 'oracle', 'mysql']
};

const oracle: IIntegration = {
  slug: 'oracle',
  name: 'Oracle Database',
  short: 'Oracle',
  summary:
    'Connect Oracle Database by service name, over TCP or TLS, with a login that can only open a session and select.',
  updated: UPDATED,
  group: 'databases',
  kind: 'Relational database',
  mark: { letters: 'Or' },
  keywords: ['oracledb', 'tcps'],
  title: 'Read Oracle Database',
  accent: 'through a narrow door',
  lead: `Give ${PRODUCT_NAME} a login with CREATE SESSION and SELECT on the tables you want to share, and Oracle data reaches your boards with no export in between.`,
  glance: [
    ['Type', 'Relational database'],
    ['Data', LIVE],
    ['Default port', '1521, or 2484 with TLS'],
    ['TLS modes', 'require, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'terminal',
      title: 'Oracle SQL in the SQL editor',
      text: "Queries are parsed in Oracle's dialect before they run. SYS, SYSTEM and the other internal schemas are left out of the schema browser."
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'Oracle is opened by its service name rather than a database name.',
    fields: serverFields(
      'Leave it empty for 1521, or for 2484 when TLS is ticked.',
      "Tick it to connect over TLS (TCPS), then pick require, or verify-full to also match the server's certificate to the host.",
      { name: 'Service name', note: 'The service to open, such as ORCLPDB1.', required: true }
    ),
    hint: 'Connect with a login that has CREATE SESSION plus SELECT on the tables you want to share.'
  },
  current: LIVE_CURRENT,
  security: [
    "Oracle sessions here don't get a separate read-only switch, so the login's own rights are the lock that matters: CREATE SESSION and SELECT, nothing more.",
    SEC_PARSED,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [
    {
      title: 'Make a narrow login',
      text: 'Create a user with CREATE SESSION and SELECT on the tables you want to share, and no other rights.'
    },
    ...liveSteps(
      'Oracle Database',
      'Enter the host, the service name and the login. Leave Port empty for the default, and tick TLS if your listener uses TCPS.'
    )
  ],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['sql-server', 'postgresql', 'snowflake']
};

// ── The document database ───────────────────────────────────────────────────────────────────────
// MongoDB speaks no SQL, so unlike the servers above it is copied on a schedule, like the apps
// (askboard-server/app/connectors/mongodb.py): one table per collection, nested fields as columns of their own.

const MONGO_READ_ONLY = 'Connect with a login that has the read role on this one database and no other roles.';

const mongodb: IIntegration = {
  slug: 'mongodb',
  name: 'MongoDB',
  summary:
    'Connect MongoDB with a read-only login and get each collection as a table, copied on a schedule and ready to chart.',
  updated: '2026-12-26',
  group: 'databases',
  kind: 'Document database',
  mark: { letters: 'Mo' },
  keywords: ['mongo', 'atlas', 'nosql', 'document database', 'bson', 'mongodb+srv'],
  title: 'MongoDB collections,',
  accent: 'as tables you can chart',
  lead: `${PRODUCT_NAME} reads your MongoDB collections on a schedule and keeps each one as a table. Nested fields become columns of their own, so the SQL editor, charts and Ask AI work on documents the way they work on rows.`,
  glance: [
    ['Type', 'Document database'],
    ['Data', 'Copied on a schedule'],
    ['Default port', '27017'],
    ['Sign-in', 'Connection string, or user name and password'],
    ['Tables', 'One for each collection']
  ],
  uses: [
    {
      icon: 'layers',
      title: 'Documents become rows',
      text: 'Each collection becomes a table. A nested field such as customer.city becomes the column customer_city, lists are kept as JSON text, dates stay dates and _id becomes text.'
    },
    USE_QUERY_COPY,
    USE_ASK
  ],
  needs: {
    lead: 'A connection string or a host, then the database and which of its collections to copy.',
    fields: [
      { name: 'Connect with', note: 'A connection string (the default), or Host and port.' },
      {
        name: 'Connection string',
        note: 'It starts with mongodb:// or mongodb+srv://, like the one Atlas shows under Connect. Stored encrypted, password and all.',
        required: true
      },
      {
        name: 'Host, Port, Username, Password, Auth database',
        note: 'When you pick Host and port instead. Port is 27017 unless you change it, and Auth database is admin unless the login was made in another database.'
      },
      {
        name: 'Encrypt the connection (TLS)',
        note: 'No, Yes, or Yes without checking the certificate. Only with Host and port: a connection string carries its own setting.'
      },
      { name: 'Database', note: 'The database whose collections are copied, such as shop.', required: true },
      { name: 'Collections', note: 'Leave it empty for all of them, or list the ones you want with commas between.' },
      {
        name: 'Documents read for column types',
        note: "How many of each collection's newest documents decide its columns: 1,000 unless you change it, from 100 to 100,000."
      },
      { name: 'Keep it up to date', note: 'Every hour unless you pick another schedule.' }
    ],
    hint: MONGO_READ_ONLY
  },
  current: {
    ...SYNC_CURRENT,
    points: [
      ...SYNC_CURRENT.points.slice(0, 3),
      "One update copies at most 1,000,000 documents of each collection, the newest first, and reads for 20 minutes at most, unless your installation sets other limits. When a collection is cut short, the connection's card says which one and how much of it was copied."
    ]
  },
  security: [
    'Only reads are sent: listing the collections, counting their documents and finding them. Test connection warns you if the login could also insert, update or delete.',
    'Hosts on private networks, localhost included, are refused unless your installation allows them. That covers every host in a connection string and every server a mongodb+srv:// address leads to.',
    SEC_SECRETS,
    SEC_STORAGE
  ],
  steps: [
    {
      title: 'Make a read-only login',
      text: 'In MongoDB or Atlas, create a database user with the read role on the database you want to share, and no other roles.'
    },
    {
      title: 'Pick MongoDB',
      text: `In ${PRODUCT_NAME}, open Sources, choose Add source and pick MongoDB under Document databases.`
    },
    {
      title: 'Fill in the form',
      text: 'Paste the connection string, or enter the host and login. Then name the database, and list collections only if you want some of them.'
    },
    {
      title: 'Test, then connect',
      text: 'Test connection signs in, checks the login can read the database and lists the collections it will copy. Choose Connect and the first update runs straight away.'
    }
  ],
  guides: [GUIDE.connect, GUIDE.datasets, GUIDE.sqlLab],
  related: ['postgresql', 'google-sheets', 'clickhouse'],
  faq: [
    {
      question: 'Why is MongoDB copied instead of queried live?',
      answer: [
        `Charts, the SQL editor and Ask AI speak SQL, and MongoDB doesn't. A copy with one table per collection lets every part of ${PRODUCT_NAME} read it the same way, and keeps chart traffic off your database between updates.`
      ]
    },
    {
      question: 'What about fields that only some documents have?',
      answer: [
        "A collection's columns come from its newest documents, 1,000 unless you change it. A field a document doesn't have is left empty in its row. A field none of those documents has isn't copied, so raise Documents read for column types if rare fields matter.",
        'When a later document holds a different kind of value, the column widens to fit: whole numbers and decimals become decimals, and anything else mixed becomes text.'
      ]
    }
  ]
};

// ── Cloud warehouses, the query engine and the analytical database ──────────────────────────────

const snowflake: IIntegration = {
  slug: 'snowflake',
  name: 'Snowflake',
  summary:
    'Connect Snowflake with a key pair and a read-only role, then chart warehouse tables live without moving the data.',
  updated: UPDATED,
  group: 'warehouses',
  kind: 'Cloud data warehouse',
  mark: { letters: 'Sf' },
  keywords: ['snowflakecomputing', 'warehouse'],
  title: 'Snowflake on a key pair',
  accent: 'and a read-only role',
  lead: 'Snowflake is reached over HTTPS, so there is no host or port to open. Sign in with a key pair, pick the warehouse and role, and every chart runs as that role.',
  glance: [
    ['Type', 'Cloud data warehouse'],
    ['Data', LIVE],
    ['Reached over', HTTPS_ONLY],
    ['Sign-in', 'Key pair, password or access token'],
    ['Optional', 'Warehouse, role, schema']
  ],
  uses: [
    {
      icon: 'key',
      title: 'Three ways to sign in',
      text: 'A key pair (recommended), a password or a programmatic access token. Snowflake is retiring sign-in with a password alone, so the form starts on the key pair.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'An account, a database and a user, then the way that user signs in.',
    fields: [
      {
        name: 'Account identifier',
        note: 'Looks like myorg-myaccount. You can paste the account URL instead.',
        required: true
      },
      { name: 'Database', note: 'Such as ANALYTICS.', required: true },
      { name: 'Username', note: `A Snowflake user made for ${PRODUCT_NAME}.`, required: true },
      { name: 'Sign in with', note: 'Key pair (the default), Password or Programmatic access token.' },
      {
        name: 'Private key',
        note: "The .p8 key whose public half is set as the user's RSA_PUBLIC_KEY, with its passphrase if it has one. Stored encrypted."
      },
      { name: 'Warehouse, Role, Schema', note: 'Optional, such as COMPUTE_WH, ANALYST_ROLE and PUBLIC.' }
    ],
    hint: 'Connect with a read-only role: USAGE on the warehouse, the database and its schemas, plus SELECT on the tables.'
  },
  current: LIVE_CURRENT,
  security: [
    'Prefer a key pair: no password is stored at all, and the passphrase, if any, is encrypted along with the key.',
    "There is no host to open: the connection goes to Snowflake's own service over HTTPS.",
    SEC_PARSED,
    SEC_SECRETS
  ],
  steps: [
    {
      title: 'Make a role and a user',
      text: 'Create a role, grant it USAGE (warehouse, database, schemas) and SELECT (tables), then set RSA_PUBLIC_KEY on the user it signs in as.'
    },
    ...liveSteps(
      'Snowflake',
      'Enter the account identifier, database and user, keep Key pair selected and paste the private key. Add a warehouse, role or schema if you want them fixed.'
    )
  ],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['bigquery', 'redshift', 'athena']
};

const bigquery: IIntegration = {
  slug: 'bigquery',
  name: 'Google BigQuery',
  short: 'BigQuery',
  summary:
    'Connect Google BigQuery with a service account and set a cap that refuses any query that would bill more than you allow.',
  updated: UPDATED,
  group: 'warehouses',
  kind: 'Cloud data warehouse',
  mark: { letters: 'BQ' },
  keywords: ['bq', 'google cloud', 'gcp'],
  title: 'BigQuery, with a cap',
  accent: 'on every query',
  lead: 'BigQuery bills by the data a query scans. Connect it with a service account that can only view data and run jobs, and set the most one query may bill, so a careless query is refused before it starts.',
  glance: [
    ['Type', 'Cloud data warehouse'],
    ['Data', LIVE],
    ['Reached over', HTTPS_ONLY],
    ['Sign-in', 'Service account key (JSON)'],
    ['Cost guard', 'Most a query may bill, in GB']
  ],
  uses: [
    {
      icon: 'scale',
      title: 'A cap on what a query may bill',
      text: 'Fill in Most a query may bill, and BigQuery fails any query that would bill past that limit instead of running it. Turning off automatic data previews in the SQL editor saves more.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'A project, a service account key, and two optional settings that keep the bill in check.',
    fields: [
      { name: 'Project ID', note: 'Such as my-project-123.', required: true },
      { name: 'Default dataset', note: 'Optional, such as sales.' },
      {
        name: 'Service account key (JSON)',
        note: 'The whole JSON key of a service account with the BigQuery Data Viewer and BigQuery Job User roles. Stored encrypted.',
        required: true
      },
      { name: 'Location', note: 'Optional, such as US, EU or europe-west2.' },
      { name: 'Most a query may bill (GB)', note: 'Optional. Left empty, there is no limit.' }
    ],
    hint: 'Give the service account two roles, BigQuery Data Viewer and BigQuery Job User, and nothing else.'
  },
  current: LIVE_CURRENT,
  security: [
    'With Data Viewer and Job User only, the account can read tables and run queries but not change them.',
    'The billing cap is set on every query job, so no query can scan past it.',
    SEC_PARSED,
    SEC_SECRETS
  ],
  steps: [
    {
      title: 'Make a service account',
      text: 'In Google Cloud, make a service account holding just two roles, BigQuery Job User and BigQuery Data Viewer, then download its JSON key.'
    },
    ...liveSteps(
      'Google BigQuery',
      'Enter the project ID and paste the whole JSON key. Add a default dataset, a location and a billing cap if you want them.'
    )
  ],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['snowflake', 'athena', 'google-sheets'],
  faq: [
    {
      question: 'What happens when a query would go over the cap?',
      answer: [
        'BigQuery refuses it before it runs, and the error says why. Raise the cap on the connection, or narrow the query with a filter or a shorter date range.'
      ]
    },
    {
      question: 'Do previews in the SQL editor cost money?',
      answer: [
        "A preview is a query like any other. On a billed warehouse, tick No automatic data previews under the connection's Advanced settings, and previews only run when someone asks for them."
      ]
    }
  ]
};

const redshift: IIntegration = {
  slug: 'redshift',
  name: 'Amazon Redshift',
  short: 'Redshift',
  summary: 'Connect an Amazon Redshift cluster by its endpoint and chart its tables live with a SELECT-only login.',
  updated: UPDATED,
  group: 'warehouses',
  kind: 'Cloud data warehouse',
  mark: { letters: 'Rs' },
  keywords: ['aws', 'amazon'],
  title: 'Redshift clusters,',
  accent: 'charted live',
  lead: `Enter the cluster endpoint as the host and ${PRODUCT_NAME} talks to Redshift directly, in Redshift's own SQL, with no extract to schedule.`,
  glance: [
    ['Type', 'Cloud data warehouse'],
    ['Data', LIVE],
    ['Default port', '5439'],
    ['TLS modes', 'require, verify-ca, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'terminal',
      title: "Redshift's own dialect",
      text: 'Queries are parsed as Redshift SQL before they run, and the internal schemas (pg_catalog, pg_internal, pg_automv and the rest) stay out of the schema browser.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'The cluster endpoint stands in for the host. The rest is a normal database login.',
    fields: serverFields(
      'Leave it empty for 5439.',
      'Tick it to use TLS, then pick require, verify-ca or verify-full.',
      { name: 'Database', note: 'Leave it empty for dev.' }
    ).map((field) =>
      field.name === 'Host'
        ? { ...field, note: 'The cluster endpoint, such as examplecluster.abc123.us-east-1.redshift.amazonaws.com.' }
        : field
    ),
    hint: READ_ONLY_PG
  },
  current: LIVE_CURRENT,
  security: [
    "Redshift sessions here don't get a separate read-only switch, so the login's rights are the lock that matters: grant SELECT and nothing more.",
    SEC_PARSED,
    VERIFY_NOTE,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [{ title: 'Make a read-only login', text: READ_ONLY_PG }, ...liveSteps('Amazon Redshift', SERVER_FORM)],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['postgresql', 'athena', 'snowflake']
};

const athena: IIntegration = {
  slug: 'athena',
  name: 'Amazon Athena',
  short: 'Athena',
  summary:
    'Query data in Amazon S3 through Athena with a long-term IAM key, and chart it without moving a single file.',
  updated: UPDATED,
  group: 'warehouses',
  kind: 'Query engine',
  mark: { letters: 'At' },
  keywords: ['aws', 'amazon', 's3', 'glue', 'presto', 'trino'],
  title: 'Query S3 through Athena',
  accent: 'without moving a file',
  lead: `Athena runs SQL over the files you already keep in S3. Give ${PRODUCT_NAME} an IAM access key and a region, and the tables of your Glue catalog show up in the SQL editor, ready to chart.`,
  glance: [
    ['Type', 'Query engine'],
    ['Data', LIVE],
    ['Reached over', HTTPS_ONLY],
    ['Sign-in', 'IAM access key'],
    ['Results', "An S3 location, or the workgroup's"]
  ],
  uses: [
    {
      icon: 'search',
      title: 'The Glue catalog as a schema',
      text: 'Databases and tables from the Glue catalog appear in the schema browser, and queries run through your Athena workgroup.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: 'A region, an access key, and where Athena may write its results.',
    fields: [
      { name: 'AWS region', note: 'Such as us-east-1.', required: true },
      { name: 'Database', note: 'Leave it empty for default.' },
      {
        name: 'Access key ID',
        note: "A long-term key, which starts with AKIA. Temporary keys (ASIA) won't work.",
        required: true
      },
      { name: 'Secret access key', note: 'Stored encrypted.', required: true },
      {
        name: 'Query results location',
        note: 'Such as s3://my-athena-results/reports/. Leave it empty if the workgroup sets one.'
      },
      { name: 'Workgroup', note: 'Optional, such as primary.' }
    ],
    hint: 'Use a long-term IAM access key with rights to query through Athena, read the Glue catalog and the underlying data, and write query results.'
  },
  current: LIVE_CURRENT,
  security: [
    `Make an IAM user for ${PRODUCT_NAME} alone, so its key can be switched off without touching anything else.`,
    "There is no host to open: the connection goes to Athena's own service over HTTPS.",
    SEC_PARSED,
    SEC_SECRETS
  ],
  steps: [
    {
      title: 'Make an IAM user',
      text: 'Let it start Athena queries, read both the Glue catalog and the S3 data behind it, and write to the results location. Then create a long-term access key.'
    },
    ...liveSteps(
      'Amazon Athena',
      'Enter the region and the access key pair, then a results location unless the workgroup already sets one.'
    )
  ],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['redshift', 'bigquery', 'files']
};

const clickhouse: IIntegration = {
  slug: 'clickhouse',
  name: 'ClickHouse',
  summary:
    'Connect ClickHouse over its HTTP interface with a readonly user and put fast analytical queries on a board.',
  updated: UPDATED,
  group: 'warehouses',
  kind: 'Analytical database',
  mark: { letters: 'CH' },
  keywords: ['ch', 'olap'],
  title: 'ClickHouse speed',
  accent: 'on a board',
  lead: 'ClickHouse answers big aggregations quickly. Connect it with a user whose profile is read-only, and those answers drive charts, boards and Ask AI directly.',
  glance: [
    ['Type', 'Analytical database'],
    ['Data', LIVE],
    ['Default port', '8123, or 8443 with TLS'],
    ['TLS modes', 'require, verify-full'],
    ['Sign-in', USER_AND_PASSWORD]
  ],
  uses: [
    {
      icon: 'zap',
      title: 'Big tables, quick charts',
      text: 'Charts that add up large tables stay quick, because ClickHouse does the work and only the result comes back.'
    },
    ...LIVE_USES
  ],
  needs: {
    lead: "A host and a login, over ClickHouse's HTTP port.",
    fields: serverFields(
      'Leave it empty for 8123, or for 8443 when TLS is ticked.',
      'Tick it to use HTTPS, then pick require, or verify-full to check the certificate too.'
    ).map((field) => (field.name === 'Host' ? { ...field, note: 'Such as clickhouse.example.com.' } : field)),
    hint: 'Connect as a user whose settings profile has readonly = 1.'
  },
  current: LIVE_CURRENT,
  security: [
    "Test connection reads the user's readonly setting and warns you if it is off.",
    SEC_PARSED,
    SEC_SECRETS,
    SEC_GUARD
  ],
  steps: [
    {
      title: 'Make a readonly user',
      text: 'Give the user a settings profile with readonly = 1, and access to the databases you want to share.'
    },
    ...liveSteps('ClickHouse', SERVER_FORM)
  ],
  guides: [GUIDE.connect, GUIDE.sqlLab, GUIDE.rules],
  related: ['postgresql', 'bigquery', 'mariadb']
};

export const DATABASE_INTEGRATIONS: IIntegration[] = [postgresql, mysql, mariadb, sqlServer, oracle, mongodb];
export const WAREHOUSE_INTEGRATIONS: IIntegration[] = [snowflake, bigquery, redshift, athena, clickhouse];
