/**
 * Where answers go: the three delivery channels alerts, digests and automation steps send through, and embedded
 * boards.
 *
 * Sources: askboard-server/app/integrations (senders.py: one email per recipient, STARTTLS or TLS on 465, the
 * Slack webhook and bot paths, the WhatsApp template rule; settings.py: the fields and their checks), the alerts
 * docs (recipient limits, retries, formats) and app/sharing/viewer.py (the embed's signed viewer tokens).
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import { GUIDE, UPDATED } from './shared';
import { IIntegration } from './types';

const CHANNEL = 'Alert and digest channel';
const RETRIES = 'A scheduled send that fails is tried twice more, after 1 minute and after 5 minutes.';
const AI_APPROVAL =
  'An alert or digest made by Ask AI or an AI client waits for your approval before it sends data to anyone.';

const email: IIntegration = {
  slug: 'email',
  name: 'Email',
  metaTitle: 'Email alerts and digests',
  summary:
    'Send alerts and scheduled digests by email, from the built-in sender or from your own mail server over SMTP.',
  updated: UPDATED,
  group: 'delivery',
  kind: CHANNEL,
  mark: { icon: 'mail' },
  keywords: ['smtp', 'mail', 'inbox', 'pdf', 'csv'],
  title: 'Digests in the inbox,',
  accent: 'from your own domain',
  lead: `Email goes out through ${PRODUCT_NAME}'s own mail settings from the start. Add your company's SMTP server and alerts, digests and automation messages come from your own address instead.`,
  glance: [
    ['Type', CHANNEL],
    ['Sender', 'Built-in, or your own SMTP server'],
    ['SMTP port', '587 by default, TLS on'],
    ['Recipients', 'Up to 50 a send'],
    ['Attachments', 'CSV, board PDF or chart image']
  ],
  uses: [
    {
      icon: 'bell',
      title: 'Alerts',
      text: 'A message when a number crosses the line you set, checked on the schedule you choose.'
    },
    {
      icon: 'calendar',
      title: 'Scheduled digests',
      text: 'A board as a PDF, rows as a CSV, or a chart as an image, delivered on every run.'
    },
    {
      icon: 'workflow',
      title: 'Automation messages',
      text: 'An email step at the end of an automation, with the result attached as CSV or Excel if you like.'
    }
  ],
  needs: {
    lead: 'Nothing to fill in for the built-in sender. For your own server, open Settings > Integrations > Email (SMTP).',
    fields: [
      { name: 'SMTP Host', note: 'Such as smtp.example.com.', required: true },
      { name: 'SMTP Port', note: '587 unless your mail provider says otherwise.' },
      { name: 'SMTP User', note: 'The account it signs in as.', required: true },
      { name: 'SMTP From', note: 'The sender people see, with a display name if you like.' },
      { name: 'SMTP Password', note: 'Or an app password, if your provider uses them. Stored encrypted.' },
      { name: 'SMTP TLS', note: 'On by default: encrypted from the start on port 465, STARTTLS on other ports.' }
    ],
    hint: 'Test SMTP sends a test email to you, using what is in the dialog, before anything is saved.'
  },
  current: {
    eyebrow: 'When it sends',
    title: 'One message',
    accent: 'per person',
    text: `Each recipient gets a message of their own, so nobody sees anyone else's address. ${RETRIES} Every attempt is in the delivery log, with the reason for any failure.`,
    points: [
      'Up to 50 addresses on an alert or digest.',
      'A CSV larger than 10 MB is trimmed to fit, and the message says how many rows it holds.',
      'If admins set allowed email domains, every address must be on one of them.',
      'Invitations and password resets always come from the built-in sender.'
    ]
  },
  security: [
    'The SMTP password is encrypted before it is saved and never sent back to the browser.',
    "Your server's host is checked before every connection, and private addresses are refused unless your installation allows them.",
    'Sending to an address outside the workspace shows a warning first: that person will see whatever data you can see.',
    AI_APPROVAL
  ],
  steps: [
    {
      title: 'Open Integrations',
      text: 'Go to Settings > Integrations and choose Configure on the Email (SMTP) card.'
    },
    { title: 'Enter your server', text: 'Fill in the host, port, user, sender and password, and leave TLS on.' },
    { title: 'Test, then save', text: 'Choose Test SMTP to mail yourself, then Close and Save changes.' },
    {
      title: 'Pick Email on an alert',
      text: 'New alerts, digests and automation emails now go out from your own address.'
    }
  ],
  guides: [GUIDE.integrations, GUIDE.alerts, GUIDE.workflows],
  related: ['slack', 'whatsapp', 'embedding']
};

const slack: IIntegration = {
  slug: 'slack',
  name: 'Slack',
  metaTitle: 'Slack alerts and digests',
  summary:
    'Post alerts and scheduled digest summaries to Slack channels or people, through an incoming webhook or a bot token.',
  updated: UPDATED,
  group: 'delivery',
  kind: CHANNEL,
  mark: { letters: 'Sl' },
  keywords: ['webhook', 'bot', 'channel', 'chat'],
  title: 'Alerts where',
  accent: 'your team already talks',
  lead: 'Connect a Slack incoming webhook and alerts land in its channel. Add a bot token as well, and each alert can choose its own channels and people.',
  glance: [
    ['Type', CHANNEL],
    ['Connects with', 'Incoming webhook, bot token or both'],
    ['Sends', 'A short summary'],
    ['Recipients', 'Up to 20 channels or people'],
    ['Webhook host', 'hooks.slack.com']
  ],
  uses: [
    {
      icon: 'bell',
      title: 'Alerts in a channel',
      text: 'A short summary when the condition is met, posted where the people who can act will see it.'
    },
    {
      icon: 'calendar',
      title: 'Digest summaries',
      text: 'Scheduled digests post a brief summary on every run. Attachments stay with email.'
    },
    {
      icon: 'workflow',
      title: 'Automation posts',
      text: 'A Slack step at the end of an automation posts how the run went, with a link to it.'
    }
  ],
  needs: {
    lead: 'Under Settings > Integrations > Slack Workspace. One of the two is enough.',
    fields: [
      {
        name: 'Slack Webhook URL',
        note: 'The incoming webhook address Slack gave you. It starts with https://hooks.slack.com/.'
      },
      {
        name: 'Bot token',
        note: "Optional. A Slack app's token, starting with xoxb-, so messages can go to the channels and people listed on each alert."
      }
    ],
    hint: `Send Test Message posts "${PRODUCT_NAME} is connected to this channel." through the webhook, so you know it works before you save.`
  },
  current: {
    eyebrow: 'When it sends',
    title: 'A webhook',
    accent: 'or a bot',
    text: 'With only a webhook, every message goes to the channel the webhook was made for. With a bot token, each alert or digest lists its own recipients: a channel such as #sales or C0123456, or one person by their user ID.',
    points: [
      'Up to 20 recipients on an alert or digest.',
      'The format is always Summary only: Slack gets the short version.',
      RETRIES
    ]
  },
  security: [
    'Webhook URLs and bot tokens are stored encrypted, and the page never displays them after you save.',
    'Only webhook addresses on hooks.slack.com are accepted.',
    'Tokens and webhook URLs never appear in logs or error messages.',
    AI_APPROVAL
  ],
  steps: [
    {
      title: 'Make a webhook in Slack',
      text: 'Add an incoming webhook for the channel where alerts should appear, and copy its URL.'
    },
    {
      title: 'Paste it in Integrations',
      text: 'Go to Settings > Integrations, choose Connect on the Slack Workspace card, and paste the URL.'
    },
    {
      title: 'Test, then save',
      text: 'Choose Send Test Message, then Close and Save changes. Add a bot token too if alerts should choose their own channels.'
    }
  ],
  guides: [GUIDE.integrations, GUIDE.alerts, GUIDE.workflows],
  related: ['email', 'whatsapp', 'rest-apis']
};

const whatsapp: IIntegration = {
  slug: 'whatsapp',
  name: 'WhatsApp Business',
  short: 'WhatsApp',
  metaTitle: 'WhatsApp alerts and digests',
  summary:
    "Send alert and digest summaries to phones from your own WhatsApp Business number, through Meta's Cloud API.",
  updated: UPDATED,
  group: 'delivery',
  kind: CHANNEL,
  mark: { letters: 'WA' },
  keywords: ['whatsapp', 'meta', 'phone', 'sms', 'mobile'],
  title: 'The numbers that matter,',
  accent: 'on their phone',
  lead: 'Connect your WhatsApp Business number and alerts reach people where they already read messages. With a message template, you can reach anyone, not only people who wrote to you lately.',
  glance: [
    ['Type', CHANNEL],
    ['Sends through', "Meta's WhatsApp Cloud API"],
    ['From', 'Your own business number'],
    ['Recipients', 'Up to 20 numbers'],
    ['Template', 'Recommended, one variable']
  ],
  uses: [
    {
      icon: 'bell',
      title: 'Alerts to a phone',
      text: 'A short message when the condition is met, sent to numbers in international form, such as +14155550134.'
    },
    {
      icon: 'calendar',
      title: 'Digest summaries',
      text: 'Scheduled digests send a brief summary on every run.'
    },
    {
      icon: 'workflow',
      title: 'Automation messages',
      text: 'A WhatsApp step messages up to 20 numbers when an automation finishes.'
    }
  ],
  needs: {
    lead: 'Two values come from your Meta for Developers app. Enter them under Settings > Integrations > WhatsApp Business.',
    fields: [
      {
        name: 'Phone number ID',
        note: 'The long ID under WhatsApp > API Setup, 10 to 20 digits. Not the phone number itself.',
        required: true
      },
      {
        name: 'Access token',
        note: 'A lasting token from a system user with the whatsapp_business_messaging permission. Stored encrypted.',
        required: true
      },
      {
        name: 'Message template',
        note: 'Optional but recommended: an approved Utility template with one variable in its body.'
      },
      { name: 'Template language', note: "Meta's code, such as en, en_US or hi. en unless you change it." }
    ],
    hint: "The token on Meta's API Setup page lasts about a day. For one that keeps working, make a system user in Meta Business Settings."
  },
  current: {
    eyebrow: 'When it sends',
    title: 'A template',
    accent: 'reaches anyone',
    text: "With a template, the alert's text fills its one variable and the message can go to any number. Without one, a plain message only reaches people who wrote to your business number during the past 24 hours.",
    points: [
      'Up to 20 numbers on an alert or digest.',
      'Test connection looks up the sending number and sends nothing.',
      RETRIES
    ]
  },
  security: [
    'The access token is encrypted when saved and never sent back to the browser.',
    'Messages leave from your own business number, under your own Meta account.',
    'Clear the phone number ID and save, and WhatsApp sending stops at once.',
    AI_APPROVAL
  ],
  steps: [
    {
      title: 'Find the phone number ID',
      text: 'Go to WhatsApp > API Setup in your Meta for Developers app and note the ID of the sending number.'
    },
    {
      title: 'Make a lasting token',
      text: 'In Meta Business Settings, create a system user with your app and WhatsApp account, and a token with whatsapp_business_messaging.'
    },
    {
      title: 'Add a template',
      text: 'Create a Utility template with one variable in its body, not at its very start or end, and wait for Meta to approve it.'
    },
    {
      title: 'Connect and test',
      text: 'Fill in the card, choose Test connection, then Close and Save changes.'
    }
  ],
  guides: [GUIDE.integrations, GUIDE.alerts, GUIDE.workflows],
  related: ['slack', 'email', 'tallyprime'],
  faq: [
    {
      question: "Why didn't my message arrive?",
      answer: [
        'With no approved template, messages reach only people who have written to your business number during the past 24 hours. Add a Utility template with one variable, wait for Meta to approve it, and enter its name in Message template.'
      ]
    },
    {
      question: 'How do I write the numbers?',
      answer: ['In international form: a plus sign, the country code and the number, such as +14155550134.']
    }
  ]
};

const embedding: IIntegration = {
  slug: 'embedding',
  name: 'Embedded boards',
  summary:
    'Embed a board in your own site or app, and sign a short-lived token so each viewer sees only their own rows.',
  updated: UPDATED,
  group: 'delivery',
  kind: 'Embed in your product',
  mark: { icon: 'layout-dashboard' },
  keywords: ['embed', 'iframe', 'jwt', 'portal', 'customer', 'multi-tenant'],
  title: 'Your boards,',
  accent: 'inside your product',
  lead: 'Put a live board in your intranet, portal or app with one snippet. Your server signs a short-lived token for each viewer, and they see their own rows and nothing else.',
  glance: [
    ['Type', 'Embed in your product'],
    ['Shown on', 'Trusted sites you list'],
    ['Viewer tokens', 'JWT, HS256, up to 24 hours'],
    ['Row limit', 'Up to 1,000 values per column'],
    ['Code samples', 'Node.js, Python, PHP']
  ],
  uses: [
    {
      icon: 'globe',
      title: 'On trusted sites only',
      text: 'List the sites allowed to show the embed, with a wildcard for subdomains if you need one. Anywhere else, the browser refuses to show it.'
    },
    {
      icon: 'users',
      title: 'Each viewer, their own rows',
      text: 'Limit rows by a column such as store_id, and your server says which values each person may see.'
    },
    {
      icon: 'eye-off',
      title: 'A role sets the ceiling',
      text: "The embed shows what one role you pick can see, with that role's row and column rules still in force."
    }
  ],
  needs: {
    lead: 'On the board: Share, then Embed, then New embed.',
    fields: [
      {
        name: 'Trusted sites',
        note: 'One per line, such as https://intranet.example.com. https://*.example.com covers its subdomains.',
        required: true
      },
      { name: 'Role', note: 'The role whose access the embed uses. Pick the smallest one that covers the board.' },
      { name: 'Expires', note: 'From a few hours to a month, or never.' },
      {
        name: 'Limit rows by',
        note: 'With Limit each viewer to their own rows on: the column that says who owns each row.'
      },
      { name: 'Embed secret', note: "Shown on the embed's card. It stays on your server." }
    ],
    hint: "Never put the embed secret in a web page or a mobile app: anyone holding it could read every viewer's rows."
  },
  current: {
    eyebrow: 'How viewers get in',
    title: 'A signed token',
    accent: 'per viewer',
    text: 'While your server builds the page, it signs a JWT with the embed secret, listing the values this person may see, and adds it after a # in the embed address, which keeps it out of server logs.',
    points: [
      'A token lives for 24 hours at most. One hour works well.',
      'One value per column, or a list of up to 1,000.',
      'About a minute before a token expires, the embed requests a fresh one from your page, so the board keeps going with no reload.',
      "Open as this viewer previews one person's view before you write any code."
    ]
  },
  security: [
    'Only HS256 is accepted, and an edited token or one signed with another secret is refused.',
    'Generate a new secret and every token signed with the old one stops working at once.',
    "Charts, tables and filter lists all obey the row limit, and the role's own rules still apply as well.",
    "Charts without the limiting column stay empty in that embed, so no one sees rows that aren't theirs."
  ],
  steps: [
    {
      title: 'Create the embed',
      text: 'On the board choose Share, then Embed, then New embed. List the trusted sites and pick a role.'
    },
    {
      title: 'Limit rows by a column',
      text: 'Pick the column that names the owner, such as store_id, under Limit each viewer to their own rows, then switch it on.'
    },
    {
      title: 'Sign a token on your server',
      text: "Use the code on the embed's card, in Node.js, Python or PHP, with your column already filled in."
    },
    {
      title: 'Paste the snippet',
      text: "Copy the code into your page and add the viewer's token after #viewer= in its address."
    }
  ],
  guides: [GUIDE.sharing, GUIDE.rules, GUIDE.dashboards],
  related: ['email', 'postgresql', 'mcp-clients']
};

export const DELIVERY_INTEGRATIONS: IIntegration[] = [email, slack, whatsapp, embedding];
