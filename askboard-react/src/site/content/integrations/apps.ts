/**
 * The app connectors: Google Sheets, Google Forms, Excel in OneDrive or SharePoint, TallyPrime and Tally forms.
 * Each keeps a copy of its source as Parquet, refreshed by syncs.
 *
 * Sources: the registry's app forms (askboard-server/app/connections/registry.py), the readers in app/connectors
 * (google.py, microsoft.py, tallyprime.py, tallyso.py), the sync rules (sync.py, common.py), the "Your own
 * account" sign-in (oauth.py) and the Tally program (agent.py, tally_program/README.txt).
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import {
  GUIDE,
  SEC_OPEN_LINK,
  SEC_OWN_ACCOUNT,
  SEC_SECRETS,
  SEC_STORAGE,
  SYNC_CURRENT,
  USE_ASK,
  USE_QUERY_COPY,
  UPDATED
} from './shared';
import { IIntegration, IIntegrationField } from './types';

const SYNCED = 'A copy, synced on a schedule';
const KEEP_UP: IIntegrationField = {
  name: 'Keep it up to date',
  note: 'Every 15 minutes unless you pick another interval, down to every 5 minutes or as rarely as once a day.'
};
const HEADER_ROW: IIntegrationField = {
  name: 'Column names are in row',
  note: 'Row 1 unless your header sits lower.'
};

/** The app steps' shared middle: pick the type in the picker. */
function pickStep(name: string): { title: string; text: string } {
  return {
    title: `Pick ${name}`,
    text: `In ${PRODUCT_NAME}, open Sources, choose Add source and pick ${name} under Apps & spreadsheets.`
  };
}

const CONNECT_STEP = {
  title: 'Connect',
  text: 'The first update runs straight away. Then build datasets on the new tables, as you would on a database.'
};

const googleSheets: IIntegration = {
  slug: 'google-sheets',
  name: 'Google Sheets',
  summary: 'Sync any Google Sheets spreadsheet on a schedule, with one table per tab, and chart it like a database.',
  updated: UPDATED,
  group: 'apps',
  kind: 'Spreadsheet app',
  mark: { letters: 'GS' },
  keywords: ['gsheets', 'spreadsheet', 'google drive'],
  title: 'Google Sheets,',
  accent: 'kept in step',
  lead: 'Paste a spreadsheet link and choose how often to update. Every tab becomes a table, refreshed on your schedule, so the board moves when the sheet does.',
  glance: [
    ['Type', 'Spreadsheet app'],
    ['Data', SYNCED],
    ['Becomes', 'One table per tab'],
    ['Open it as', 'Service account, your own account or an open link'],
    ['Default update', 'Every 15 minutes']
  ],
  uses: [
    {
      icon: 'table',
      title: 'One table per tab',
      text: 'Each tab is read as its own table, named after the tab. Read all of them, or list the ones you want.'
    },
    USE_QUERY_COPY,
    USE_ASK
  ],
  needs: {
    lead: 'A link, a way in, and which tabs to read.',
    fields: [
      {
        name: 'Spreadsheet link',
        note: 'The address of the spreadsheet, the one with /spreadsheets/d/ in it.',
        required: true
      },
      {
        name: 'Open it as',
        note: 'A service account (the default), your own Google account where your installation offers Google sign-in, or an open link.'
      },
      {
        name: 'Service account key (JSON)',
        note: "For a service account: its JSON key. Give the key's client_email view access to the spreadsheet. Stored encrypted."
      },
      { name: 'Tabs', note: 'Empty reads all of them. List names with commas between to read some.' },
      HEADER_ROW,
      KEEP_UP
    ],
    hint: "Share the spreadsheet with the service account's client_email as a viewer. The spreadsheet is only read, never edited."
  },
  current: SYNC_CURRENT,
  security: [
    'Only read access is asked of Google, so the spreadsheet is never changed.',
    SEC_OPEN_LINK,
    SEC_SECRETS,
    SEC_OWN_ACCOUNT,
    SEC_STORAGE
  ],
  steps: [
    {
      title: 'Share the sheet',
      text: "Give the service account's client_email view access, or plan to sign in with your own Google account."
    },
    pickStep('Google Sheets'),
    {
      title: 'Paste the link and choose',
      text: 'Paste the link, choose how to open it, which tabs to read and how often to update.'
    },
    CONNECT_STEP
  ],
  guides: [GUIDE.apps, GUIDE.datasets, GUIDE.connect],
  related: ['microsoft-excel', 'google-forms', 'files'],
  faq: [
    {
      question: 'Do formatted numbers come through as text?',
      answer: [
        'Not with a service account or a sign-in: values are read unformatted, so 1,250.00 arrives as the number 1250. A text column becomes a date column when at least 95 percent of its filled cells read as dates.'
      ]
    },
    {
      question: 'Is the spreadsheet ever changed?',
      answer: [
        'No. Only read access is asked of Google, and a sync only reads. Edits made in the sheet show up after the next update.'
      ]
    }
  ]
};

const googleForms: IIntegration = {
  slug: 'google-forms',
  name: 'Google Forms',
  summary: 'Sync every response to a Google Form into one table, a row per response, on the schedule you choose.',
  updated: UPDATED,
  group: 'apps',
  kind: 'Forms app',
  mark: { letters: 'GF' },
  keywords: ['gforms', 'survey', 'responses'],
  title: 'Every Google Forms response',
  accent: 'as a row',
  lead: 'Surveys, sign-ups and orders taken through Google Forms become one table of responses, updated on your schedule and ready to count, filter and chart.',
  glance: [
    ['Type', 'Forms app'],
    ['Data', SYNCED],
    ['Becomes', 'One table named responses'],
    ['Open it as', 'Service account or your own account'],
    ['Default update', 'Every 15 minutes']
  ],
  uses: [
    {
      icon: 'table',
      title: 'One table named responses',
      text: 'Each response is a row with response_id, submitted_at and a column per question, plus the respondent email when the form collects it.'
    },
    USE_QUERY_COPY,
    {
      icon: 'bell',
      title: 'Alerts on new answers',
      text: 'Chart the responses, then point an alert at the chart to hear about it on email, Slack or WhatsApp when a count crosses a line.'
    }
  ],
  needs: {
    lead: "The editor's link, not the one people fill in.",
    fields: [
      {
        name: "Form's edit link",
        note: "The link of the form's editor page, with /forms/d/ in it, not the link people use to respond.",
        required: true
      },
      {
        name: 'Open it as',
        note: 'A service account (the default), or your own Google account where your installation offers Google sign-in.'
      },
      {
        name: 'Service account key (JSON)',
        note: "For a service account: its JSON key. Add the key's client_email as an editor of the form. Stored encrypted."
      },
      KEEP_UP
    ],
    hint: "Add the service account's client_email as an editor of the form: Google shows responses to editors only. The form and its responses are only read."
  },
  current: SYNC_CURRENT,
  security: [
    'Only read access to the form and its responses is asked of Google.',
    SEC_SECRETS,
    SEC_OWN_ACCOUNT,
    SEC_STORAGE
  ],
  steps: [
    {
      title: 'Add an editor',
      text: "Add the service account's client_email as an editor of the form, or plan to sign in with your own Google account."
    },
    pickStep('Google Forms'),
    {
      title: 'Paste the edit link',
      text: "Paste the editor page's link, choose how to open it and how often to update."
    },
    CONNECT_STEP
  ],
  guides: [GUIDE.apps, GUIDE.datasets, GUIDE.alerts],
  related: ['google-sheets', 'tally-forms', 'microsoft-excel']
};

const microsoftExcel: IIntegration = {
  slug: 'microsoft-excel',
  name: 'Microsoft Excel (OneDrive, SharePoint)',
  short: 'Excel online',
  metaTitle: 'Excel in OneDrive and SharePoint',
  summary:
    'Sync an Excel workbook from OneDrive or SharePoint, Microsoft Forms responses included, with one table per sheet.',
  updated: UPDATED,
  group: 'apps',
  kind: 'Spreadsheet app',
  mark: { letters: 'XL' },
  keywords: ['excel', 'onedrive', 'sharepoint', 'office 365', 'microsoft 365', 'microsoft forms', 'xlsx'],
  covers: ['OneDrive', 'SharePoint', 'Microsoft Forms responses'],
  title: 'Excel workbooks from OneDrive',
  accent: 'and SharePoint',
  lead: 'Share a workbook link and choose an update interval. Each sheet becomes a table, refreshed on schedule. Microsoft Forms responses come along too, through the workbook that holds them.',
  glance: [
    ['Type', 'Spreadsheet app'],
    ['Data', SYNCED],
    ['Becomes', 'One table per sheet'],
    ['Open it as', "Your organization's app, your own account or an open link"],
    ['Workbooks', '.xlsx, up to 200 MB']
  ],
  uses: [
    {
      icon: 'file-spreadsheet',
      title: 'One table per sheet',
      text: 'Every sheet is read as its own table, using the values Excel last calculated. Read all of them, or list the ones you want.'
    },
    {
      icon: 'file-text',
      title: 'Microsoft Forms responses',
      text: 'In Forms, open Responses, then Open in Excel, and link that workbook: every response arrives as a row.'
    },
    USE_QUERY_COPY
  ],
  needs: {
    lead: 'A share link, and the way in your Microsoft 365 admin prefers.',
    fields: [
      {
        name: 'Workbook link',
        note: 'In Excel: Share, then Copy link. A sharepoint.com or OneDrive address.',
        required: true
      },
      {
        name: 'Open it as',
        note: "Your organization's own app (the default), your own Microsoft account where your installation offers Microsoft sign-in, or an open link."
      },
      {
        name: 'Directory (tenant) ID and Application (client) ID',
        note: 'For your own app: from its app registration in Microsoft Entra.'
      },
      {
        name: 'Client secret',
        note: 'From the same app registration, which needs the Files.Read.All application permission. Stored encrypted.'
      },
      { name: 'Sheets', note: 'Empty reads all of them. List names with commas between to read some.' },
      HEADER_ROW,
      KEEP_UP
    ],
    hint: 'Register an app in Microsoft Entra and grant it the Files.Read.All application permission. It can read files, not change them.'
  },
  current: SYNC_CURRENT,
  security: [
    'Files.Read.All lets the app read files and nothing more, so the workbook is never changed.',
    SEC_OPEN_LINK,
    SEC_SECRETS,
    SEC_OWN_ACCOUNT,
    SEC_STORAGE
  ],
  steps: [
    {
      title: 'Get a link and a way in',
      text: "Copy the workbook's share link, and have your admin register an app with Files.Read.All, or plan to sign in yourself."
    },
    pickStep('Microsoft Excel (OneDrive, SharePoint)'),
    {
      title: 'Paste the link and choose',
      text: 'Paste the link, fill in the app details or sign in, and choose the sheets and how often to update.'
    },
    CONNECT_STEP
  ],
  guides: [GUIDE.apps, GUIDE.datasets, GUIDE.connect],
  related: ['google-sheets', 'files', 'google-forms'],
  faq: [
    {
      question: 'Which workbooks can it read?',
      answer: [
        'An .xlsx workbook of up to 200 MB, shared through a OneDrive or SharePoint link. For an older .xls file, upload it as a file instead.'
      ]
    }
  ]
};

const tallyPrime: IIntegration = {
  slug: 'tallyprime',
  name: 'TallyPrime',
  summary:
    'Bring TallyPrime ledgers, stock items and vouchers into boards, sent by a small helper program on the Tally computer.',
  updated: UPDATED,
  group: 'apps',
  kind: 'Accounting software',
  mark: { letters: 'TP' },
  keywords: ['tally erp', 'tally', 'accounts', 'ledgers', 'vouchers', 'stock', 'gst'],
  title: 'Your TallyPrime books',
  accent: 'on one board',
  lead: `${PRODUCT_NAME} reads ledgers, groups, stock items and vouchers from TallyPrime. A helper program that runs on the same computer as Tally pushes them out, so nothing on your office network has to be opened to the internet.`,
  glance: [
    ['Type', 'Accounting software'],
    ['Data', 'A copy, sent every 15 minutes'],
    ['Becomes', 'Six tables'],
    ['Tally port', '9000, as Server or Both'],
    ['Program', 'Python 3.9 or later, or a single .exe']
  ],
  uses: [
    {
      icon: 'table',
      title: 'Six tables from your books',
      text: 'ledgers, ledger_groups, stock_items, vouchers, voucher_entries and voucher_items, ready for the SQL editor and charts.'
    },
    {
      icon: 'calendar',
      title: 'Vouchers from the date you choose',
      text: 'Pick where the voucher history starts. Left empty, it begins on 1 April of the previous financial year.'
    },
    {
      icon: 'chart',
      title: 'Your accounts on a board',
      text: 'Chart sales by party, stock by item or balances by ledger, and send the board as a PDF every Monday.'
    }
  ],
  needs: {
    lead: 'How to reach Tally, which company, and from when.',
    fields: [
      {
        name: 'How to reach Tally',
        note: "A helper program on the Tally computer pushes the data (recommended), or Tally's address on a private network."
      },
      {
        name: 'Host and Port',
        note: 'Only for a private-network address: the Tally computer, such as 192.168.1.20, and 9000 unless you changed it.'
      },
      { name: 'Company', note: 'Its name exactly as Tally shows it. Empty means the one open in Tally.' },
      {
        name: 'Vouchers from',
        note: 'A date as dd-mm-yyyy. Empty starts on 1 April of the previous financial year.'
      },
      {
        name: 'Keep it up to date',
        note: 'For a private-network address: every hour unless you pick another interval. The program keeps its own pace.'
      }
    ],
    hint: 'First let TallyPrime answer on port 9000 as Server or Both. The setting sits under F1 > Settings > Connectivity; some releases call it Advanced Configuration.'
  },
  current: {
    eyebrow: 'How data stays current',
    title: 'The program sends,',
    accent: 'every 15 minutes',
    text: 'Once started on the Tally computer, the program reads from Tally and sends the replies at once, then every 15 minutes. The server turns them into tables and swaps them in, keeping the last good copy if anything goes wrong.',
    mode: 'sync',
    points: [
      'Run it in a window, or once at a time with --once from Windows Task Scheduler.',
      'It needs Python 3.9 or later, or build it into a single .exe with PyInstaller.',
      "The connection's card shows when it last heard from the program.",
      'With a private-network address instead, the server asks Tally itself, on your schedule.'
    ]
  },
  security: [
    'The program only reads from Tally and only sends out, so nothing on the Tally computer has to accept connections from the internet.',
    'Its config.json holds a key for this one connection. The server keeps only a hash of it, and a fresh download of the program brings a fresh key while the previous one stops working.',
    'Uploads that come sooner than 15 minutes after the last one are refused.',
    'A private-network address is offered only when your installation allows private addresses.',
    SEC_STORAGE
  ],
  steps: [
    {
      title: 'Let Tally answer on 9000',
      text: 'In TallyPrime press F1, open Settings, then Connectivity, and let it act as Server or Both on port 9000.'
    },
    {
      title: 'Connect TallyPrime',
      text: 'Open Sources, choose Add source, pick TallyPrime, keep the helper program selected and connect.'
    },
    {
      title: 'Get the Tally program',
      text: "On the connection's card, choose Get the Tally program. The download holds the program, a README and its config."
    },
    {
      title: 'Start it on the Tally computer',
      text: 'Unzip it, run the program with Python, and keep TallyPrime open with the company loaded.'
    }
  ],
  guides: [GUIDE.apps, GUIDE.datasets, GUIDE.alerts],
  related: ['google-sheets', 'microsoft-excel', 'whatsapp'],
  faq: [
    {
      question: 'Does the Tally computer have to stay on?',
      answer: [
        'Yes. The program reads from TallyPrime, so the computer must be on and TallyPrime open with the company loaded. If it stops, boards keep the last copy it sent, and the card shows how long ago that was.'
      ]
    },
    {
      question: 'Can it run as a single .exe?',
      answer: [
        'Yes. On the same computer, install PyInstaller and build the program into one file. Keep config.json in the same folder as the .exe.'
      ]
    }
  ]
};

const tallyForms: IIntegration = {
  slug: 'tally-forms',
  name: 'Tally forms (tally.so)',
  short: 'Tally forms',
  summary: 'Sync every submission to a tally.so form into one table, a row per submission, using an API key.',
  updated: UPDATED,
  group: 'apps',
  kind: 'Forms app',
  mark: { letters: 'Tf' },
  keywords: ['tally.so', 'tallyso', 'survey', 'submissions'],
  title: 'Tally form submissions,',
  accent: 'ready to chart',
  lead: 'Paste a form link and an API key. Every submission lands as a row in one table, with a column for each question, refreshed on your schedule.',
  glance: [
    ['Type', 'Forms app'],
    ['Data', SYNCED],
    ['Becomes', 'One table named submissions'],
    ['Sign-in', 'A tally.so API key'],
    ['Default update', 'Every 15 minutes']
  ],
  uses: [
    {
      icon: 'table',
      title: 'One table named submissions',
      text: 'Each row carries submission_id, submitted_at and the answer to every question.'
    },
    USE_QUERY_COPY,
    {
      icon: 'bell',
      title: 'Alerts on new answers',
      text: 'Chart the submissions, then point an alert at the chart to hear about it on email, Slack or WhatsApp.'
    }
  ],
  needs: {
    lead: 'Two fields and a schedule.',
    fields: [
      { name: 'Form link', note: 'Such as https://tally.so/r/abc123.', required: true },
      {
        name: 'API key',
        note: 'Create one in tally.so under Settings > API keys. Stored encrypted.',
        required: true
      },
      KEEP_UP
    ],
    hint: 'The API key must belong to the tally.so account that owns the form.'
  },
  current: SYNC_CURRENT,
  security: ['The key is only used to read the form and its submissions.', SEC_SECRETS, SEC_STORAGE],
  steps: [
    { title: 'Create an API key', text: 'In tally.so, open Settings > API keys and create one for this purpose.' },
    pickStep('Tally forms (tally.so)'),
    { title: 'Paste the link and key', text: 'Paste the form link and the API key, and choose how often to update.' },
    CONNECT_STEP
  ],
  guides: [GUIDE.apps, GUIDE.datasets, GUIDE.alerts],
  related: ['google-forms', 'google-sheets', 'slack']
};

export const APP_INTEGRATIONS: IIntegration[] = [googleSheets, googleForms, microsoftExcel, tallyPrime, tallyForms];
