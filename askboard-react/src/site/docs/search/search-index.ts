/**
 * The docs search index (plan 12, 3.32). One search entry per section of a page (the text before its first
 * heading, then each ##, ### and #### section), so a hit can open the page at the right heading.
 *
 * Fields: the page's title and sidebar label (boosted 3), the section's heading (boosted 2) and its text (code
 * blocks left out). Search is by prefix and with fuzzy matching of 0.2, every word required; if that finds
 * nothing, any word will do.
 *
 * This file pulls in MiniSearch, so only the search dialog imports it, and the dialog is its own chunk that loads
 * the first time search opens (docs-layout.tsx). The pages themselves are already in the docs chunk.
 */
import MiniSearch, { SearchResult } from 'minisearch';
import { extractHeadings, forEachLine, inlineText } from '../../markdown/headings';
import { parseCards } from '../../markdown/parse-blocks';
import { DOC_PAGES, IDocPage } from '../docs-content';

export interface ISearchEntry {
  /** "<slug>#<heading id>", or "<slug>#" for the text before the first heading. */
  id: string;
  slug: string;
  pageTitle: string;
  navTitle: string;
  /** The section's heading; the page's title for its opening text. */
  heading: string;
  /** The heading's anchor; empty for the opening text. */
  headingId: string;
  text: string;
}

/** Fenced blocks whose words are prose (and so are searched); every other fence is code and is skipped. */
const PROSE_FENCES = new Set(['steps', 'cards', 'video']);

/** One line of Markdown as plain words: no quote marks, callout markers, list bullets or table pipes. */
function plainLine(line: string): string {
  const text = line
    .replace(/^\s*>\s?/, '')
    .replace(/^\s*\[!(TIP|NOTE|WARNING)\]\s*/i, '')
    .replace(/^\s*(?:[-*+]|\d+\.)\s+/, '')
    .replace(/^\s*\|?[\s:|-]+\|[\s:|-]*$/, '')
    .replace(/\|/g, ' ');
  return inlineText(text);
}

/** Splits a page into its sections, with the same heading ids the article shows. */
export function pageSections(page: IDocPage): ISearchEntry[] {
  const headings = extractHeadings(page.body);
  const sections: ISearchEntry[] = [];
  const start = (heading: string, headingId: string): void => {
    sections.push({
      id: `${page.slug}#${headingId}`,
      slug: page.slug,
      pageTitle: page.title,
      navTitle: page.navTitle,
      heading,
      headingId,
      text: ''
    });
  };
  start(page.title, '');
  let next = 0;
  const add = (words: string): void => {
    if (words) sections[sections.length - 1].text += `${words} `;
  };

  forEachLine(page.body, (line, inFence, info) => {
    if (inFence) {
      // the fence lines themselves, and code, aren't words to search
      if (!PROSE_FENCES.has(info) || /^ {0,3}(`{3,}|~{3,})/.test(line)) return;
      if (info === 'cards') {
        for (const card of parseCards(line)) add(`${card.title} ${card.description}`);
        return;
      }
      if (info === 'video') {
        add(line.replace(/^\s*\w+\s*:\s*/, ''));
        return;
      }
      add(plainLine(line.replace(/^##[ \t]+/, '')));
      return;
    }
    // the same headings, in the same order, as extractHeadings found
    if (/^ {0,3}#{1,4}[ \t]+/.test(line) && next < headings.length) {
      const heading = headings[next++];
      start(heading.text, heading.id);
      return;
    }
    add(plainLine(line));
  });

  return sections.map((section) => ({ ...section, text: section.text.replace(/\s+/g, ' ').trim() }));
}

export type DocsSearch = MiniSearch<ISearchEntry>;

/** Builds the index over every docs page (a few milliseconds for the whole docs). */
export function buildSearchIndex(pages: IDocPage[] = DOC_PAGES): DocsSearch {
  const search = new MiniSearch<ISearchEntry>({
    fields: ['pageTitle', 'navTitle', 'heading', 'text'],
    storeFields: ['slug', 'pageTitle', 'heading', 'headingId', 'text'],
    searchOptions: { boost: { pageTitle: 3, navTitle: 3, heading: 2 }, prefix: true, fuzzy: 0.2 }
  });
  search.addAll(pages.flatMap(pageSections));
  return search;
}

export interface IHit {
  id: string;
  slug: string;
  pageTitle: string;
  heading: string;
  headingId: string;
  text: string;
  /** The words of the entry that matched, for highlighting. */
  terms: string[];
}

/** Up to `limit` best sections for a query: every word required, or any word if that finds nothing. */
export function searchDocs(search: DocsSearch, query: string, limit = 8): IHit[] {
  const q = query.trim();
  if (!q) return [];
  let results: SearchResult[] = search.search(q, { combineWith: 'AND' });
  if (results.length === 0) results = search.search(q, { combineWith: 'OR' });
  return results.slice(0, limit).map((result) => ({
    id: String(result.id),
    slug: result.slug as string,
    pageTitle: result.pageTitle as string,
    heading: result.heading as string,
    headingId: result.headingId as string,
    text: result.text as string,
    terms: result.terms
  }));
}

/** Hits grouped by page, pages in the order of their best hit (3.32 "grouped by page"). */
export function groupHits(hits: IHit[]): { slug: string; pageTitle: string; hits: IHit[] }[] {
  const groups: { slug: string; pageTitle: string; hits: IHit[] }[] = [];
  for (const hit of hits) {
    const group = groups.find((item) => item.slug === hit.slug);
    if (group) group.hits.push(hit);
    else groups.push({ slug: hit.slug, pageTitle: hit.pageTitle, hits: [hit] });
  }
  return groups;
}

/**
 * A short piece of the section's text around the first matching word, split into plain and matched parts so the
 * dialog can mark the matches.
 */
export function snippet(text: string, terms: string[], width = 140): { text: string; match: boolean }[] {
  if (!text) return [];
  const lower = text.toLowerCase();
  const words = terms.map((term) => term.toLowerCase()).filter(Boolean);
  const positions = words.map((word) => lower.indexOf(word)).filter((index) => index >= 0);
  const first = positions.length > 0 ? Math.min(...positions) : -1;
  // start a third of the width before the first match, at a word boundary
  let start = first <= 0 ? 0 : Math.max(0, first - Math.floor(width / 3));
  if (start > 0) {
    const space = text.indexOf(' ', start);
    if (space !== -1 && space < first) start = space + 1;
  }
  let piece = text.slice(start, start + width);
  if (start + width < text.length) piece = piece.replace(/\s+\S*$/, '');
  const prefix = start > 0 ? '...' : '';
  const suffix = start + piece.length < text.length ? '...' : '';
  const whole = prefix + piece + suffix;
  if (words.length === 0) return [{ text: whole, match: false }];

  // split on any of the matched words, keeping them
  const pattern = new RegExp(`(${words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi');
  return whole
    .split(pattern)
    .filter((part) => part !== '')
    .map((part) => ({ text: part, match: words.includes(part.toLowerCase()) }));
}
