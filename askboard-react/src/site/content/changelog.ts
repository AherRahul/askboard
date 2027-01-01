/**
 * The changelog `/changelog`: every release of the product, newest first, written for the people who use it.
 *
 * The releases follow the product's real history (the repository's commits, one release per change that
 * reached users), reworded as plain release notes: what is new, what got better and what was fixed. Work that
 * only matters to us (server internals, tests, tooling, set-up of development machines) is left out.
 *
 * Each change carries a tag and the part of the product it touches ("Team chat", "SQL editor"), so the page can
 * filter by tag and the reader can scan by area. Dates are YYYY-MM-DD; the page groups releases that share a
 * date under one heading.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { GRACE_DAYS, INSIGHT_AI_PROVIDER, listText, MCP_CLIENTS, TRIAL_DAYS } from './facts';

export type ChangeTag = 'new' | 'improved' | 'fixed';

/** The tags in the filter's order, with the label the page prints. */
export const TAGS: { key: ChangeTag; label: string; plural: string }[] = [
  { key: 'new', label: 'New', plural: 'new' },
  { key: 'improved', label: 'Improved', plural: 'improved' },
  { key: 'fixed', label: 'Fixed', plural: 'fixed' }
];

export interface IChange {
  tag: ChangeTag;
  /** The part of the product it touches, as the app names it. */
  area: string;
  text: string;
}

export interface IRelease {
  /** The anchor on the page (#team-chat-and-app-connectors). */
  id: string;
  /** YYYY-MM-DD */
  date: string;
  title: string;
  /** One or two sentences on what the release is about. */
  summary: string;
  changes: IChange[];
}

export const HERO = {
  kicker: 'Changelog',
  title: `What is new in ${PRODUCT_NAME},`,
  accent: 'release by release',
  lead: 'Every change that reached your workspace, newest first. Each line says whether it is new, an improvement to something you already use, or a fix.',
  subscribe: 'Get product updates by email',
  latestCaption: 'Latest release'
};

export const CLOSING = {
  kicker: 'Stay in the loop',
  title: 'Hear about the next one',
  accent: 'first',
  line: 'A short email now and then when something new ships. You can leave the list at any time.',
  button: 'Subscribe to product updates',
  docs: 'Read the docs',
  status: 'Check system status'
};

/** Newest first. */
export const RELEASES: IRelease[] = [
  {
    id: 'currencies-and-exchange-rates',
    date: '2026-12-26',
    title: 'Currencies and exchange rates',
    summary:
      'Money from many currencies now adds up. Keep your exchange rates in one place, mark the columns that hold money, and every chart and board shows the amounts in the currency you choose.',
    changes: [
      {
        tag: 'new',
        area: 'Settings',
        text: 'Currencies & exchange rates: add rates by hand, import them from a CSV file (checked before anything is saved) or download them all. Installations that offer it can bring in reference rates every day.'
      },
      {
        tag: 'new',
        area: 'Settings',
        text: 'Choose whether each row converts at the average rate of its own month or at the latest rate, and change the base currency the rates are written against.'
      },
      {
        tag: 'new',
        area: 'Datasets',
        text: "Tag a money column with its currency, or point it at the column that holds each row's currency. Columns you don't tag are never converted."
      },
      {
        tag: 'new',
        area: 'Charts',
        text: 'The chart currency is now "Show amounts in", a searchable list of every currency. Tagged money columns are converted into it, and a short note under the chart says how.'
      },
      {
        tag: 'new',
        area: 'Boards',
        text: 'Give a board its own currency, and let viewers switch it from the top of the board. The pick stays in the link, so a shared link and a downloaded PDF show the same currency.'
      },
      {
        tag: 'improved',
        area: 'Charts',
        text: 'Lakhs and crores are kept for rupees. In an English (India) workspace, dollars and other currencies are grouped in thousands: $9,671,977 and $9.7M.'
      },
      {
        tag: 'improved',
        area: 'Settings',
        text: 'The workspace currency can be any active currency, with a search box to find it.'
      }
    ]
  },
  {
    id: 'a-new-look',
    date: '2026-12-26',
    title: 'A new look, and a fuller website',
    summary: `${PRODUCT_NAME} now looks the same everywhere: the app, the sign-in pages and the website share one paper, ink and saffron design. The website gains a page for every integration and pages for support, partners and how we handle your data.`,
    changes: [
      {
        tag: 'improved',
        area: 'Appearance',
        text: 'The app takes on the website look: a warm paper page, ink buttons, a saffron mark on the item you are on, and a new heading typeface that stays easy to read at small sizes.'
      },
      {
        tag: 'improved',
        area: 'Appearance',
        text: 'The workspace themes are now called Paper, Night, Indigo and Sand. Paper is the starting look, and every accent colour still works with each of them.'
      },
      {
        tag: 'improved',
        area: 'Appearance',
        text: 'Links in the app carry a saffron underline, and a field you are typing in gets a soft saffron glow.'
      },
      {
        tag: 'improved',
        area: 'Boards',
        text: 'The ten board themes have new names. Boards you already saved keep the theme they had.'
      },
      {
        tag: 'improved',
        area: 'Home',
        text: 'The count cards say in plain words what they count.'
      },
      {
        tag: 'improved',
        area: 'Sign-in',
        text: 'Signing up, signing in and resetting a password now happen on pages that match the website.'
      },
      {
        tag: 'new',
        area: 'Website',
        text: 'An integrations directory, with a page for each database, warehouse, app, file type, alert channel and AI client: what it does, what you need and how the data stays current.'
      },
      {
        tag: 'new',
        area: 'Website',
        text: 'New pages for support and reply times, partners, the trust center, a security pack you can print, and a Data Processing Addendum.'
      }
    ]
  },
  {
    id: 'team-chat-and-app-connectors',
    date: '2026-12-25',
    title: 'Team chat, documents and app connectors',
    summary:
      'Talk about the numbers right where they live, give Ask AI your own documents to read, and keep copies of spreadsheets, forms and TallyPrime books up to date without uploading files by hand.',
    changes: [
      {
        tag: 'new',
        area: 'Team chat',
        text: 'Channels and direct messages, with @mentions, chart cards you can post into a conversation, and messages you can edit or delete.'
      },
      {
        tag: 'new',
        area: 'Team chat',
        text: 'Messages arrive live, unread channels are marked, a bell collects your notifications, and you can mute a conversation for a while.'
      },
      {
        tag: 'new',
        area: 'Team chat',
        text: 'A Discuss panel on every board, and alerts that can post straight into a team chat channel.'
      },
      {
        tag: 'new',
        area: 'Documents',
        text: 'Upload PDFs and text files into collections. Pages are indexed in the background, and Ask AI can search them while it answers.'
      },
      {
        tag: 'new',
        area: 'App connectors',
        text: 'Google Sheets, Google Forms, Excel Online, TallyPrime and Tally forms (tally.so), each kept as a copy that refreshes on the schedule you pick.'
      },
      {
        tag: 'new',
        area: 'App connectors',
        text: 'Update now, a history of every sync, and a small program for the Tally computer that sends your books across.'
      },
      {
        tag: 'new',
        area: 'Usage',
        text: 'A usage page for the whole workspace and a usage dialog on each board, so you can see which boards people really open.'
      },
      {
        tag: 'new',
        area: 'What-if',
        text: 'Sliders, inputs and dropdowns whose values feed chart formulas. The values travel with the page address, saved views, public links and exports.'
      },
      {
        tag: 'new',
        area: 'Story Deck',
        text: 'Turn a board into slides: each slide keeps a tab with its filters and a short note on what to notice, and the deck plays full screen.'
      }
    ]
  },
  {
    id: 'image-limits-and-workspace-deletes',
    date: '2026-12-25',
    title: 'Clearer image limits and complete workspace deletes',
    summary: 'Two fixes: attached images fail early with a clear message, and deleting a workspace leaves nothing behind.',
    changes: [
      {
        tag: 'fixed',
        area: 'Ask AI',
        text: 'Images between 5 and 10 MB could be accepted and then fail at the AI provider. The composer now stops images over 5 MB before you send, and says why. Other files can still be up to 10 MB.'
      },
      {
        tag: 'fixed',
        area: 'Workspaces',
        text: 'Deleting a workspace now also removes its Ask AI attachments and the files uploaded to its automations, not only its connections and uploads.'
      }
    ]
  },
  {
    id: 'plans-and-the-website',
    date: '2026-12-25',
    title: 'Plans, a free trial and this website',
    summary: `Every new workspace starts with a ${TRIAL_DAYS}-day free trial, the Team plan and Enterprise are available, and the product has a public home with documentation.`,
    changes: [
      {
        tag: 'new',
        area: 'Plans',
        text: `A ${TRIAL_DAYS}-day free trial with every feature switched on, then ${GRACE_DAYS} days of grace to choose the Team plan or Enterprise.`
      },
      {
        tag: 'new',
        area: 'Plans',
        text: 'A plan card in Settings > General, an Upgrade button that opens the pricing page, a banner for admins during the grace days, and a "Not in your plan" mark in Settings > Features.'
      },
      {
        tag: 'new',
        area: 'Plans',
        text: 'A workspace that runs out of time is locked, not emptied: nothing is deleted, and everything opens again as soon as a plan starts. Its public links, embeds, TV screens, AI connections and schedules pause while it is locked.'
      },
      {
        tag: 'new',
        area: 'Website',
        text: 'The public website, with live example boards anyone can open, a security page, a blog with an RSS feed, and the privacy, terms and cookie documents.'
      },
      {
        tag: 'new',
        area: 'Docs',
        text: 'Searchable documentation, with a guide for each part of the product and the steps in order.'
      },
      {
        tag: 'new',
        area: 'Product updates',
        text: 'Sign up for occasional emails about new releases. The address is only added once you confirm it.'
      },
      {
        tag: 'improved',
        area: 'Website',
        text: 'The site now loads only its own code: the first download fell from 1.95 MB to 281 kB. Its fonts come with the site instead of from an outside font service.'
      }
    ]
  },
  {
    id: 'python-lab',
    date: '2026-12-25',
    title: 'Python editor',
    summary:
      'Write Python over the results of your SQL queries, with each run kept in its own sealed container.',
    changes: [
      {
        tag: 'new',
        area: 'Python editor',
        text: 'An editor with tabs, a panel of SQL sources with a preview, and a live log while your script runs.'
      },
      {
        tag: 'new',
        area: 'Python editor',
        text: 'Results as tables, images, interactive Plotly charts, JSON or text. Save an output as a dataset, or keep the code as a script with versions.'
      },
      {
        tag: 'new',
        area: 'Python editor',
        text: 'Every run gets its own container with no network access, a read-only system, no extra privileges, and limits on memory, processes and time.'
      },
      {
        tag: 'new',
        area: 'Python editor',
        text: 'Environments with a base set of data packages, and checks and one-click formatting before you run.'
      },
      {
        tag: 'improved',
        area: 'Automations',
        text: 'The Python Script step now runs in the same sealed container, taking the table from the step before it and passing its result on.'
      }
    ]
  },
  {
    id: 'alerts-reports-and-workflows',
    date: '2026-12-25',
    title: 'Alerts, digests, integrations and automations',
    summary: 'Hear about it when a number moves, get digests on a schedule, and chain the steps you repeat every week.',
    changes: [
      {
        tag: 'new',
        area: 'Alerts',
        text: 'Conditions on datasets, charts and boards, delivered by email, Slack or WhatsApp, with retries and a log of every delivery.'
      },
      {
        tag: 'new',
        area: 'Digests',
        text: 'Scheduled digests of charts and boards, plus Send now when you need one straight away.'
      },
      {
        tag: 'new',
        area: 'Schedules',
        text: 'Write a schedule as a plain phrase or a cron line, in your own time zone, and see the next runs before you save.'
      },
      {
        tag: 'new',
        area: 'Integrations',
        text: 'Your own email server, Slack and WhatsApp in Settings > Integrations. Each is checked when you save, and you can send a test.'
      },
      {
        tag: 'new',
        area: 'Automations',
        text: 'A visual builder with 17 kinds of steps, checks before you publish, versions, schedules, dry runs, retries and a run history. The owner gets an email if the last retry fails.'
      },
      {
        tag: 'new',
        area: 'Ask AI',
        text: 'Ask AI and connected AI clients can now read and set up schedules and automations. An approval lapses if what it was about changes first.'
      },
      {
        tag: 'improved',
        area: 'Security',
        text: 'Admins can limit email alerts and digests to the email domains they trust.'
      }
    ]
  },
  {
    id: 'ai-connectors',
    date: '2026-12-25',
    title: 'AI connectors (MCP)',
    summary: `Use ${listText(MCP_CLIENTS)} with your workspace, signed in as yourself and held to the same rules as you.`,
    changes: [
      {
        tag: 'new',
        area: 'AI connectors',
        text: 'Every workspace can serve AI clients over MCP. A client works as the member who connected it, with their role and their row and column rules.'
      },
      {
        tag: 'new',
        area: 'AI connectors',
        text: 'Connect by signing in through the client (OAuth), or with a personal key confirmed by a code we email you. Keys always expire.'
      },
      {
        tag: 'new',
        area: 'AI connectors',
        text: 'A workspace policy for admins: connectors on or off, which tools and scopes clients get, allowed client hosts, raw SQL, which changes need approval, a daily cap, and how long keys last.'
      },
      {
        tag: 'new',
        area: 'Settings',
        text: 'Settings > AI connectors, with set-up steps for each client, your keys and connected apps, the policy, and a record of activity and changes.'
      },
      {
        tag: 'improved',
        area: 'Security',
        text: 'Removing a member, or turning off their sign-in, ends their AI connections at once.'
      },
      {
        tag: 'improved',
        area: 'AI log',
        text: 'The approval page names the AI connection that asked, and the AI log opens already filtered when you follow a link to it.'
      }
    ]
  },
  {
    id: 'insight-ai',
    date: '2026-12-24',
    title: 'Ask AI',
    summary: 'Ask questions about your data in plain English, and see exactly how every answer was worked out.',
    changes: [
      {
        tag: 'new',
        area: 'Ask AI',
        text: 'Answers stream in with their steps, tables and charts, and "Sources and steps" shows the query behind each one.'
      },
      {
        tag: 'new',
        area: 'Ask AI',
        text: 'Follow-up suggestions, a picker for which data to ask about, attachments, and conversations you can share.'
      },
      {
        tag: 'new',
        area: 'Ask AI',
        text: 'Changes the AI proposes wait for a person to approve them, expire if no one does, and can be undone afterwards.'
      },
      {
        tag: 'new',
        area: 'Data glossary',
        text: 'Describe your tables and columns once, and save verified answers: a question plus the SQL your team has checked gives the right result.'
      },
      {
        tag: 'new',
        area: 'AI log',
        text: 'A record of what the AI was asked and what it did, for admins to review.'
      },
      {
        tag: 'new',
        area: 'Settings',
        text: `Add your organization's own AI provider key in Settings > Integrations. In this release that is ${INSIGHT_AI_PROVIDER}.`
      }
    ]
  },
  {
    id: 'roles-security-and-audit',
    date: '2026-12-24',
    title: 'Roles, access rules, two-step sign-in and the audit trail',
    summary: 'Decide exactly who sees what, protect every account, and keep a record that nobody can edit.',
    changes: [
      {
        tag: 'new',
        area: 'Members',
        text: 'Invite people by link or by email, or create an account for someone with a temporary password.'
      },
      {
        tag: 'new',
        area: 'Roles',
        text: 'Custom roles built right by right, and scopes that limit a role to chosen sources, datasets, charts and boards.'
      },
      {
        tag: 'new',
        area: 'Access rules',
        text: 'Row rules and hidden columns, applied to charts, boards, public links, TV screens, exports and dataset previews.'
      },
      {
        tag: 'new',
        area: 'Two-step sign-in',
        text: 'Use any authenticator app, with recovery codes. Admins can require it for the workspace, and reset it for a member who lost their phone.'
      },
      {
        tag: 'new',
        area: 'Account',
        text: 'See every device you are signed in on, and sign any of them out.'
      },
      {
        tag: 'new',
        area: 'Audit trail',
        text: 'Sign-ins, changes and data access in one log, with filters and CSV export.'
      },
      {
        tag: 'new',
        area: 'Encryption keys',
        text: 'Each workspace has its own encryption key for stored secrets, and admins can rotate it.'
      },
      {
        tag: 'new',
        area: 'Settings',
        text: 'Security, Governance, Workspace features, Appearance (themes, accent color, density, logo and a report footer) and a danger zone.'
      },
      {
        tag: 'fixed',
        area: 'Appearance',
        text: 'Dialogs no longer lighten the page behind them in dark themes.'
      }
    ]
  },
  {
    id: 'sharing-and-tv-screens',
    date: '2026-12-23',
    title: 'Sharing, embeds, exports and TV screens',
    summary: 'Get a board in front of the people who need it: in a link, on your own site, on paper or on the office TV.',
    changes: [
      {
        tag: 'new',
        area: 'Sharing',
        text: 'Share with people by role, or with a public link that can have a password, an expiry date, locked or editable filters, and a PDF download. Turn a link off or replace it at any time.'
      },
      {
        tag: 'new',
        area: 'Embeds',
        text: 'Embed boards on sites you trust, with row filters signed for each viewer.'
      },
      {
        tag: 'new',
        area: 'Exports',
        text: 'Download a board as a PDF, and chart data or dataset rows as CSV, through download links that expire.'
      },
      {
        tag: 'new',
        area: 'TV screens',
        text: 'Pair a TV with a short code, choose the boards it shows, and pause, play or remove it from your desk.'
      },
      {
        tag: 'improved',
        area: 'Audit trail',
        text: 'Sharing actions are recorded, and requests for TV codes and exports are rate limited.'
      }
    ]
  },
  {
    id: 'dashboards',
    date: '2026-12-23',
    title: 'Boards',
    summary: 'Put charts together on a board, filter them as one, and open live examples without signing up.',
    changes: [
      {
        tag: 'new',
        area: 'Boards',
        text: 'A list with grid and list views, search, sort, import and export.'
      },
      {
        tag: 'new',
        area: 'Boards',
        text: 'An editor on a 12-column grid with tabs, text blocks, filters and versions. Unsaved work is recovered after a crash, and you are warned if someone else saved first.'
      },
      {
        tag: 'new',
        area: 'Boards',
        text: 'Click a value in one chart to filter the rest, keep saved views and favorites, and refresh on a schedule.'
      },
      {
        tag: 'new',
        area: 'Live examples',
        text: 'Seven example boards on sample data that anyone can open from the website.'
      },
      {
        tag: 'improved',
        area: 'Charts',
        text: 'Add to board in the chart editor opens the board with the chart already placed, ready to save.'
      },
      { tag: 'fixed', area: 'Charts', text: 'Currency axes no longer mix full and shortened numbers.' },
      { tag: 'fixed', area: 'Tables', text: 'Totals no longer add up percentage columns.' },
      { tag: 'fixed', area: 'Big Number', text: 'The label shows once instead of twice.' },
      { tag: 'fixed', area: 'Quick launcher', text: 'Ctrl+K no longer opens a result left over from the previous search.' }
    ]
  },
  {
    id: 'charts',
    date: '2026-12-23',
    title: 'Charts',
    summary: 'Build charts on your datasets with drag and drop, and see the query behind every one.',
    changes: [
      {
        tag: 'new',
        area: 'Charts',
        text: 'A chart list with search, filters, and grid and list views.'
      },
      {
        tag: 'new',
        area: 'Charts',
        text: 'An editor with drag and drop fields, calculated fields, aggregations, time grains, filters and date presets, and a live preview with Show query.'
      },
      {
        tag: 'new',
        area: 'Charts',
        text: 'Twelve chart types drawn in the browser: bar, line, pie, scatter, bubble, funnel, waterfall, gauge, world map, big number, table and pivot.'
      },
      {
        tag: 'new',
        area: 'Charts',
        text: 'Undo and redo, CSV export, full screen, and Ctrl+S to save.'
      },
      {
        tag: 'improved',
        area: 'Datasets',
        text: '"Most used" now sorts datasets by how many charts really use them.'
      }
    ]
  },
  {
    id: 'datasets',
    date: '2026-12-22',
    title: 'Datasets',
    summary: 'Turn a table or a query into something everyone can chart, with metrics defined once.',
    changes: [
      {
        tag: 'new',
        area: 'Datasets',
        text: 'Make a dataset out of any table or any SQL you write, then add calculated columns and metrics as [column] formulas.'
      },
      {
        tag: 'new',
        area: 'Datasets',
        text: 'Import a snapshot of the data and refresh it, in full or just the new rows, on a schedule.'
      },
      {
        tag: 'new',
        area: 'Datasets',
        text: "A warning when the source's columns change, and a check before a change would break the charts that use them."
      },
      {
        tag: 'new',
        area: 'SQL editor',
        text: 'Save a query as a dataset, and open any dataset back in the SQL editor.'
      },
      {
        tag: 'improved',
        area: 'Layout',
        text: 'A denser layout across the app, so more of your work fits on each screen.'
      }
    ]
  },
  {
    id: 'sql-lab',
    date: '2026-12-22',
    title: 'SQL editor, Query library and Run history',
    summary: 'Write SQL against your connections, with checks that keep your data safe.',
    changes: [
      {
        tag: 'new',
        area: 'SQL editor',
        text: 'An editor with tabs that survive a reload, autocomplete from your schema, and a schema browser.'
      },
      {
        tag: 'new',
        area: 'SQL editor',
        text: 'Results in a fast grid, an execution log, query stats, Explain plans, Format and CSV export.'
      },
      {
        tag: 'new',
        area: 'SQL editor',
        text: 'Every query is checked before it runs: read-only unless the connection allows more, with row limits, time limits and allowed schemas.'
      },
      {
        tag: 'new',
        area: 'Query library',
        text: 'Save, search and reuse queries, and filter or export your run history.'
      },
      {
        tag: 'new',
        area: 'SQL editor',
        text: 'A phone layout with a compact toolbar and the schema in a sheet.'
      },
      {
        tag: 'improved',
        area: 'Keyboard',
        text: 'Ctrl+K stays with the editor while you are typing in it.'
      }
    ]
  },
  {
    id: 'connect-your-data',
    date: '2026-12-22',
    title: 'Connect your data',
    summary: 'Bring in a database, a warehouse or a file, and test the connection before you save it.',
    changes: [
      {
        tag: 'new',
        area: 'Sources',
        text: 'Connect the warehouses (Snowflake, BigQuery, Redshift and Athena) and the databases (PostgreSQL, MySQL, Oracle, SQL Server and ClickHouse).'
      },
      {
        tag: 'new',
        area: 'Files',
        text: 'Upload CSV, Excel and SQLite files, with progress as they upload.'
      },
      {
        tag: 'new',
        area: 'Sources',
        text: 'A step-by-step connection test before you save, and a health check every 6 hours after.'
      },
      {
        tag: 'new',
        area: 'Sources',
        text: 'Passwords and keys are stored encrypted, and addresses on private networks are refused.'
      },
      {
        tag: 'new',
        area: 'Sources',
        text: 'Grid and table views, filters, sorting and CSV export. Edit, duplicate or delete a connection, with a check of what depends on it first.'
      }
    ]
  },
  {
    id: 'accounts-and-workspaces',
    date: '2026-12-22',
    title: 'Accounts and workspaces',
    summary: `The first release: sign up, get a workspace at its own address, and find your way around ${PRODUCT_NAME}.`,
    changes: [
      {
        tag: 'new',
        area: 'Accounts',
        text: 'Sign up with a code sent to your email, sign in with a password or a magic link, and reset a forgotten password.'
      },
      {
        tag: 'new',
        area: 'Workspaces',
        text: 'Each workspace has its own web address, and you can look up every workspace your email belongs to.'
      },
      {
        tag: 'new',
        area: 'Security',
        text: 'Passwords stored as Argon2id hashes, protected sessions, and a pause after too many wrong passwords.'
      },
      {
        tag: 'new',
        area: 'App',
        text: 'A sidebar, a top bar, a quick launcher on Ctrl+K, and a Home page with counts and recent activity.'
      },
      {
        tag: 'new',
        area: 'Settings',
        text: 'Workspace preferences in Settings > General.'
      }
    ]
  }
];

/** The releases grouped by date, newest date first, keeping the order inside each day. */
export function releaseDays(releases: IRelease[] = RELEASES): { date: string; releases: IRelease[] }[] {
  const days: { date: string; releases: IRelease[] }[] = [];
  for (const release of releases) {
    const day = days.find((entry) => entry.date === release.date);
    if (day) day.releases.push(release);
    else days.push({ date: release.date, releases: [release] });
  }
  return days.sort((a, b) => b.date.localeCompare(a.date));
}

/** How many changes of each tag a list holds. */
export function tagCounts(changes: IChange[]): Record<ChangeTag, number> {
  const counts: Record<ChangeTag, number> = { new: 0, improved: 0, fixed: 0 };
  for (const change of changes) counts[change.tag] += 1;
  return counts;
}
