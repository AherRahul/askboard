/**
 * Resources `/resources` (plan 12, 3.25): eight starting points into the docs (the quickstart pinned first),
 * the product updates newsletter, and the site's other places to learn. Card titles are labels and kept; the
 * lines are ours.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { IconName } from './types';

export interface IResourceCard {
  icon: IconName;
  title: string;
  text: string;
  href: string;
}

export const HERO = {
  kicker: 'Resources',
  title: 'Everything you need to',
  accent: 'find your feet',
  lead: `Where to start with each part of ${PRODUCT_NAME}. Every guide is a short page in the docs with the steps in order, so you can follow along in another tab.`,
  /** The first card, pinned beside the headline as the place to begin. */
  startCaption: 'Start here',
  startButton: 'Open the quickstart'
};

/** The section headings of the Resources page. */
export const SECTIONS = {
  guidesTitle: 'Pick up where you are',
  guidesLead: 'Each guide covers one part of the product, from your first dataset to who may see which rows.',
  moreTitle: 'Other ways to learn',
  moreLead: 'Read, watch or click around: whichever suits you.'
};

/** "Other ways to learn": the rest of the site's learning places. */
export const MORE_WAYS: IResourceCard[] = [
  {
    icon: 'book',
    title: 'Documentation',
    text: 'Every guide, searchable, with the steps in order.',
    href: '/docs'
  },
  {
    icon: 'layout-dashboard',
    title: 'Live boards',
    text: 'Real boards on sample data, open to anyone.',
    href: '/examples'
  },
  {
    icon: 'file-text',
    title: 'Blog',
    text: 'Plain-English notes on dashboards, SQL, security and AI.',
    href: '/blog'
  },
  {
    icon: 'play',
    title: 'Videos',
    text: 'Narrated recordings of single tasks; the first ones are on the way.',
    href: '/videos'
  }
];

export const CARDS: IResourceCard[] = [
  {
    icon: 'rocket',
    title: 'Quickstart',
    text: 'From a file to a shared board in about fifteen minutes.',
    href: '/docs/quickstart'
  },
  {
    icon: 'table',
    title: 'Datasets and metrics',
    text: 'Turn a table or a query into something everyone can chart.',
    href: '/docs/datasets'
  },
  {
    icon: 'sparkles',
    title: 'Ask AI',
    text: 'Ask questions in plain English and check every answer.',
    href: '/docs/insight-ai'
  },
  {
    icon: 'bot',
    title: 'Connect Claude, ChatGPT or Gemini',
    text: 'Use your AI client with your workspace, as yourself.',
    href: '/docs/mcp-connect-clients'
  },
  {
    icon: 'users',
    title: 'Members and roles',
    text: 'Invite people and decide what each role may do.',
    href: '/docs/members-and-roles'
  },
  {
    icon: 'eye-off',
    title: 'Access rules',
    text: 'Show each person only the rows and columns they should see.',
    href: '/docs/row-and-column-security'
  },
  {
    icon: 'bell',
    title: 'Alerts & digests',
    text: 'Hear about it when a number moves, or get it on a schedule.',
    href: '/docs/alerts-and-reports'
  },
  {
    icon: 'shield',
    title: 'Security overview',
    text: 'How data is kept apart, encrypted and governed.',
    href: '/security'
  }
];

export const NEWSLETTER = {
  kicker: 'Product updates',
  title: 'Hear when something new',
  accent: 'ships',
  line: 'A short email now and then when we ship something new. Leave the list whenever you like.',
  label: 'Email address',
  placeholder: 'you@company.com',
  button: 'Subscribe',
  success: 'Thanks. Check your inbox to confirm.'
};
