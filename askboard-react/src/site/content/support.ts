/**
 * Support `/support`: how to get help on each plan, how fast we aim to reply, how to tell us how serious a
 * problem is, and what to put in a message so we can help sooner.
 *
 * SUPPORT_TARGETS and BUSINESS_HOURS below are business commitments, not copy: they are what we promise each
 * plan. Change them here, and only after the owner has agreed the change; the page, the plan columns and the
 * "right now" line all read from these two constants. They are targets, and the page says so; an Enterprise
 * contract can set its own.
 *
 * Plan names and prices come from pricing.ts and prices.ts, so they always match the pricing page.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { TRIAL_DAYS } from './facts';
import { ENTERPRISE_PLAN, TEAM_PLAN, TRIAL } from './pricing';
import { PRICES, priceText, TEAM } from './prices';
import { IconName } from './types';

// ── The promises (owner-approved; change with care) ───────────────────────────────────────────

/** When we are at work. Reply targets count only these hours. */
export const BUSINESS_HOURS = {
  /** The sentence the page prints. */
  text: 'Monday to Friday, 10:00-18:00 IST, except Indian public holidays',
  short: '10:00-18:00 IST',
  days: 'Monday to Friday',
  holidays: 'except Indian public holidays',
  /** For the "right now" line: weekdays (1 = Monday ... 5 = Friday) and hours, in India's time zone. */
  timeZone: 'Asia/Kolkata',
  firstDay: 1,
  lastDay: 5,
  opensHour: 10,
  closesHour: 18
} as const;

/** The reply target for each plan. These are targets we aim for, not guarantees. */
export const SUPPORT_TARGETS = {
  /** Free trial: docs, the troubleshooting guide and email. */
  trial: { reply: '2 business days', what: 'to reply to an email' },
  /** Team plan: email support. */
  team: { reply: '1 business day', what: 'to reply to an email' },
  /** Enterprise: a named contact, help with set-up, and urgent problems answered within this time. */
  enterpriseUrgent: { reply: '4 business hours', what: 'to answer an urgent problem' }
} as const;

// ── Page copy ───────────────────────────────────────────────────────────────────────────────────

export const HERO = {
  kicker: 'Support',
  title: 'Help on every plan, with',
  accent: 'reply targets you can see',
  lead: `Everyone using ${PRODUCT_NAME} can write to us. How quickly we aim to reply, and how much hands-on help you get, depends on your plan. This page says what to expect, and what to send so we can sort things out sooner.`,
  hoursCaption: 'Support hours'
};

export interface ISupportPlan {
  key: 'trial' | 'team' | 'enterprise';
  name: string;
  /** The plan's price line, from the pricing content. */
  price: string;
  /** The target in large type, and what it is for. */
  reply: string;
  replyWhat: string;
  items: string[];
}

export const PLANS: ISupportPlan[] = [
  {
    key: 'trial',
    name: TRIAL.name,
    price: `${TRIAL.price} ${TRIAL.per}`,
    reply: SUPPORT_TARGETS.trial.reply,
    replyWhat: SUPPORT_TARGETS.trial.what,
    items: [
      'The [documentation](/docs), with a guide for each part of the product',
      'The [troubleshooting guide](/docs/troubleshooting) for the most common problems',
      'Email support for questions and problems during your trial'
    ]
  },
  {
    key: 'team',
    name: `${TEAM_PLAN.name} plan`,
    price: `${priceText(PRICES.teamMonthly)} a month for ${TEAM.members} people`,
    reply: SUPPORT_TARGETS.team.reply,
    replyWhat: SUPPORT_TARGETS.team.what,
    items: [
      'Email support for everyone in the workspace',
      'The documentation and the troubleshooting guide',
      'Help with billing, plan changes and your account'
    ]
  },
  {
    key: 'enterprise',
    name: ENTERPRISE_PLAN.name,
    price: `${ENTERPRISE_PLAN.price} pricing`,
    reply: SUPPORT_TARGETS.enterpriseUrgent.reply,
    replyWhat: SUPPORT_TARGETS.enterpriseUrgent.what,
    items: [
      'A named contact on our side who knows your workspace',
      'Help setting up the workspace: connections, roles and row and column rules',
      `Urgent problems, when the service is down or data is wrong for everyone, answered within ${SUPPORT_TARGETS.enterpriseUrgent.reply}`,
      `Email support for everything else, as on the ${TEAM_PLAN.name} plan`,
      'Support terms of your own, written into your contract if you need them'
    ]
  }
];

export const PLANS_SECTION = {
  eyebrow: 'By plan',
  title: 'What each plan includes',
  lead: `Reply targets count business hours only: ${BUSINESS_HOURS.text}.`,
  /** The plain statement that these are targets. */
  note: `These are targets we work to meet, not guarantees. A message that arrives outside our hours counts from the next working morning. On Enterprise, the support terms can be set in your contract, and the contract then applies.`,
  trialNote: `Every new workspace starts on the ${TRIAL_DAYS}-day free trial.`
};

export interface ISeverity {
  level: string;
  title: string;
  text: string;
  examples: string;
}

export const SEVERITY = {
  eyebrow: 'How urgent is it?',
  title: 'Tell us how serious it is',
  lead: 'Put one of these words in your subject line. We look at urgent messages first.',
  levels: [
    {
      level: 'Urgent',
      title: 'The service is down, or data is wrong for everyone',
      text: 'Nobody in your workspace can work, or every person sees numbers you know are wrong.',
      examples: 'No one can sign in. Every board shows an error. A connection everyone relies on returns wrong totals.'
    },
    {
      level: 'High',
      title: 'Something important is broken, with no way around it',
      text: 'A main part of the product fails for several people, and there is nothing they can do instead.',
      examples: 'Scheduled digests stopped going out. Nobody can save a board.'
    },
    {
      level: 'Normal',
      title: 'Something is wrong, but work can carry on',
      text: 'One person is affected, or there is a way around the problem for now.',
      examples: 'One chart will not load. An export fails, but the data can be copied from the SQL editor.'
    },
    {
      level: 'Question',
      title: 'How do I, or what if',
      text: 'How to do something, billing and plans, your account, or an idea for the product.',
      examples: 'How do I hide a column from one role? Can we pay yearly?'
    }
  ] as ISeverity[]
};

export const REPORT = {
  eyebrow: 'Reporting a problem',
  title: 'What to send us',
  lead: 'The more of this a message has, the fewer emails it takes to fix the problem.',
  include: [
    'Your workspace address: the web address you sign in to',
    'What you did, step by step, so we can do the same',
    'What you saw: the exact error message, or what you expected instead',
    'When it happened: the date and time, with your time zone',
    'Screenshots or a short screen recording, if you can'
  ],
  neverTitle: 'Never send',
  never: [
    'Passwords, including database passwords',
    'API keys, personal keys or AI provider keys',
    'Recovery codes or sign-in codes'
  ],
  neverNote: 'We will never ask for them. If one ends up in a message by mistake, change it straight away.',
  /** The email the "Start an email" button opens, with the subject and these lines filled in. */
  subject: `Help with ${PRODUCT_NAME}`,
  templateLines: [
    'Workspace address:',
    'How urgent (urgent, high, normal or a question):',
    'What I did:',
    'What I saw:',
    'When (date, time and time zone):'
  ],
  templateCaption: 'A message we can act on',
  button: 'Start an email with these lines'
};

export interface ISupportLink {
  icon: IconName;
  title: string;
  text: string;
  href: string;
}

export const ELSEWHERE = {
  eyebrow: 'Look here first',
  title: 'The answer may already be written down',
  lead: 'Many questions are answered faster by a guide than by an email.',
  links: [
    { icon: 'book', title: 'Documentation', text: 'A guide for every part of the product, with search.', href: '/docs' },
    {
      icon: 'search',
      title: 'Troubleshooting',
      text: 'The most common problems, and how to fix each one.',
      href: '/docs/troubleshooting'
    },
    {
      icon: 'activity',
      title: 'System status',
      text: 'Whether the app and the API are answering right now.',
      href: '/status'
    },
    {
      icon: 'shield',
      title: 'A security problem?',
      text: 'Report vulnerabilities to the security team, not to support.',
      href: '/security#report'
    }
  ] as ISupportLink[]
};
