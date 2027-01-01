/**
 * The website's fixed pages: address, tab title, meta description and the date their content last changed
 * (plan 12, 3.0 and 3.34). Each page reads its own entry for usePageMeta, and the build script reads the whole
 * list for the sitemap and llms.txt, so the browser tab, the search snippet and the generated files agree.
 *
 * Pages made from a template (features, examples, compare, blog posts, videos) carry the same fields in their
 * own content files.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { PRICES, priceText, TEAM } from './prices';
import { IPageMeta } from './types';

export type PageKey =
  | 'home'
  | 'solutions'
  | 'pricing'
  | 'features'
  | 'examples'
  | 'compare'
  | 'enterprise'
  | 'security'
  | 'blog'
  | 'videos'
  | 'resources'
  | 'about'
  | 'contact'
  | 'status'
  | 'privacy'
  | 'terms'
  | 'cookiePolicy'
  | 'integrations'
  | 'changelog'
  | 'support'
  | 'partners'
  | 'trust'
  | 'securityPack'
  | 'dpa';

export const PAGES: Record<PageKey, IPageMeta> = {
  home: {
    path: '/',
    title: PRODUCT_NAME,
    description: `${PRODUCT_NAME} turns your databases and files into boards you can click, and answers plain-English questions about them, either in the product or through your AI client.`,
    summary:
      'What the product does, the four steps from a question to a board, what is inside, how permissions travel, the data sources, the price and the common questions.',
    updated: '2026-12-26'
  },
  solutions: {
    path: '/solutions',
    title: 'Solutions',
    description:
      'What changes when a team moves its reports from spreadsheets and hand-run queries to one place for boards, SQL, Python, AI and alerts.',
    summary:
      'Switching from spreadsheets, hand-run queries or another BI tool, use cases, and who in the team uses what.',
    updated: '2026-12-26'
  },
  pricing: {
    path: '/pricing',
    title: 'Pricing',
    description: `The Team plan is ${priceText(PRICES.teamMonthly)} a month for ${TEAM.members} people and ${priceText(PRICES.extraMember)} for each extra person; people who only view are free. The first 14 days are free, and no card is needed.`,
    summary:
      'The free trial, the Team plan and Enterprise, a team-size price calculator, what ten people pay in other tools, what every plan includes, and the money questions.',
    updated: '2026-12-26'
  },
  features: {
    path: '/features',
    title: 'Features',
    description:
      'Ask AI, AI connectors over MCP, access rules for rows and columns, alerts and digests, and the SQL and Python editors.',
    summary: 'The five feature areas, each with its own page.',
    updated: '2026-12-26'
  },
  examples: {
    path: '/examples',
    title: 'Live examples',
    description:
      'Open a live board built on sample data, no sign-up needed: sales, SaaS, retail, finance, marketing, support and stock.',
    summary: 'Seven boards on sample data that anyone can open.',
    updated: '2026-12-26'
  },
  compare: {
    path: '/compare',
    title: 'Compare tools',
    description: `Scorecards for ${PRODUCT_NAME} against Power BI, Tableau, Metabase, Superset, Looker Studio and Zoho Analytics: who should pick which, what each costs, and a source for every claim.`,
    summary: 'Six scorecards against other BI tools, with prices and sources.',
    updated: '2026-12-26'
  },
  enterprise: {
    path: '/enterprise',
    title: 'Enterprise',
    description:
      'For larger organizations: roles you define and scope, rules on rows and columns, an audit trail, and AI that never goes beyond the rights of the person using it.',
    summary: 'What larger organizations get: governance, governed AI and help with set-up.',
    updated: '2026-12-26'
  },
  security: {
    path: '/security',
    title: 'Security',
    description: `How ${PRODUCT_NAME} keeps organizations apart, encrypts database credentials, limits what each person and each AI client can read, and records who did what.`,
    summary:
      'Isolation, access control, encryption, account protection, safe connections, governed AI and the audit trail.',
    updated: '2026-12-26'
  },
  blog: {
    path: '/blog',
    title: 'Blog',
    description: 'Plain-English guides on dashboards, SQL, row-level security and using AI on business data safely.',
    summary: 'How-to guides and explainers.',
    updated: '2026-12-25'
  },
  videos: {
    path: '/videos',
    title: 'Videos',
    description: `Short narrated recordings of ${PRODUCT_NAME} doing one real task each, from a first board to connecting an AI client, each beside its written guide.`,
    summary: 'Narrated product recordings, and the ones on the way.',
    updated: '2026-12-26'
  },
  resources: {
    path: '/resources',
    title: 'Resources',
    description: `Where to start with each part of ${PRODUCT_NAME}: the quickstart, a guide for every part of the product, and product updates by email.`,
    summary: 'Starting points into the docs, other ways to learn, and the product updates newsletter.',
    updated: '2026-12-26'
  },
  about: {
    path: '/about',
    title: 'About us',
    description: `Why ${PRODUCT_NAME} exists and what we care about: answers anyone can check, one place for the whole team, and data that stays yours.`,
    summary: 'Why the product exists, and what we care about.',
    updated: '2026-12-26'
  },
  contact: {
    path: '/contact',
    title: 'Contact us',
    description: 'Write to sales, support or security, or send us feedback. A person reads every message.',
    summary: 'The sales, support, feedback and security addresses.',
    updated: '2026-12-25'
  },
  status: {
    path: '/status',
    title: 'System status',
    description: `Whether the ${PRODUCT_NAME} application and API are answering right now.`,
    summary: 'A live health check of the application and API.',
    updated: '2026-12-25'
  },
  privacy: {
    path: '/privacy',
    title: 'Privacy Policy',
    description: `What personal data ${PRODUCT_NAME} collects, why, who receives it, how long it is kept, and your rights under Indian law.`,
    updated: '2026-12-26'
  },
  terms: {
    path: '/terms',
    title: 'Terms of Service',
    description: `The terms for using ${PRODUCT_NAME}: your account, your data, the AI features, acceptable use, plans and payment, and disputes.`,
    updated: '2026-12-26'
  },
  cookiePolicy: {
    path: '/cookie-policy',
    title: 'Cookie Policy',
    description: `The cookies and browser storage ${PRODUCT_NAME} uses, what each one is for, and how to clear them.`,
    updated: '2026-12-26'
  },
  integrations: {
    path: '/integrations',
    title: 'Integrations',
    description: `Every database, warehouse, file type and app ${PRODUCT_NAME} reads from, and every channel it sends alerts and digests to.`,
    summary:
      'Databases, cloud warehouses, files, spreadsheets and business apps, the alert channels, and the AI clients.',
    updated: '2026-12-26'
  },
  changelog: {
    path: '/changelog',
    title: 'Changelog',
    description: `What is new in ${PRODUCT_NAME}, release by release: new features, improvements and fixes.`,
    summary: 'Every release, newest first, with what it added, improved or fixed.',
    updated: '2026-12-26'
  },
  support: {
    path: '/support',
    title: 'Support',
    description: `How to get help with ${PRODUCT_NAME} on each plan, how quickly we aim to reply, and what to send so we can help faster.`,
    summary: 'Help on the free trial, the Team plan and Enterprise, reply targets, and how to report a problem.',
    updated: '2026-12-26'
  },
  partners: {
    path: '/partners',
    title: 'Partners',
    description: `For consultants, agencies, resellers and accounting firms with TallyPrime clients, who set up boards and data for their clients on ${PRODUCT_NAME}.`,
    summary: 'Who the partner program is for, what partners get, and how to apply.',
    updated: '2026-12-26'
  },
  trust: {
    path: '/trust',
    title: 'Trust center',
    description: `How ${PRODUCT_NAME} handles personal data under India's DPDP Act: our role, your rights, breach notice, where data is kept and who processes it.`,
    summary:
      'Our role under the DPDP Act, data rights, breach notice, data location, service providers and the documents.',
    updated: '2026-12-26'
  },
  securityPack: {
    path: '/security/pack',
    title: 'Security pack',
    description: `The answers a security review usually asks for about ${PRODUCT_NAME}, on one page you can print or save as a PDF.`,
    summary:
      'Encryption, sign-in, access control, logging, data handling and service providers, in one printable page.',
    updated: '2026-12-26'
  },
  dpa: {
    path: '/dpa',
    title: 'Data Processing Addendum',
    description: `The terms under which ${PRODUCT_NAME} processes personal data on behalf of your organization.`,
    updated: '2026-12-26'
  }
};
