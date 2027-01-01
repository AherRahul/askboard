/**
 * The pricing page's words, also the page "Upgrade plan" in the app opens.
 *
 * Prices come from prices.ts. The free trial's list of what is unlimited comes from the `free_tier` plan that
 * GET /public/plans returns, so the page and the in-app plan card can't disagree; TRIAL_FALLBACK mirrors the
 * server's registry (askboard-server/app/plans/registry.py) for when the API can't be reached.
 */
import type { IPublicPlan } from '../site-api';
import { PRODUCT_NAME } from '../../shared/brand';
import { GRACE_DAYS, TRIAL_DAYS } from './facts';
import { PRICES, priceText, rupees, TEAM, teamMonthlyFor } from './prices';
import { IFaq } from './types';

// ── Hero ────────────────────────────────────────────────────────────────────────────────────────

export const HERO = {
  kicker: 'Pricing',
  title: 'Pay for the team,',
  accent: 'not the seats.',
  lead: `One plan covers your workspace. ${priceText(PRICES.teamMonthly)} a month includes ${TEAM.members} people, and each person after that is ${priceText(PRICES.extraMember)}. Anyone who only views a shared board, link or embed is free.`
};

// ── The three plans ─────────────────────────────────────────────────────────────────────────────

export const TRIAL = {
  name: 'Free trial',
  price: '₹0',
  per: `for ${TRIAL_DAYS} days`,
  line: 'Every feature, no limits, no card. Try it on your real data.',
  after: `When the ${TRIAL_DAYS} days are up you get ${GRACE_DAYS} more to choose a plan. After that the workspace pauses until a plan starts, and nothing is deleted.`,
  button: 'Start the free trial'
};

export const TEAM_PLAN = {
  name: 'Team',
  tag: 'Best for most teams',
  line: `For teams past the trial. Everything in ${PRODUCT_NAME}, for everyone you add.`,
  checks: [
    'Every feature: AI answers, the SQL and Python editors, alerts and automations',
    'Slack, WhatsApp and your own email server',
    'Public links, embeds, TV mode and PDF export',
    'Custom roles, and rules on rows and columns',
    'Your trial workspace simply carries on',
    'Start today, or when your current period ends'
  ],
  /** three short facts along the bottom of the Team panel */
  facts: [
    { value: '₹0', label: 'for people who only view boards, links and embeds' },
    { value: 'No markup', label: 'on AI: questions run on your own key' },
    { value: '2 months', label: 'free when you pay for a year' }
  ],
  primary: 'Start with the free trial',
  secondary: 'Upgrade a workspace'
};

export const ENTERPRISE_PLAN = {
  name: 'Enterprise',
  price: 'Custom',
  line: 'For larger organizations with more people, more data and stricter rules.',
  checks: [
    'Set up together with our team',
    'Roles scoped to chosen sources, datasets and boards',
    'A log of who signed in and what they read',
    'Two-step sign-in required for everyone',
    'Billing by invoice, yearly'
  ],
  button: 'See Enterprise'
};

/** The free trial as the server's registry defines it (used when GET /public/plans can't be reached). */
export const TRIAL_FALLBACK: IPublicPlan = {
  key: 'free_tier',
  name: 'Free tier',
  is_trial: true,
  trial_days: TRIAL_DAYS,
  grace_days: GRACE_DAYS,
  limits: [
    ['members', 'Members', 'count'],
    ['roles', 'Custom roles', 'count'],
    ['databases', 'Sources', 'count'],
    ['datasets', 'Datasets', 'count'],
    ['charts', 'Charts', 'count'],
    ['dashboards', 'Boards', 'count'],
    ['chat_channels', 'Chat channels', 'count'],
    ['chat_history_days', 'Chat history', 'cap'],
    ['chat_all_mentions_per_day', '@all per day', 'cap'],
    ['chat_group_dm_max_members', 'Group message size', 'cap']
  ].map(([key, name, kind]) => ({
    key,
    name,
    max: null,
    kind: kind as 'count' | 'cap',
    unit: null,
    group: key.startsWith('chat') ? 'Team chat' : null
  })),
  features: [
    ['integration.smtp', 'Own email server (SMTP)', 'Integrations'],
    ['integration.slack', 'Slack', 'Integrations'],
    ['integration.whatsapp', 'WhatsApp', 'Integrations'],
    ['integration.ai', 'AI & LLM services', 'Integrations'],
    ['service.public_links', 'Public board links', 'Services'],
    ['service.embedding', 'Embedded boards', 'Services'],
    ['service.pdf_export', 'PDF export', 'Services'],
    ['service.scheduled_reports', 'Scheduled digests', 'Services'],
    ['service.file_uploads', 'File uploads', 'Services'],
    ['service.imported_datasets', 'Imported datasets', 'Services'],
    ['service.api_keys', 'Personal API keys', 'Services'],
    ['chat.email', 'Chat email notifications', 'Team chat'],
    ['chat.push', 'Chat push notifications', 'Team chat']
  ].map(([key, label, group]) => ({ key, label, group, enabled: true }))
};

/**
 * The trial's "unlimited" list: "Unlimited {name in lower case}" for each limit without a maximum, then "Every
 * feature switched on" when every feature is on.
 */
export function trialChecks(plan: IPublicPlan): string[] {
  const checks = plan.limits
    .filter((limit) => limit.max === null)
    .map((limit) => `Unlimited ${limit.name.toLowerCase()}`);
  if (plan.features.length > 0 && plan.features.every((feature) => feature.enabled)) {
    checks.push('Every feature switched on');
  }
  return checks;
}

// ── The calculator band ─────────────────────────────────────────────────────────────────────────

export const CALCULATOR = {
  kicker: 'Your price',
  title: 'Slide to your team size.',
  lead: 'The total is what you pay. No platform fee, no add-ons, no charge per question asked.',
  notes: [
    {
      title: 'Who counts as a person?',
      text: 'Anyone who signs in to build, ask or explore. People who only open a public link, an embedded board or a digest never count.'
    },
    {
      title: 'What about AI costs?',
      text: `Questions run on your organization's own AI key, so your provider bills you directly for what you use. ${PRODUCT_NAME} adds nothing on top.`
    },
    {
      title: 'Changing size later',
      text: 'Add people whenever you like; the price follows. Going over a limit never removes anything you already built.'
    }
  ]
};

// ── A team of ten, elsewhere ────────────────────────────────────────────────────────────────────

/** What 10 people cost per month at list prices (checked on the dates the compare pages give). */
export interface IPeerPrice {
  tool: string;
  /** the plan or set-up the price is for */
  setup: string;
  price: string;
  href: string;
  ours?: boolean;
}

const POWER_BI_PRO_INR = 1165;

export const TEN_PEOPLE = {
  kicker: 'Next to the others',
  title: 'What a team of ten pays.',
  lead: 'List prices for ten people, a month, before tax. Per-seat tools charge viewers too; we only charge the people who sign in.',
  rows: [
    {
      tool: PRODUCT_NAME,
      setup: `Team plan: ${TEAM.members} included + 5 × ${priceText(PRICES.extraMember)}`,
      price: rupees(teamMonthlyFor(10)),
      href: '/pricing',
      ours: true
    },
    {
      tool: 'Power BI',
      setup: '10 Pro licences, billed yearly, India pricing',
      price: rupees(POWER_BI_PRO_INR * 10),
      href: '/compare/power-bi'
    },
    {
      tool: 'Tableau',
      setup: '3 Creators + 7 Viewers, Standard edition, billed yearly',
      price: '$330',
      href: '/compare/tableau'
    },
    {
      tool: 'Metabase Cloud',
      setup: 'Pro plan, 10 users (the first with row and column rules)',
      price: '$575',
      href: '/compare/metabase'
    }
  ] as IPeerPrice[],
  note: 'Prices as each vendor lists them, in their own currency, checked on 27 November 2026. Sources and details are on each compare page.'
};

// ── In every plan ───────────────────────────────────────────────────────────────────────────────

export const INCLUDED = {
  kicker: 'In every plan',
  title: 'No feature sits behind a higher tier.',
  groups: [
    {
      title: 'Ask and analyse',
      items: [
        'Plain-English questions with the SQL shown',
        'SQL editor with saved queries',
        'Python editor sandbox',
        'AI apps over MCP'
      ]
    },
    {
      title: 'Boards and sharing',
      items: [
        'Live boards with shared filters',
        'Public links and embeds',
        'TV mode and PDF export',
        'Scheduled digests'
      ]
    },
    {
      title: 'Watch and automate',
      items: [
        'Alerts on any chart or dataset',
        'Email, Slack and WhatsApp',
        'Automations on a schedule',
        'Imported datasets that refresh'
      ]
    },
    {
      title: 'Control',
      items: ['Admin, member and custom roles', 'Row and column rules', 'Two-step sign-in', 'Audit trail']
    }
  ]
};

// ── FAQ ─────────────────────────────────────────────────────────────────────────────────────────

export const FAQ_HEADING = {
  kicker: 'Money questions',
  title: 'The fine print, in plain words.'
};

export const FAQ: IFaq[] = [
  {
    question: 'Is it priced per user?',
    answer: [
      `Per team, with people included. ${priceText(PRICES.teamMonthly)} a month covers ${TEAM.members} people and each extra person is ${priceText(PRICES.extraMember)}. People who only view shared boards, links, embeds or digests are free and need no account.`
    ]
  },
  {
    question: 'Do I need a card for the free trial?',
    answer: [
      `No. Sign up with your email and the ${TRIAL_DAYS}-day trial starts with every feature switched on and no limits on people, sources or boards.`
    ]
  },
  {
    question: 'What happens when the trial ends?',
    answer: [
      `The workspace keeps working for ${GRACE_DAYS} more days, and admins see a reminder. Then it pauses until a plan starts. Your data and work are never deleted along the way.`
    ]
  },
  {
    question: 'Is it cheaper to pay yearly?',
    answer: [
      `Yes, by two months. ${priceText(PRICES.teamYearly)} a year works out at ${priceText(PRICES.teamYearlyPerMonth)} a month, against ${priceText(PRICES.teamMonthly)} paid monthly. Extra people get the same two months off.`
    ]
  },
  {
    question: 'Are taxes included?',
    answer: ['No. Prices are in Indian rupees before GST, which is added at 18%.']
  },
  {
    question: "What isn't included?",
    answer: [
      'What your AI provider charges for the questions you ask (they run on your own key), the cost of running your own database, and messages sent through your own Slack, WhatsApp or email accounts.'
    ]
  },
  {
    question: 'What if a plan change leaves us over a limit?',
    answer: [
      "Nothing is removed. Everything you already have stays; you just can't add more of that thing until you're back under the limit or on a bigger plan."
    ]
  },
  {
    question: 'How do I start a plan or change it?',
    answer: [
      'Write to us from the [contact page](/contact) with your workspace address. We apply the plan to the workspace you already use, from today or from the end of the current period, whichever you prefer.'
    ]
  }
];
