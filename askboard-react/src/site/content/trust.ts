/**
 * Trust center `/trust`: how personal data is handled under India's Digital Personal Data Protection Act, 2023
 * (the DPDP Act), in one place.
 *
 * STRICT RULE for this file: it promises nothing the Privacy Policy and the Terms of Service (legal.ts) don't
 * already promise. Every fact here (our two roles, the rights, consent, breach notice, where data is stored,
 * the retention periods, service providers, children, the Grievance Officer's 24-hour acknowledgement and
 * 15-day resolution aim) is taken from PRIVACY and TERMS, mostly in their own words. If one of those changes,
 * change it here too. Operator details come from LEGAL in site-config.ts and show "[... to be added]" while
 * empty, through the same detail() helper legal.ts uses.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { INSIGHT_AI_PROVIDER } from './facts';
import { detail } from './legal';
import { PAGES } from './pages';
import { EMAILS, LEGAL } from './site-config';
import { IconName } from './types';

const PRIVACY_MAIL = `[${EMAILS.privacy}](mailto:${EMAILS.privacy})`;

export const HERO = {
  kicker: 'Trust center',
  title: 'How we handle personal data,',
  accent: 'in plain words',
  lead: `${PRODUCT_NAME} is run from India and handles personal data in line with the Digital Personal Data Protection Act, 2023 (the DPDP Act). This page sums up what our Privacy Policy and Terms of Service already say: who is responsible for which data, what you can ask for, and who to write to.`,
  note: 'If this summary and the Privacy Policy ever seem to differ, the Privacy Policy is the one that counts.',
  docsCaption: 'The documents'
};

export interface IRoleColumn {
  key: 'account' | 'workspace';
  label: string;
  what: string;
  role: string;
  ask: string;
}

/** Privacy Policy section 2, as two columns. */
export const ROLES = {
  eyebrow: 'Our role',
  title: 'Two kinds of data,',
  accent: 'two different roles',
  lead: 'Under the DPDP Act it matters who decides why and how personal data is used. For your account, that is us. For what is inside your workspace, it is your organization.',
  columns: [
    {
      key: 'account',
      label: 'Account data',
      what: 'Your name, email address, mobile number and sign-in records.',
      role: 'This data is ours to look after. We decide why and how it is used, so we are responsible for it under the DPDP Act.',
      ask: `Questions and requests about it come to us: ${PRIVACY_MAIL}.`
    },
    {
      key: 'workspace',
      label: 'Workspace data',
      what: 'Whatever your organization connects, uploads or creates in its workspace.',
      role: 'It belongs to your organization. Your organization decides what goes in and who may see it, and we process it only on its behalf, to run the service for it.',
      ask: "Requests about it go to your organization's admins first; we help them answer. The [Data Processing Addendum](/dpa) sets out how we process it."
    }
  ] as IRoleColumn[],
  others:
    'If a workspace holds personal data about other people, such as customers in a connected database, your organization is responsible for having the right to use that data.'
};

export interface IRight {
  icon: IconName;
  title: string;
  text: string;
}

/** Privacy Policy section 9. */
export const RIGHTS = {
  eyebrow: 'Your rights',
  title: 'What you can ask us to do',
  lead: 'Under the DPDP Act you have these rights over your personal data.',
  items: [
    {
      icon: 'search',
      title: 'See it',
      text: 'Ask for a summary of the personal data we hold about you, how we use it and who we have shared it with.'
    },
    { icon: 'refresh', title: 'Fix it', text: 'Have it corrected, completed or updated.' },
    { icon: 'eye-off', title: 'Erase it', text: 'Have it erased, unless we must keep it by law.' },
    {
      icon: 'sliders',
      title: 'Withdraw consent',
      text: 'Withdraw your consent at any time, as easily as you gave it. What we did before stays lawful, and features that need the data stop working.'
    },
    {
      icon: 'user-check',
      title: 'Name someone',
      text: 'Name someone to use these rights for you if you die or cannot act yourself.'
    },
    {
      icon: 'scale',
      title: 'Complain',
      text: 'Have a complaint handled by our Grievance Officer, and then take it to the Data Protection Board of India if you are not satisfied.'
    }
  ] as IRight[],
  howTitle: 'How to use them',
  how: [
    'You can change your name, password and two-step sign-in yourself in the app.',
    `For anything else, write to ${PRIVACY_MAIL}. We may ask you to confirm your identity first.`,
    "For data inside a workspace, ask your organization's admins."
  ]
};

/** Privacy Policy section 4. */
export const CONSENT = {
  eyebrow: 'Consent',
  title: 'Why we may use your data, and how to say no',
  paragraphs: [
    'We use your data because you agreed to it when you signed up, or for uses the DPDP Act allows without fresh consent, such as data you gave us for a stated purpose or data we must keep by law.',
    'You can withdraw your consent at any time, as easily as you gave it. The newsletter is sent only if you asked for it.'
  ],
  never: [
    'We never sell personal data.',
    'We never use your data or your workspace content to train AI models.',
    'The website and the app use no analytics, advertising or third-party tracking.'
  ]
};

export interface IFact {
  id: string;
  icon: IconName;
  title: string;
  /** Paragraphs; a paragraph starting with "- " is a list item. Inline links allowed. */
  body: string[];
}

/** Privacy Policy sections 5 to 8 and 10, one row each. */
export const FACTS = {
  eyebrow: 'The details',
  title: 'Where it lives, how long, and who else sees it',
  items: [
    {
      id: 'where-data-is-stored',
      icon: 'server',
      title: 'Where data is stored',
      body: [
        `Our servers and database run in ${detail(LEGAL.dataLocation, 'data location')}. Some providers, including AI providers, may process data outside India. We send personal data abroad only to countries the Government of India has not restricted under the DPDP Act.`
      ]
    },
    {
      id: 'how-long-we-keep-it',
      icon: 'clock',
      title: 'How long we keep it',
      body: [
        '- Account data: for as long as your account exists.',
        '- Workspace content: until your organization deletes it or deletes the workspace. Nothing is deleted when a trial ends or a workspace is locked. When a workspace is deleted, we keep only a record of who deleted it, when and why.',
        "- Run history: 90 days, unless your organization's admins choose a different period.",
        "- The audit trail: 365 days, unless your organization's admins choose a different period (at least 30 days).",
        'We may keep a limited record for longer where the law requires it, for example records of a security incident.'
      ]
    },
    {
      id: 'service-providers',
      icon: 'network',
      title: 'Service providers',
      body: [
        '- Service providers that help us run the service, such as our hosting and email delivery providers, bound by contract to use the data only to provide their service to us.',
        `- The AI provider your organization chose (by default ${INSIGHT_AI_PROVIDER}), under your organization's agreement with that provider.`,
        '- The destinations you choose: the email addresses, Slack workspaces and WhatsApp numbers your alerts and digests go to, and the AI clients you connect.',
        "- Your organization's admins, who can see members' account details and the workspace's audit trail.",
        '- Government authorities or courts, only when the law requires it.',
        `To get the current list of our service providers, write to ${PRIVACY_MAIL}.`
      ]
    },
    {
      id: 'breach-notice',
      icon: 'bell',
      title: 'If there is a breach',
      body: [
        'If a breach affects your personal data, we will tell you and the Data Protection Board of India, as the DPDP Act requires.'
      ]
    },
    {
      id: 'how-we-protect-it',
      icon: 'lock',
      title: 'How we protect it',
      body: [
        'Passwords are hashed, and database passwords and API keys are encrypted. Every member can turn on two-step sign-in, each organization can only reach its own data, and an audit trail records sign-ins, changes to permissions and reads of data. The [security page](/security) has the detail, and the [security pack](/security/pack) answers a security review on one page.'
      ]
    },
    {
      id: 'children',
      icon: 'user-check',
      title: 'Children',
      body: [
        `${PRODUCT_NAME} is a business service for people aged 18 and over. We don't knowingly collect personal data of anyone under 18. If you think a child has given us personal data, write to ${PRIVACY_MAIL} and we will delete it.`
      ]
    }
  ] as IFact[]
};

/** Privacy Policy section 11. */
export const GRIEVANCE = {
  eyebrow: 'Grievance Officer',
  title: 'A named person for',
  accent: 'complaints',
  lead: 'Complaints about how we handle personal data, or about content on the service, go to our Grievance Officer.',
  rows: [
    ['Grievance Officer', detail(LEGAL.grievanceOfficer, 'name')],
    ['Email', EMAILS.privacy],
    ['Post', detail(LEGAL.address, 'registered address')]
  ] as [string, string][],
  times: [
    { value: '24 hours', label: 'to acknowledge your complaint' },
    { value: '15 days', label: 'our aim to resolve it' }
  ],
  after: 'Not satisfied with the outcome? You can take the complaint to the Data Protection Board of India.'
};

export interface ITrustDocument {
  icon: IconName;
  title: string;
  text: string;
  href: string;
}

/** The documents, for the hero tile and the closing list (also used by the security pack). */
export const DOCUMENTS: ITrustDocument[] = [
  {
    icon: 'file-text',
    title: PAGES.privacy.title,
    text: 'What we collect, why, who receives it and your rights.',
    href: PAGES.privacy.path
  },
  {
    icon: 'scale',
    title: PAGES.terms.title,
    text: 'The agreement for using the service.',
    href: PAGES.terms.path
  },
  {
    icon: 'info',
    title: PAGES.cookiePolicy.title,
    text: 'The three cookies we set, and what the browser stores.',
    href: PAGES.cookiePolicy.path
  },
  {
    icon: 'handshake',
    title: PAGES.dpa.title,
    text: 'How we process workspace data for your organization.',
    href: PAGES.dpa.path
  },
  {
    icon: 'check-shield',
    title: PAGES.securityPack.title,
    text: 'The answers a security review asks for, ready to print.',
    href: PAGES.securityPack.path
  },
  {
    icon: 'shield',
    title: PAGES.security.title,
    text: 'How organizations are kept apart and data protected.',
    href: PAGES.security.path
  }
];
