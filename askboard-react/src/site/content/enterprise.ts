/**
 * Enterprise `/enterprise` (plan 12, 3.21). In page order: the hero with four facts about the controls, the
 * layers access passes through (organization, role and scope, row and column rules, then the person or their
 * AI), governed AI, the controls one by one, how an Enterprise plan starts, and the questions from larger teams.
 *
 * Every control described here is in this build (plans 07, 08 and 09); the numbers in FACTS come from the docs
 * (settings-guardrails, settings-security, mcp-setup) and the Team price from prices.ts.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { PRICES, priceText, TEAM } from './prices';
import { IFaq, IIconItem } from './types';

export const HERO = {
  eyebrow: 'Enterprise',
  title: 'Every team gets its own answers. You keep',
  accent: 'the keys',
  lead: `${PRODUCT_NAME} lets each team build its own boards and ask its own questions, while the people who own the data decide, rule by rule, who may see what. AI follows the same rules as everyone else.`
};

/** Four numbers about the controls, from the docs. */
export const FACTS = [
  { value: '11', label: 'toolsets an admin can allow or switch off for AI clients' },
  { value: '3', label: 'access levels for an AI connection: Read, Write and Admin' },
  { value: '365', label: 'days of audit trail kept by default, and up to 3,650' },
  { value: '50', label: 'email domains you can limit invitations to' }
];

export interface ILayer {
  name: string;
  text: string;
}

export const LAYERS = {
  eyebrow: 'Who sees what',
  title: 'Access narrows layer by layer, for people and AI alike',
  lead: 'Every request passes through the same four layers. Each one can only take access away, never add to what the layer above allowed.',
  items: [
    {
      name: 'Your organization',
      text: 'Its own address, members, connections and data, kept apart from every other organization.'
    },
    {
      name: 'Roles and scopes',
      text: 'Admin, member, or a role you build right by right, limited to chosen sources, datasets, charts or boards.'
    },
    {
      name: 'Row and column rules',
      text: "Filter the rows a role may read and hide the columns it shouldn't see, in every chart, download and AI answer."
    },
    {
      name: 'The person, or their AI',
      text: 'Sees what is left. Ask AI and AI clients get exactly the same, never more.'
    }
  ] as ILayer[]
};

export const GOVERNED_AI = {
  eyebrow: 'Governed AI',
  title: 'AI that asks before it acts on',
  accent: 'other people',
  lead: 'Ask AI and AI clients work as the signed-in member. Whatever would reach other people waits on an approval page until a person says yes.',
  checks: [
    'Ask AI and AI clients act as the signed-in member, never with more rights',
    'Deleting, publishing or sending data to other people waits for approval',
    'Every AI action is listed in the AI log, with undo where it applies',
    'One switch stops every AI connection in the workspace at once'
  ],
  caption: 'An AI client asked to send a digest to someone outside the team. Nothing is sent until a person approves.',
  link: { label: 'Approvals, undo and the AI log', href: '/docs/ai-approvals' }
};

export const GOVERNANCE: { eyebrow: string; title: string; lead: string; items: IIconItem[]; after: string } = {
  eyebrow: 'The controls',
  title: 'Everything a data owner can switch, one by one',
  lead: 'Each of these is part of the product today, and each has a guide in the docs.',
  items: [
    { icon: 'users', title: 'Custom roles', text: 'Build roles right by right on top of the admin and member roles.' },
    {
      icon: 'layers',
      title: 'Resource scopes',
      text: 'Limit a role to chosen sources, datasets, charts or boards.'
    },
    {
      icon: 'eye-off',
      title: 'Access rules',
      text: 'Filter rows and hide columns by role, everywhere data appears.'
    },
    {
      icon: 'history',
      title: 'Audit trail',
      text: 'Sign-ins, permission changes and data access, searchable by admins and exportable as CSV.'
    },
    {
      icon: 'key',
      title: 'Two-step sign-in',
      text: 'Authenticator app codes and recovery codes, and admins can make them compulsory.'
    },
    {
      icon: 'mail',
      title: 'Invite domains',
      text: 'Limit members, and email alerts and digests, to the email domains you trust.'
    },
    {
      icon: 'lock',
      title: 'Encrypted credentials',
      text: 'Database passwords and API keys are stored encrypted, and no screen shows them a second time.'
    },
    {
      icon: 'sliders',
      title: 'Guardrails',
      text: 'Query time limits, row limits, Python editor limits and how long history is kept.'
    }
  ],
  after: "The [security page](/security) explains how each organization's data is separated and protected."
};

export const START = {
  eyebrow: 'How it starts',
  title: 'From first email to a workspace that fits',
  lead: 'No migration project. The plan is applied to the workspace you already use.',
  items: [
    {
      title: 'Write to us',
      text: 'Email sales with your workspace address, roughly how many people will use it, and what you need.'
    },
    {
      title: 'Agree the limits',
      text: 'We set members, sources, datasets, charts and boards to fit your headcount and your data.'
    },
    {
      title: 'Keep working',
      text: 'The plan is applied to your workspace. Nothing moves, and everything built in the trial stays.'
    }
  ],
  smaller: `A smaller team? The Team plan is ${priceText(PRICES.teamMonthly)} a month for ${TEAM.members} members, with no call needed. [See pricing](/pricing).`
};

export const FAQ: IFaq[] = [
  {
    question: 'Can we limit what each team sees?',
    answer: [
      'Yes. Scope roles to the sources, datasets, charts and boards each team needs, and add row and column rules on shared datasets so people see only their own rows.'
    ]
  },
  {
    question: 'How do we keep track of who did what?',
    answer: [
      'Sign-ins, changes to permissions and reads of data all go into the audit trail. Whatever the AI does also appears in the AI log, showing who asked and what happened.'
    ]
  },
  {
    question: 'Can we control what AI clients may do?',
    answer: [
      'Yes. An admin turns AI connectors on, chooses the toolsets and the access level, decides which actions need approval, and can stop every connection at once.'
    ]
  },
  {
    question: 'How is an Enterprise plan priced?',
    answer: [
      `It is priced for your organization, by the limits you need. For reference, the Team plan is ${priceText(PRICES.teamMonthly)} a month for ${TEAM.members} members and ${priceText(PRICES.extraMember)} for each member after that, before GST.`
    ]
  },
  {
    question: 'How is an Enterprise plan set up?',
    answer: [
      'Email sales with your workspace address and what you need. We apply the plan to the workspace you already use, with limits that fit your headcount and data.'
    ]
  }
];
