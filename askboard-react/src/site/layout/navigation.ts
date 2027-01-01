/**
 * The website's navigation: what the header's two menus, the phone sheet and the footer list.
 *
 * Header (left to right, next to the logo): "Features" (a menu of the five feature pages), "Live boards",
 * "Pricing", "Docs" and "More" (a menu of the rest: why Askboard, learning material, the company). The footer
 * has its own grouping, with a column of the compare pages.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { IconName } from '../content/types';

export interface INavItem {
  title: string;
  href: string;
  description: string;
  icon: IconName;
}

/** The Features menu: one row per feature page, then "All features". */
export const FEATURES_MENU: INavItem[] = [
  {
    title: 'Ask AI',
    href: '/features/insight-ai',
    description: 'Ask in plain English, see the SQL behind every answer',
    icon: 'sparkles'
  },
  {
    title: 'AI connectors (MCP)',
    href: '/features/mcp',
    description: 'Use your data from Claude, ChatGPT and Gemini',
    icon: 'plug'
  },
  {
    title: 'Access rules',
    href: '/features/row-level-security',
    description: 'One rule, applied to every chart, query and answer',
    icon: 'shield'
  },
  {
    title: 'Alerts & digests',
    href: '/features/alerts-and-reports',
    description: 'A message by email, Slack or WhatsApp when a rule trips',
    icon: 'bell'
  },
  {
    title: 'SQL and Python',
    href: '/features/sql-and-python',
    description: 'A real SQL editor and a pandas notebook, built in',
    icon: 'code'
  }
];

export interface INavColumn {
  heading: string;
  items: INavItem[];
}

/** The More menu's three columns. */
export const MORE_MENU: INavColumn[] = [
  {
    heading: `Why ${PRODUCT_NAME}`,
    items: [
      { title: 'Use cases', href: '/solutions', description: 'What teams build with it', icon: 'lightbulb' },
      {
        title: 'For larger teams',
        href: '/enterprise',
        description: 'Roles, scopes and an audit trail',
        icon: 'building'
      },
      { title: 'Security', href: '/security', description: 'How data and access are protected', icon: 'lock' },
      {
        title: 'Integrations',
        href: '/integrations',
        description: 'Databases, files, apps and alert channels',
        icon: 'plug'
      },
      { title: 'Compare', href: '/compare', description: 'Next to Power BI, Tableau and others', icon: 'scale' }
    ]
  },
  {
    heading: 'Learn',
    items: [
      { title: 'Blog', href: '/blog', description: 'How-tos in plain English', icon: 'file-text' },
      { title: 'Videos', href: '/videos', description: 'Short walk-throughs', icon: 'play' },
      { title: 'Guides', href: '/resources', description: 'Where to start with each feature', icon: 'book' },
      { title: 'Changelog', href: '/changelog', description: 'What shipped, release by release', icon: 'history' },
      { title: 'System status', href: '/status', description: 'Is everything up right now?', icon: 'activity' }
    ]
  },
  {
    heading: 'Company',
    items: [
      { title: 'About', href: '/about', description: `Who makes ${PRODUCT_NAME}`, icon: 'info' },
      { title: 'Trust center', href: '/trust', description: 'Personal data and the DPDP Act', icon: 'check-shield' },
      { title: 'Partners', href: '/partners', description: 'For consultants and agencies', icon: 'handshake' },
      { title: 'Support', href: '/support', description: 'Help on every plan, and reply times', icon: 'life-buoy' },
      { title: 'Contact', href: '/contact', description: 'Sales, support and feedback', icon: 'mail' }
    ]
  }
];

/** Which header item a path belongs to, for the marked item. */
export type NavSection = 'features' | 'examples' | 'pricing' | 'docs' | 'more' | null;

const MORE_PATHS = [
  '/solutions',
  '/enterprise',
  '/security',
  '/integrations',
  '/compare',
  '/blog',
  '/videos',
  '/resources',
  '/changelog',
  '/about',
  '/trust',
  '/partners',
  '/support',
  '/contact',
  '/status',
  '/newsletter'
];

function under(path: string, prefix: string): boolean {
  return path === prefix || path.startsWith(`${prefix}/`);
}

export function sectionOf(path: string): NavSection {
  if (under(path, '/features')) return 'features';
  if (under(path, '/examples')) return 'examples';
  if (under(path, '/pricing')) return 'pricing';
  if (under(path, '/docs')) return 'docs';
  if (MORE_PATHS.some((prefix) => under(path, prefix))) return 'more';
  return null;
}

export interface IFooterLink {
  label: string;
  href: string;
}

/** The footer's four link columns. */
export const FOOTER_COLUMNS: { heading: string; links: IFooterLink[] }[] = [
  {
    heading: 'Product',
    links: [
      { label: 'Features', href: '/features' },
      { label: 'Live boards', href: '/examples' },
      { label: 'Integrations', href: '/integrations' },
      { label: 'Pricing', href: '/pricing' },
      { label: 'Use cases', href: '/solutions' },
      { label: 'For larger teams', href: '/enterprise' },
      { label: 'Security', href: '/security' }
    ]
  },
  {
    heading: 'Compare',
    links: [
      { label: 'Power BI', href: '/compare/power-bi' },
      { label: 'Tableau', href: '/compare/tableau' },
      { label: 'Metabase', href: '/compare/metabase' },
      { label: 'Apache Superset', href: '/compare/superset' },
      { label: 'Looker Studio', href: '/compare/looker-studio' },
      { label: 'Zoho Analytics', href: '/compare/zoho-analytics' }
    ]
  },
  {
    heading: 'Learn',
    links: [
      { label: 'Docs', href: '/docs' },
      { label: 'Quickstart', href: '/docs/quickstart' },
      { label: 'Blog', href: '/blog' },
      { label: 'Videos', href: '/videos' },
      { label: 'Guides', href: '/resources' },
      { label: 'Changelog', href: '/changelog' },
      { label: 'System status', href: '/status' }
    ]
  },
  {
    heading: 'Company',
    links: [
      { label: 'About', href: '/about' },
      { label: 'Trust center', href: '/trust' },
      { label: 'Partners', href: '/partners' },
      { label: 'Support', href: '/support' },
      { label: 'Contact', href: '/contact' }
    ]
  }
];

export const LEGAL_LINKS: IFooterLink[] = [
  { label: 'Privacy', href: '/privacy' },
  { label: 'Terms', href: '/terms' },
  { label: 'Cookies', href: '/cookie-policy' },
  { label: 'DPA', href: '/dpa' }
];
