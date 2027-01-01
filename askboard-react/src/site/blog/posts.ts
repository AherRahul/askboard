/**
 * The blog's posts (plan 12, 3.23): every `*.md` file in this folder, read at build time with Vite's glob
 * import, front matter parsed by content/front-matter.ts. A post shows only when `published: true`; the
 * newest comes first. The build script (scripts/site-files.mjs) reads the same files for rss.xml, the sitemap
 * and llms-full.txt.
 *
 * Front matter: title, description, tags (["AI", "Data quality"]), date and updated (YYYY-MM-DD), published.
 */
import { parseFrontMatter, readMinutes } from '../content/front-matter';

export interface IPost {
  slug: string;
  title: string;
  description: string;
  tags: string[];
  /** YYYY-MM-DD */
  date: string;
  updated: string;
  published: boolean;
  body: string;
  readMinutes: number;
}

const FILES = import.meta.glob('./*.md', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

function toPost(path: string, source: string): IPost {
  const { data, body } = parseFrontMatter(source);
  const date = String(data.date ?? '');
  return {
    slug: path.replace(/^\.\//, '').replace(/\.md$/, ''),
    title: String(data.title ?? ''),
    description: String(data.description ?? ''),
    tags: Array.isArray(data.tags) ? data.tags.map(String) : [],
    date,
    updated: String(data.updated ?? date),
    published: data.published === true,
    body,
    readMinutes: readMinutes(body)
  };
}

/** Published posts, newest first. */
export const POSTS: IPost[] = Object.entries(FILES)
  .map(([path, source]) => toPost(path, source))
  .filter((post) => post.published)
  .sort((a, b) => b.date.localeCompare(a.date) || a.title.localeCompare(b.title));

export function postBySlug(slug: string | undefined): IPost | undefined {
  return POSTS.find((post) => post.slug === slug);
}

/** "December 15, 2026", read as a calendar date with no time zone shift. */
export function postDate(date: string): string {
  const [year, month, day] = date.split('-').map(Number);
  if (!year || !month || !day) return date;
  return new Intl.DateTimeFormat('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' }).format(
    new Date(Date.UTC(year, month - 1, day))
  );
}
