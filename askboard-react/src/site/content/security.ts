/**
 * Security `/security` (plan 12, 3.22). In page order: the hero with four hard facts, the path every query
 * takes (the ink band), the eight topics, the questions, and how to report a vulnerability. Each sentence says
 * what this build really does (plans 00, 01, 07, 08 and 09; the docs pages settings-security, settings-guardrails
 * and audit-log).
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { IconName, IFaq } from './types';

export interface ISecurityTopic {
  id: string;
  icon: IconName;
  title: string;
  paragraphs: string[];
}

export const HERO = {
  eyebrow: 'Security',
  title: 'Locked down by default, and',
  accent: 'open about how',
  lead: `How ${PRODUCT_NAME} keeps organizations apart, keeps secrets secret, limits what each person and each AI client can read, and keeps a record of it all. Plain descriptions of what the product does, and nothing it doesn't.`
};

/** Four facts, set large under the hero. */
export const SPECS = [
  { value: 'AES-256-GCM', label: 'for database passwords, AI keys and integration secrets at rest' },
  { value: 'Argon2id', label: 'for password hashes, with two-step sign-in admins can require' },
  { value: 'Read-only', label: 'database sessions unless an admin allows writes, with a time limit on queries' },
  { value: 'Fail safe', label: 'a row rule that can no longer apply shows no rows, never all of them' }
];

export interface IPathStep {
  name: string;
  text: string;
}

/** The ink band: what a request goes through, whoever (or whatever) makes it. */
export const PATH = {
  eyebrow: 'Every request',
  title: 'The same checks, whether a person asks or',
  accent: 'their AI does',
  lead: 'Opening a board, running a query in the SQL editor, or a question from Ask AI or an AI client: each one takes the same path.',
  steps: [
    { name: 'Organization', text: 'Matched to its organization. Nothing that belongs to another is in reach.' },
    { name: 'Role and scope', text: "Screens and API calls the role doesn't allow are refused, not just hidden." },
    { name: 'Row and column rules', text: "The person's rules are added to the query itself." },
    { name: 'A guarded session', text: 'Read-only unless an admin allows writes, and stopped at the time limit.' },
    { name: 'On the record', text: 'Sign-ins, permission changes and data access land in the audit trail.' }
  ] as IPathStep[]
};

export const TOPICS_INTRO = {
  eyebrow: 'In detail',
  title: 'Eight things we do, in plain words',
  nav: 'Topics on this page'
};

export const TOPICS: ISecurityTopic[] = [
  {
    id: 'organization-isolation',
    icon: 'building',
    title: 'Organization isolation',
    paragraphs: [
      "Every organization has its own workspace address, members, connections, datasets, charts and boards. Every request is checked against the organization it belongs to, so one organization can never read another's objects or data."
    ]
  },
  {
    id: 'scoped-access',
    icon: 'users',
    title: 'Role-based, scoped access',
    paragraphs: [
      "Members get the admin role, the member role or a custom role built right by right. A role can be limited to chosen sources, datasets, charts or boards, and screens and API calls a role doesn't allow are refused, not just hidden."
    ]
  },
  {
    id: 'row-column-security',
    icon: 'eye-off',
    title: 'Access rules',
    paragraphs: [
      'Row rules filter what a role may read and column rules hide sensitive fields. They are added to every query that reads a dataset: charts, boards, downloads, public links, embeds, Ask AI and AI clients.',
      "Rules fail safe: if one can no longer be applied, the person sees no rows rather than all of them. And a person under a rule is kept out of that connection in the SQL and Python editors, so the rule can't be bypassed with a query."
    ]
  },
  {
    id: 'encrypted-credentials',
    icon: 'lock',
    title: 'Encrypted credentials',
    paragraphs: [
      'Database passwords, AI provider keys and integration secrets are encrypted at rest with AES-256-GCM under a versioned key ring, and no screen or API reply sends them back. A saved secret shows as dots: you can replace it, never read it.'
    ]
  },
  {
    id: 'account-protection',
    icon: 'key',
    title: 'Account protection',
    paragraphs: [
      'Passwords are stored as Argon2id hashes. Two-step sign-in works with any authenticator app and comes with recovery codes, and admins can require it. Sign-in attempts are rate limited, and you can sign out of every device at once.',
      'Admins can also set a minimum password length, require email verification, end idle sessions sooner, and limit invitations to the email domains they trust.'
    ]
  },
  {
    id: 'safe-connections',
    icon: 'database',
    title: 'Safe database connections',
    paragraphs: [
      "Connections open read-only sessions unless an admin allows writes, and queries have a time limit. Before connecting, the host is checked so the workspace can't be pointed at private or internal network addresses."
    ]
  },
  {
    id: 'governed-ai',
    icon: 'bot',
    title: 'Governed AI',
    paragraphs: [
      'Ask AI, and any AI client that connects over MCP, works as the signed-in member: it gets their role and their row and column rules, nothing more. Admins choose what AI clients may do; deleting things or sending data to other people waits for approval, and every AI action is listed in the AI log.'
    ]
  },
  {
    id: 'audit-log',
    icon: 'history',
    title: 'Audit trail',
    paragraphs: [
      'Sign-ins, changes to members, roles and permissions, and access to data are recorded, and no one can edit an entry. Organization admins can search, filter and export the record.'
    ]
  }
];

export const FAQ: IFaq[] = [
  {
    question: `Does ${PRODUCT_NAME} store a copy of my database?`,
    answer: [
      'Not by default: charts and boards query your database live, and answers may be cached for a short time. A dataset you choose to import, and a file you upload, are stored copies.'
    ]
  },
  {
    question: 'Who can see which data?',
    answer: [
      'Members see what their role allows, narrowed by any row and column rules that cover them. Public links, embeds and TV screens run as the role chosen for them.'
    ]
  },
  {
    question: 'What does Ask AI send to an AI provider?',
    answer: [
      "Your question, descriptions of the datasets you may read, and the rows a query returns when they are needed for the answer. It goes to your organization's own provider account, under your terms with that provider."
    ]
  },
  {
    question: 'How do I report a vulnerability?',
    answer: [
      "Email our security address privately (see [Report a vulnerability](#report)). Please don't open a public issue."
    ]
  }
];

export const REPORT = {
  title: 'Report a vulnerability',
  line: 'Found a security problem? Tell us privately and give us a chance to fix it before you share it. We read every report.',
  securityTxt: 'Our contact details are also in /.well-known/security.txt.'
};

export const CLOSING =
  'Doing a security review? The [security pack](/security/pack) puts the answers on one printable page, and the [trust center](/trust) covers personal data and your rights. For access control in bigger organizations, see the [enterprise page](/enterprise).';
