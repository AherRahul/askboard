/**
 * Partners `/partners`: for people who set up boards and data for their clients (consultants and analysts,
 * agencies, resellers and system integrators, and accounting and CA firms whose clients keep their books in
 * TallyPrime), what partners get, how it starts, and how to apply.
 *
 * PARTNER_OFFER below is a business commitment: what every partner gets. Change it only after the owner has
 * agreed. Referral and resale terms are agreed with each partner, so the page states no percentages or amounts.
 *
 * The TallyPrime facts follow the connector in the server (askboard-server/app/connectors/tallyprime.py and the
 * TallyPrime entry in app/connections/registry.py): the tables it reads, the helper program on the Tally
 * computer, the sync schedule choices (hourly by default) and the default start date for vouchers.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { EMAILS } from './site-config';
import { IconName, IFaq } from './types';

export interface IPartnerKind {
  icon: IconName;
  title: string;
  text: string;
}

/** The subject line applications use, so they are easy to find. */
export const APPLY_SUBJECT = 'Partner application';

/** The lines the "Apply by email" button fills in. */
export const APPLY_LINES = [
  'Firm name and website:',
  'What kind of partner (consultant, agency, reseller or integrator, CA or accounting firm):',
  'The clients you serve, and the tools their data lives in today:',
  'The city you work from:'
];

/** A mail link to sales with the subject and the lines above filled in. */
export function applyHref(): string {
  const body = `${APPLY_LINES.join('\n\n')}\n`;
  return `mailto:${EMAILS.sales}?subject=${encodeURIComponent(APPLY_SUBJECT)}&body=${encodeURIComponent(body)}`;
}

export const HERO = {
  kicker: 'Partners',
  title: 'You set up the data.',
  accent: 'Your clients keep asking it.',
  lead: `For consultants, agencies, resellers and accounting firms who build dashboards and reporting for their clients. Deliver it on ${PRODUCT_NAME}, where your clients can keep asking their own questions long after the project ends.`,
  apply: 'Apply by email',
  how: 'How it works',
  /** The tile beside the headline: one account, a workspace for each client. */
  tileCaption: 'One sign-in, a workspace per client',
  tileNote: 'An example. Each client organization has its own workspace, members and data, kept apart from the rest.',
  tileRows: [
    { icon: 'layout-dashboard', name: 'Your demo workspace', role: 'Admin' },
    { icon: 'building', name: 'A retail chain', role: 'Admin' },
    { icon: 'file-spreadsheet', name: 'A distributor on TallyPrime', role: 'Admin' },
    { icon: 'users', name: 'A clinic group', role: 'Member' }
  ] as { icon: IconName; name: string; role: string }[]
};

export const KINDS = {
  eyebrow: 'Who it is for',
  title: 'Four kinds of partner',
  lead: 'Different work, one thing in common: you are the person your clients call when they need their numbers.',
  items: [
    {
      icon: 'lightbulb',
      title: 'Consultants and analysts',
      text: 'You build models, dashboards and reports for clients, and want to hand over something they can keep using without you on every call.'
    },
    {
      icon: 'layers',
      title: 'Agencies',
      text: 'You run campaigns or digital work and report results to clients every week or month. Send them as scheduled digests instead of building them by hand.'
    },
    {
      icon: 'network',
      title: 'Resellers and system integrators',
      text: 'You sell, set up and support business software, and want analytics your customers can grow into, priced in rupees.'
    },
    {
      icon: 'file-spreadsheet',
      title: 'Accounting and CA firms',
      text: 'Your clients keep their books in TallyPrime and ask you for the numbers between filings. Give them a board that stays current instead.'
    }
  ] as IPartnerKind[]
};

/** The ink band: the TallyPrime connector, for accounting and CA firms. */
export const TALLY = {
  eyebrow: 'For accounting and CA firms',
  title: 'TallyPrime books on a board,',
  accent: 'kept current for you',
  lead: `${PRODUCT_NAME} syncs TallyPrime. A helper program installed where Tally runs sends the books across on a schedule, so a client's ledgers, vouchers and stock can sit on a board instead of in last month's export.`,
  checks: [
    'Query the synced tables in the SQL editor, or build datasets and charts on them',
    'Share a board with the client, with a role that shows only what they should see',
    'Send the client a digest by email on a schedule'
  ],
  panelCaption: 'A TallyPrime connection',
  rows: [
    ['Reads', 'Ledgers, groups, stock items and vouchers, with their entries and items'],
    ['How', 'A helper program on the PC that runs Tally sends the data to your workspace'],
    ['How often', 'Every hour unless you choose otherwise: from every 5 minutes to once a day, or only when you ask'],
    ['From', 'Vouchers from 1 April of the previous financial year, or a date you choose']
  ] as [string, string][]
};

/**
 * What every partner gets (a business commitment: change only with the owner's agreement). No money and no
 * percentages: referral and resale terms are agreed with each partner.
 */
export const PARTNER_OFFER = {
  eyebrow: 'What partners get',
  title: 'What you get as a partner',
  lead: 'The same for every partner, from the day you start.',
  items: [
    {
      icon: 'layout-dashboard',
      title: 'A workspace for demos and training',
      text: 'Show prospects real boards, and train your own team, without touching a client workspace.'
    },
    {
      icon: 'rocket',
      title: 'Early access to new features',
      text: 'Try what is coming before everyone else does, and tell us what your clients need next.'
    },
    {
      icon: 'handshake',
      title: 'Help on your first client projects',
      text: 'We work alongside you on the first set-ups: connections, datasets, roles and row and column rules.'
    },
    {
      icon: 'globe',
      title: 'A listing on this site, later',
      text: 'When we add a partner directory to this website, you can be listed in it.'
    }
  ] as IPartnerKind[],
  terms: 'Referral or resale terms are agreed with each partner on their own, in writing.'
};

export const STEPS = {
  eyebrow: 'How it works',
  title: 'From a first email to your first client',
  lead: 'No forms to fill in. It starts with a conversation.',
  items: [
    {
      title: 'Apply by email',
      text: `Write to sales with the subject "${APPLY_SUBJECT}": who you are, the clients you serve and where their data lives today.`
    },
    {
      title: 'Talk it through',
      text: 'We talk about your clients and how you work, agree the terms between us, and set up your demo workspace.'
    },
    {
      title: 'Start with a client',
      text: 'We help with your first client projects. After that, you set up new clients on your own, with us a message away.'
    }
  ]
};

export const FIT = {
  title: 'A good fit if',
  items: [
    'You set up or run reporting for more than one client',
    "Your clients' data lives in databases, spreadsheets, files or TallyPrime",
    "You can look after a client's workspace: its members, roles and rules",
    'You want clients answering their own questions, not waiting for the next report'
  ]
};

export const FAQ: IFaq[] = [
  {
    question: 'Does each client need their own workspace?',
    answer: [
      'Yes. Each client organization gets its own workspace, with its own members, connections and boards, kept apart from every other workspace. You can be a member of each one with a single account.'
    ]
  },
  {
    question: "Who owns a client's data?",
    answer: [
      "The client's organization does, as our [Terms of Service](/terms) say. You work in their workspace with the role they give you, and they can change or remove it whenever they like."
    ]
  },
  {
    question: 'Who pays for a client plan?',
    answer: [
      'That is part of the terms we agree with each partner: whether you refer clients to us or resell the product, and who bills whom. Prices for clients are the ones on the [pricing page](/pricing).'
    ]
  },
  {
    question: "What if a client's data is in Excel or Google Sheets?",
    answer: [
      'Upload the file, or keep a copy of a Google Sheet or an Excel Online workbook up to date with an app connector, the same way TallyPrime syncs.'
    ]
  },
  {
    question: 'When does the partner listing open?',
    answer: [
      'We will add a partner directory to this site later. Partners hear about it before it goes live, and nobody is listed without saying yes.'
    ]
  }
];

export const APPLY = {
  eyebrow: 'Apply',
  title: 'Tell us about your practice',
  lead: `Email ${EMAILS.sales} with the subject "${APPLY_SUBJECT}". The button below opens a message with the questions already in it.`,
  button: 'Apply by email',
  includeTitle: 'Worth including'
};
