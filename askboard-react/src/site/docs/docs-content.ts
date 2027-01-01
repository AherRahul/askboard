/**
 * The docs pages (plan 12, 3.31 and 4.13): every src/site/docs/pages/<slug>.md, read with its front matter.
 *
 * Navigation, Previous / Next and the docs home's lists are all made from the front matter here: pages sort by
 * their group (in the order of 3.30, below) and then by `order` inside it. A page whose group isn't in the list
 * goes at the end, under its own heading, so it is never lost (and a test fails on it).
 *
 * The Markdown is bundled with the docs chunk (the site loads it only on /docs), so pages open without a request.
 */
import { EMAILS } from '../content/site-config';
import { parseFrontMatter } from './front-matter';

/** The sidebar groups, in order. */
export const DOC_GROUPS = [
  'Start here',
  'Bring in data',
  'Query and model',
  'Charts and boards',
  'Ask AI',
  'AI connectors (MCP)',
  'Alerts and automation',
  'People and access',
  'Workspace settings',
  'Your account',
  'Help'
] as const;

/** The front matter keys every page must have (4.13); `video` is optional. */
export const REQUIRED_KEYS = ['title', 'navTitle', 'description', 'group', 'order', 'updated'] as const;

export interface IDocPage {
  slug: string;
  title: string;
  /** The sidebar's shorter label. */
  navTitle: string;
  /** The grey lead under the title, and the page's meta description. */
  description: string;
  group: string;
  order: number;
  /** "2026-12-25" */
  updated: string;
  /** The Markdown body, with {{support_email}} filled in. */
  body: string;
  /** The front matter as written, for the test that every key is there. */
  frontMatter: Record<string, string | number>;
}

export interface IDocGroup {
  label: string;
  pages: IDocPage[];
}

// every page's text, bundled at build time (?raw keeps it as a string)
const FILES = import.meta.glob('./pages/*.md', { query: '?raw', import: 'default', eager: true }) as Record<
  string,
  string
>;

/**
 * Placeholders a page may use for values that live in settings rather than in the text: {{support_email}} and
 * {{security_email}} (the addresses of site-config.ts).
 */
function fillPlaceholders(body: string): string {
  return body
    .replace(/\{\{\s*support_email\s*\}\}/g, EMAILS.support)
    .replace(/\{\{\s*security_email\s*\}\}/g, EMAILS.security);
}

function groupIndex(group: string): number {
  const index = (DOC_GROUPS as readonly string[]).indexOf(group);
  return index === -1 ? DOC_GROUPS.length : index;
}

function readPage(path: string, raw: string): IDocPage {
  const slug = path.replace(/^.*\/([^/]+)\.md$/, '$1');
  const { data, body } = parseFrontMatter(raw);
  const text = (key: string): string => (data[key] === undefined ? '' : String(data[key]));
  return {
    slug,
    title: text('title') || slug,
    navTitle: text('navTitle') || text('title') || slug,
    description: text('description'),
    group: text('group') || 'Help',
    order: Number(data.order ?? 99),
    updated: text('updated'),
    body: fillPlaceholders(body),
    frontMatter: data
  };
}

/** Every page, in reading order: by group, then by `order`, then by title. */
export const DOC_PAGES: IDocPage[] = Object.entries(FILES)
  .map(([path, raw]) => readPage(path, raw))
  .sort((a, b) => groupIndex(a.group) - groupIndex(b.group) || a.order - b.order || a.title.localeCompare(b.title));

/** The sidebar: the groups of 3.30 that have pages, then any group not in that list. */
export const DOC_NAV: IDocGroup[] = (() => {
  const groups = new Map<string, IDocPage[]>();
  for (const page of DOC_PAGES) groups.set(page.group, [...(groups.get(page.group) ?? []), page]);
  return [...groups.entries()].map(([label, pages]) => ({ label, pages }));
})();

const BY_SLUG = new Map(DOC_PAGES.map((page) => [page.slug, page]));

export function getDocPage(slug: string | undefined): IDocPage | undefined {
  return slug ? BY_SLUG.get(slug) : undefined;
}

/** The pages before and after one, in sidebar order (3.31 Previous / Next). */
export function neighbours(slug: string): { previous?: IDocPage; next?: IDocPage } {
  const index = DOC_PAGES.findIndex((page) => page.slug === slug);
  if (index === -1) return {};
  return { previous: DOC_PAGES[index - 1], next: DOC_PAGES[index + 1] };
}

/** "2026-12-25" -> "December 25, 2026" (3.31 footer), read as a calendar date, not a moment in some time zone. */
export function formatUpdated(updated: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(updated);
  if (!match) return updated;
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
}
