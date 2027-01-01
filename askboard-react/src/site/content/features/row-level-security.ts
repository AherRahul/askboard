/** Access rules (row and column rules) `/features/row-level-security` (plan 12, 3.16). */
import { IFeature } from './types';

export const ROW_LEVEL_SECURITY: IFeature = {
  slug: 'row-level-security',
  name: 'Access rules',
  icon: 'eye-off',
  cardTitle: 'Everyone sees just the rows and columns meant for them',
  cardText: 'Rules filter rows and hide columns by role, and they hold in every chart, board, download and AI answer.',
  title: 'Everyone sees the rows and columns',
  titleAccent: 'meant for them',
  lead: 'Write a rule once on a dataset, such as "region is Europe" for the Europe team, or hide a salary column from everyone but finance. The same rule holds wherever that data appears.',
  description:
    'Row rules filter what each role can read and column rules hide sensitive fields, in boards, downloads, SQL and AI answers alike.',
  guide: '/docs/row-and-column-security',
  mock: 'rls',
  getTitle: 'Rules that hold wherever the data shows up',
  whatYouGet: [
    { title: 'Row rules', text: 'Filter the rows a role may read, with a condition on any column.' },
    { title: 'Column rules', text: 'Hide sensitive columns from the roles that should not see them.' },
    {
      title: 'Everywhere the data appears',
      text: 'Charts, boards, downloads, Ask AI and AI clients all apply the rules.'
    },
    {
      title: 'No way around them in SQL',
      text: 'Raw SQL and Python on that connection are closed to anyone a row rule covers, unless their role explicitly opens them.'
    },
    { title: "See who's covered", text: 'Each rule lists the roles and members it applies to.' },
    { title: 'On every plan', text: 'Access rules are part of the product, not an upgrade.' }
  ],
  moment: {
    eyebrow: 'Write it once',
    title: 'One rule, kept',
    accent: 'everywhere the data goes',
    text: 'A row rule is added to every query that reads its dataset: charts, boards, downloads, public links, embeds, Ask AI and AI clients. And it fails safe. If a rule can no longer be applied, the person sees no rows, never all of them.',
    caption: 'One row rule (example)',
    rows: [
      ['Dataset', 'Won deals'],
      ['Rule', "region = 'Europe'"],
      ['Applies to', 'The Regional analyst role'],
      ['Holds in', 'Charts, boards, downloads, links, embeds and AI'],
      ['If it breaks', 'No rows at all, not every row']
    ]
  },
  stepsTitle: 'Your first rule in three steps',
  steps: [
    'Create the roles your teams need, or use the admin and member roles.',
    'On a dataset, add a row rule or a column rule and choose the roles it applies to.',
    'Check who is covered, then open a board as a covered member to see the result.'
  ],
  guides: [
    { label: 'Access rules', href: '/docs/row-and-column-security' },
    { label: 'Members and roles', href: '/docs/members-and-roles' },
    { label: 'Audit trail', href: '/docs/audit-log' }
  ],
  faq: [
    {
      question: 'Do the rules apply to public links?',
      answer: [
        'Yes. A public link, an embedded board or a TV screen runs as the role chosen for it, so the rules for that role apply to everyone who opens it.'
      ]
    },
    {
      question: 'Can one person be covered by several rules?',
      answer: [
        'Yes. When several row rules apply, a row has to pass each of them to be shown. And rules fail safe: if a rule stops working (say its column was dropped), the person gets no rows at all, never every row.'
      ]
    },
    {
      question: 'Does Ask AI respect the rules?',
      answer: [
        'Yes. Whether the question comes through Ask AI or an AI client over MCP, the query runs as the person who asked, under their rules.'
      ]
    }
  ],
  worksWith: ['insight-ai', 'mcp'],
  updated: '2026-12-26'
};
