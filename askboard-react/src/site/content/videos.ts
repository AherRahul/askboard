/**
 * The videos (plan 12, 3.24): narrated recordings of our own product doing one task each, in the order you'd use
 * the app, then the whole tour in one video and the story of how we built it.
 *
 * The recordings play from the Askboard YouTube channel (`youtubeId`): the 4K files are far too big to ship with
 * the site. The poster is our own thumbnail under public/site/videos/<slug>.jpg; the captions live on YouTube.
 * A video with neither a file (`src`) nor a YouTube id is a planned one: the Videos page lists it under "What we're
 * recording" and its own page is Not found until it is out.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { ILink, IVideoChapter } from './types';

export interface IVideo {
  slug: string;
  title: string;
  description: string;
  /** "2:41"; empty until recorded. */
  length: string;
  /** A video file under public/site/videos/, or null when there's none. */
  src: string | null;
  /** The YouTube video id when the recording plays from our channel, or null. */
  youtubeId: string | null;
  poster: string | null;
  captions: string | null;
  tags: string[];
  chapters: IVideoChapter[];
  /** "What the video shows": the steps, in order. */
  shows: string[];
  docs: ILink[];
  updated: string;
}

/** A video that's planned but not recorded yet. */
const planned = (
  entry: Omit<IVideo, 'src' | 'youtubeId' | 'poster' | 'captions' | 'length' | 'chapters' | 'updated'>
): IVideo => ({
  ...entry,
  length: '',
  src: null,
  youtubeId: null,
  poster: null,
  captions: null,
  chapters: [],
  updated: '2026-12-25'
});

/** A recording on our YouTube channel; chapters are [seconds, title] pairs, as in its YouTube description. */
const recorded = (
  entry: Omit<IVideo, 'src' | 'poster' | 'captions' | 'chapters' | 'updated'> & { chapters: [number, string][] }
): IVideo => ({
  ...entry,
  src: null,
  poster: `/site/videos/${entry.slug}.jpg`,
  captions: null,
  chapters: entry.chapters.map(([at, title]) => ({ at, title })),
  updated: '2026-12-31'
});

export const VIDEOS: IVideo[] = [
  recorded({
    slug: 'product-tour',
    title: `${PRODUCT_NAME} in three minutes`,
    description:
      'A morning with the data team at Thread & Teak: a question asked in plain words, a board, a chat thread and the rules that decide who sees what.',
    youtubeId: 'uc54_xUPLPg',
    length: '3:04',
    tags: ['tour', 'Ask AI', 'boards', 'team chat'],
    chapters: [
      [0, 'Home'],
      [26, 'Team chat'],
      [37, 'Ask AI'],
      [84, 'Boards'],
      [113, 'Team chat'],
      [129, 'Access rules'],
      [146, 'Sources'],
      [163, 'SQL and Python']
    ],
    shows: [
      'The home page and where things live',
      'A question for Ask AI, and how the answer was worked out',
      'The board the answer belongs on',
      'A chart shared in team chat',
      'Access rules: each person sees their own rows',
      'Sources, the SQL editor and the Python editor'
    ],
    docs: [
      { label: 'Quickstart', href: '/docs/quickstart' },
      { label: 'A tour of the workspace', href: '/docs/find-your-way' }
    ]
  }),
  recorded({
    slug: 'sources',
    title: 'Sources: where the data comes from',
    description:
      'The six sources a shop runs on: a PostgreSQL database, app events copied from MongoDB, spreadsheets and files, and how to add or remove one.',
    youtubeId: 'qIbcprzg1Lw',
    length: '3:02',
    tags: ['sources', 'PostgreSQL', 'MongoDB', 'files'],
    chapters: [
      [0, 'Sources'],
      [29, 'Databases'],
      [78, 'Files'],
      [93, 'Add a source'],
      [137, 'Deleting'],
      [155, 'Documents']
    ],
    shows: [
      'The Sources page',
      'Database connections and how they sync',
      'Uploaded files',
      'Adding a new source',
      'What deleting a source takes with it',
      'Documents for Ask AI'
    ],
    docs: [
      { label: 'Connect a database', href: '/docs/connect-a-database' },
      { label: 'Upload a file', href: '/docs/upload-a-file' }
    ]
  }),
  recorded({
    slug: 'sql-editor',
    title: 'SQL editor, Query library and Run history',
    description:
      'How did the couriers do in the festive sale? A query written in the SQL editor, saved to the Query library and found again in Run history.',
    youtubeId: 'g0Ntj_vpIeU',
    length: '2:36',
    tags: ['SQL', 'SQL editor', 'Query library'],
    chapters: [
      [0, 'SQL editor'],
      [46, 'The query'],
      [98, 'Saving'],
      [110, 'Query library'],
      [123, 'Run history']
    ],
    shows: [
      "Browsing the shop database's tables",
      'Writing and running the query',
      'Saving it',
      'The Query library',
      'Run history'
    ],
    docs: [
      { label: 'SQL editor', href: '/docs/sql-lab' },
      { label: 'Saved queries and history', href: '/docs/saved-queries-and-history' }
    ]
  }),
  recorded({
    slug: 'datasets',
    title: 'Datasets and the Data glossary',
    description:
      'A saved query becomes a dataset that charts are built on: Direct Query or Import Query, column settings, and the words your team agrees on.',
    youtubeId: 'rfRuPmxU3UE',
    length: '3:05',
    tags: ['datasets', 'Data glossary'],
    chapters: [
      [0, 'From query to dataset'],
      [49, 'Datasets'],
      [71, 'Inside a dataset'],
      [117, 'Data glossary']
    ],
    shows: [
      'Turning a saved query into a dataset',
      'The Datasets page',
      "A dataset's columns and settings",
      'The Data glossary'
    ],
    docs: [
      { label: 'Datasets', href: '/docs/datasets' },
      { label: 'Data context', href: '/docs/data-context' }
    ]
  }),
  recorded({
    slug: 'charts',
    title: 'Charts: from a dataset to a saved chart',
    description:
      'Bar chart, courier on the X axis and two on-time measures: a chart built from a dataset, made readable and saved.',
    youtubeId: '9-NtN7oUBpk',
    length: '2:29',
    tags: ['charts', 'chart editor'],
    chapters: [
      [0, 'A new chart'],
      [25, 'Picking a type'],
      [43, 'Building it'],
      [80, 'Making it readable'],
      [120, 'Saving']
    ],
    shows: [
      'Opening the chart editor from a dataset',
      'Picking a chart type',
      'Choosing the axes and measures',
      'Labels and formats',
      'Saving the chart'
    ],
    docs: [
      { label: 'Charts', href: '/docs/charts' },
      { label: 'Chart types', href: '/docs/chart-types' }
    ]
  }),
  recorded({
    slug: 'boards',
    title: 'Boards: from a saved chart to a published board',
    description:
      'A chart added to the Supply chain & delivery board, sized, given a filter and published, with cross-filtering between charts.',
    youtubeId: 'VrR0I2HpOEc',
    length: '2:59',
    tags: ['boards', 'filters'],
    chapters: [
      [0, 'Boards'],
      [24, 'Adding the chart'],
      [44, 'Sizing it'],
      [69, 'The filter'],
      [95, 'Publishing'],
      [125, 'Cross-filtering']
    ],
    shows: [
      'Edit mode on a board',
      'Adding a saved chart',
      'Sizing and placing it',
      'Adding a filter',
      'Publishing the board',
      'Cross-filtering between charts'
    ],
    docs: [{ label: 'Build and use boards', href: '/docs/dashboards' }]
  }),
  recorded({
    slug: 'sharing',
    title: 'Sharing: a public link, a PDF, CSVs and a TV',
    description:
      'A board shared inside the workspace, with a consultant who has no account, as an embed and CSVs, and on the packing-floor TV.',
    youtubeId: 'dBrpTuPRZgw',
    length: '3:56',
    tags: ['sharing', 'public link', 'embed', 'PDF'],
    chapters: [
      [0, 'Inside the team'],
      [31, 'A public link'],
      [83, 'The visitor'],
      [138, 'Embed and CSV'],
      [167, 'A TV']
    ],
    shows: [
      'Sharing inside the workspace',
      'Making a public link',
      'What the visitor sees',
      'Embedding the board and exporting CSVs',
      'The board on a TV'
    ],
    docs: [{ label: 'Share, embed and export boards', href: '/docs/sharing-and-embedding' }]
  }),
  recorded({
    slug: 'ask-ai',
    title: 'Ask AI: plain-language questions, checked answers and the AI log',
    description:
      "A category head who can't write SQL asks which subcategories grew the most, as a chart, then follows up, keeps the answer and checks the AI log.",
    youtubeId: 'RaM7mJezwx4',
    length: '3:40',
    tags: ['Ask AI', 'AI log'],
    chapters: [
      [0, 'A question'],
      [56, 'The answer'],
      [99, 'A follow-up'],
      [122, 'Keeping it'],
      [159, 'The AI log']
    ],
    shows: [
      'Asking a question in plain words',
      'Reading the answer and how it was worked out',
      'A follow-up question',
      'Keeping the chart',
      'The AI log'
    ],
    docs: [
      { label: 'Ask AI', href: '/docs/insight-ai' },
      { label: 'Asking good questions', href: '/docs/insight-ai-questions' }
    ]
  }),
  recorded({
    slug: 'ai-connectors',
    title: 'AI connectors: Claude Code working with your data',
    description:
      "AI connectors switched on for one role, a key of the member's own, and Claude Code in a terminal reading and building with that member's access only.",
    youtubeId: 'tRJ-4Ke04g4',
    length: '3:45',
    tags: ['MCP', 'Claude Code', 'AI connectors'],
    chapters: [
      [0, 'Switching it on'],
      [70, 'A key of his own'],
      [111, 'In the terminal'],
      [173, 'Back in Askboard'],
      [194, 'Keeping watch']
    ],
    shows: [
      'Turning on AI connectors for a role',
      'Making a personal key',
      'Working from the terminal',
      'The result back in Askboard',
      'Keeping watch in the logs'
    ],
    docs: [
      { label: 'AI connectors overview', href: '/docs/ai-connectors' },
      { label: 'Connect a client', href: '/docs/mcp-connect-clients' }
    ]
  }),
  recorded({
    slug: 'alerts-and-automations',
    title: 'Alerts and automations: a slow delivery lane and a Monday list',
    description:
      'An alert for any delivery lane that slips, checked and tested before it goes live, and an automation that emails a list every Monday.',
    youtubeId: 'F0dhc5tUCos',
    length: '3:23',
    tags: ['alerts', 'automations', 'email'],
    chapters: [
      [0, 'What he has'],
      [39, 'A new alert'],
      [75, 'Checked, then tested'],
      [108, 'An automation'],
      [155, 'A dry run, then Mondays']
    ],
    shows: [
      'The alerts and digests already running',
      'Writing a new alert',
      'Checking it against the data, then testing it',
      'Building an automation',
      'A dry run, then the Monday schedule'
    ],
    docs: [
      { label: 'Alerts & digests', href: '/docs/alerts-and-reports' },
      { label: 'Automations', href: '/docs/workflows' }
    ]
  }),
  recorded({
    slug: 'python-editor',
    title: 'Python editor: from a SQL query to an answer in five lines',
    description:
      'How long do the slow parcels take with each courier? A SQL result staged as a DataFrame, a few lines of pandas, and the answer kept.',
    youtubeId: 'aZy_pGc20iQ',
    length: '2:52',
    tags: ['Python', 'pandas', 'Python editor'],
    chapters: [
      [0, 'A question for code'],
      [26, 'Data in'],
      [53, 'A few lines'],
      [91, 'The answer'],
      [131, 'Keeping it']
    ],
    shows: [
      'A question an average would hide',
      'Staging a SQL query as a DataFrame',
      'A few lines of pandas',
      'Reading the answer',
      'Keeping the result'
    ],
    docs: [{ label: 'Python editor', href: '/docs/python-lab' }]
  }),
  recorded({
    slug: 'team-and-access-rules',
    title: 'Team, roles and access rules',
    description:
      'One invite, one role, and an access rule so a warehouse manager opens the board and sees her own warehouse only.',
    youtubeId: 'arD0GLCzI3o',
    length: '2:46',
    tags: ['members', 'roles', 'row-level security'],
    chapters: [
      [0, "Who's in"],
      [28, 'Inviting'],
      [42, 'Joining'],
      [56, 'Roles'],
      [80, 'Access rules'],
      [111, 'Her board'],
      [136, 'Checking access']
    ],
    shows: [
      "Who's in the workspace",
      'Inviting a new member by email',
      'Joining',
      'Picking a role',
      'Writing an access rule',
      'The board as she sees it',
      'Checking what someone can see'
    ],
    docs: [
      { label: 'Members and roles', href: '/docs/members-and-roles' },
      { label: 'Row and column security', href: '/docs/row-and-column-security' }
    ]
  }),
  recorded({
    slug: 'team-chat',
    title: "Team chat: a mention, a shared chart, each reader's own rows",
    description:
      'A channel where alerts post, a mention, and a chart shared in chat that each reader opens under their own access rules.',
    youtubeId: 'RQ-ieL-95YM',
    length: '2:22',
    tags: ['team chat', 'mentions', 'notifications'],
    chapters: [
      [0, 'Channels'],
      [32, 'Adding people'],
      [44, 'Mentions and charts'],
      [73, 'Notifications'],
      [89, 'Her view'],
      [106, 'Her settings'],
      [120, 'Replies']
    ],
    shows: [
      'Channels and the alerts that post there',
      'Adding people to a channel',
      'A mention and a shared chart',
      'Notifications',
      'The chart as she sees it',
      'Her notification settings',
      'Replies'
    ],
    docs: [
      { label: 'A tour of the workspace', href: '/docs/find-your-way' },
      { label: 'Row and column security', href: '/docs/row-and-column-security' }
    ]
  }),
  recorded({
    slug: 'currencies',
    title: 'Currencies: read a board in dollars',
    description:
      "A rupee board read in US dollars, where the exchange rates live, how to check a converted number, and tagging a dataset's money columns.",
    youtubeId: '6LCBodyUgvI',
    length: '2:21',
    tags: ['currencies', 'exchange rates'],
    chapters: [
      [0, 'In dollars'],
      [50, 'Where the rates live'],
      [84, 'Checking a number'],
      [97, 'Money columns']
    ],
    shows: [
      'Picking US dollars on a board',
      'Where the exchange rates live',
      'Checking a converted number',
      'Tagging the money columns'
    ],
    docs: [{ label: 'Currencies and exchange rates', href: '/docs/currencies-and-exchange-rates' }]
  }),
  recorded({
    slug: 'full-tour',
    title: `${PRODUCT_NAME}, start to finish`,
    description:
      'All fourteen walkthroughs joined into one video, in the order you would use the app, with a chapter for each.',
    youtubeId: '4Yv9j8JMqvQ',
    length: '40:55',
    tags: ['tour', 'all features'],
    chapters: [
      [0, 'A tour in three minutes'],
      [181, 'Sources'],
      [355, 'SQL editor, Query library and Run history'],
      [502, 'Datasets and the Data glossary'],
      [680, 'Charts'],
      [824, 'Boards'],
      [997, 'Sharing'],
      [1225, 'Ask AI and the AI log'],
      [1436, 'AI connectors'],
      [1655, 'Alerts and automations'],
      [1853, 'Python editor'],
      [2018, 'Team, roles and access rules'],
      [2179, 'Team chat'],
      [2317, 'Currencies']
    ],
    shows: [
      'Connecting the data: sources, the SQL editor and datasets',
      'Charts and boards',
      'Sharing inside and outside the workspace',
      'Ask AI and AI connectors',
      'Alerts, automations and the Python editor',
      'Team, access rules, team chat and currencies'
    ],
    docs: [
      { label: 'Quickstart', href: '/docs/quickstart' },
      { label: 'Concepts', href: '/docs/concepts' }
    ]
  }),
  recorded({
    slug: 'how-we-built-askboard',
    title: `How we built ${PRODUCT_NAME}`,
    description:
      'The thinking, the build order and the few decisions that hold it together: one query path, rules in the SQL, AI that acts as the member.',
    youtubeId: 'aqYa_iZ7-OA',
    length: '10:06',
    tags: ['architecture', 'security', 'how it works'],
    chapters: [
      [0, 'The problem'],
      [26, 'People first'],
      [63, 'The plan'],
      [118, 'Boring on purpose'],
      [163, 'One door for data'],
      [254, 'Rules in the SQL'],
      [339, 'AI as the member'],
      [414, 'Untrusted code'],
      [460, 'Share the definition'],
      [510, 'How we built it'],
      [572, "What's next"]
    ],
    shows: [
      'Starting from people and what each may see',
      'One query path for every answer',
      'Access rules compiled into the SQL',
      'Ask AI and AI connectors acting as the member',
      'Python in a throw-away container',
      'How it was built, and what is still to do'
    ],
    docs: [
      { label: 'Concepts', href: '/docs/concepts' },
      { label: 'Row and column security', href: '/docs/row-and-column-security' }
    ]
  }),
  planned({
    slug: 'excel-to-dashboard',
    title: 'From an Excel or CSV file to a board',
    description: 'Upload a spreadsheet, check the columns it found, and turn it into a board with filters.',
    tags: ['upload', 'Excel', 'CSV', 'boards'],
    shows: ['Uploading the file', 'Checking column types', 'Building three charts', 'Adding a filter'],
    docs: [
      { label: 'Upload a file', href: '/docs/upload-a-file' },
      { label: 'Build and use boards', href: '/docs/dashboards' }
    ]
  }),
  planned({
    slug: 'postgresql-dashboard',
    title: 'A board from a PostgreSQL database',
    description: 'Connect PostgreSQL with a read-only user, make a dataset from a table and chart it.',
    tags: ['PostgreSQL', 'connect', 'datasets'],
    shows: ['Adding the connection', 'Testing it', 'Creating a dataset', 'Charting it on a board'],
    docs: [{ label: 'Connect a database', href: '/docs/connect-a-database' }]
  }),
  planned({
    slug: 'embed-dashboard',
    title: 'Embed a board in your own site',
    description: 'Turn on embedding, copy the snippet, and show a live board inside another web page.',
    tags: ['embed', 'sharing'],
    shows: ['Opening the Share dialog', 'Turning on embedding', 'Copying the snippet'],
    docs: [{ label: 'Share, embed and export boards', href: '/docs/sharing-and-embedding' }]
  }),
  planned({
    slug: 'mysql-dashboard',
    title: 'A board from a MySQL database',
    description: 'Connect MySQL, explore a table in the SQL editor and build a board from the result.',
    tags: ['MySQL', 'connect', 'SQL editor'],
    shows: ['Adding the connection', 'Exploring in the SQL editor', 'Saving a dataset', 'Building the board'],
    docs: [
      { label: 'Connect a database', href: '/docs/connect-a-database' },
      { label: 'SQL editor', href: '/docs/sql-lab' }
    ]
  })
];

/** Whether a video is out: it has a file or plays from YouTube. */
export const isPublished = (entry: IVideo): boolean => entry.src !== null || entry.youtubeId !== null;

/** The videos that are out; the only ones listed or reachable. */
export const PUBLISHED_VIDEOS: IVideo[] = VIDEOS.filter(isPublished);

/** The tour the home page shows. */
export const TOUR_VIDEO = {
  title: 'Product tour',
  length: VIDEOS[0].length,
  src: VIDEOS[0].src,
  youtubeId: VIDEOS[0].youtubeId,
  poster: VIDEOS[0].poster,
  captions: VIDEOS[0].captions
};
export const TOUR_CHAPTERS: IVideoChapter[] = VIDEOS[0].chapters;
