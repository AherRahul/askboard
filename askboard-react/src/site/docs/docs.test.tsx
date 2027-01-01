/**
 * The docs (plan 12, 7.4 "Docs"): every page has its front matter and the sidebar of 3.30 is built from it,
 * anchors are unique per page (and the same ones the "On this page" list and search use), search finds
 * "row rules" on the row and column security page, and every link inside the docs lands on a page and a heading
 * that exist. Navigation (sidebar reach, Previous / Next) is in docs-nav.test.tsx.
 */
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { extractHeadings } from '../markdown/headings';
import { Markdown } from '../markdown/markdown';
import { DOC_GROUPS, DOC_NAV, DOC_PAGES, getDocPage, REQUIRED_KEYS } from './docs-content';
import { AI_CARDS, DOCS_HOME, HELP_BAND, POPULAR_TASKS, RUN_WORKSPACE, STOPS } from './docs-home-content';
import { buildSearchIndex, pageSections, searchDocs } from './search/search-index';

/** The sidebar of 3.30: groups in order, each with its links (the pages' navTitles) in order. */
const SIDEBAR_3_30: [string, string[]][] = [
  ['Start here', ['Quickstart', 'How it fits together', 'A tour of the workspace']],
  ['Bring in data', ['Connect a database', 'Upload a file', 'Google Sheets, Excel and Tally']],
  [
    'Query and model',
    [
      'SQL editor',
      'Python editor',
      'Query library and Run history',
      'Create a dataset',
      'Metrics, columns and settings'
    ]
  ],
  ['Charts and boards', ['Charts', 'Chart types', 'Boards', 'Sharing and embedding']],
  ['Ask AI', ['Set up Ask AI', 'Ask questions', 'Example questions and answers', 'Data glossary and verified answers']],
  [
    'AI connectors (MCP)',
    [
      'Overview',
      'Turn on and set the policy',
      'Connect a client',
      'API keys and connections',
      'Tools and prompts reference',
      'Approvals, undo and the AI log'
    ]
  ],
  ['Alerts and automation', ['Alerts & digests', 'Automations']],
  ['People and access', ['Members and roles', 'Access rules', 'Audit trail']],
  [
    'Workspace settings',
    [
      'General and regional',
      'Currencies and exchange rates',
      'Governance and guardrails',
      'Security and access',
      'Integrations',
      'Workspace features',
      'Appearance and branding',
      'Danger zone and keys'
    ]
  ],
  ['Your account', ['Profile and two-step sign-in']],
  ['Help', ['Troubleshooting']]
];

/** Every "/docs/..." link target in a page's Markdown (links and link cards). */
function docsLinks(markdown: string): string[] {
  return [...markdown.matchAll(/\]\((\/docs[^)\s]*)\)/g)].map((match) => match[1]);
}

/** The reason a docs address doesn't land on a page (and heading) that exists, or null when it does. */
function checkDocsHref(href: string): string | null {
  const [path, anchor] = href.split('#');
  if (path === '/docs' || path === '/docs/') return anchor ? `${href}: the docs home has no anchors` : null;
  const page = getDocPage(path.replace(/^\/docs\//, '').replace(/\/$/, ''));
  if (!page) return `${href}: no such page`;
  if (anchor && !extractHeadings(page.body).some((heading) => heading.id === anchor)) {
    return `${href}: no heading with that id`;
  }
  return null;
}

describe('docs front matter', () => {
  it('every page has every required key, a known group and a date', () => {
    expect(DOC_PAGES.length).toBeGreaterThan(0);
    for (const page of DOC_PAGES) {
      for (const key of REQUIRED_KEYS) {
        expect(String(page.frontMatter[key] ?? '').trim(), `${page.slug}: ${key}`).not.toBe('');
      }
      expect(typeof page.frontMatter.order, `${page.slug}: order is a number`).toBe('number');
      expect(page.updated, `${page.slug}: updated`).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(DOC_GROUPS as readonly string[], `${page.slug}: group`).toContain(page.group);
    }
  });

  it('has the quickstart, and no two pages share a place in a group', () => {
    expect(getDocPage('quickstart')).toBeDefined();
    const places = DOC_PAGES.map((page) => `${page.group}/${page.order}`);
    expect(new Set(places).size).toBe(places.length);
  });

  it('builds the sidebar of 3.30: the groups and labels, in order', () => {
    expect(DOC_NAV.map((group) => [group.label, group.pages.map((page) => page.navTitle)])).toEqual(SIDEBAR_3_30);
  });
});

describe('docs anchors', () => {
  it('gives every heading a unique id, the same ones "On this page" and search use', () => {
    for (const page of DOC_PAGES) {
      const { container, unmount } = render(<Markdown source={page.body} />);
      const rendered = [...container.querySelectorAll('h1, h2, h3, h4')].map((heading) => heading.id);
      expect(new Set(rendered).size, `${page.slug}: duplicate anchors`).toBe(rendered.length);
      expect(rendered.every(Boolean), `${page.slug}: a heading without an id`).toBe(true);
      expect(rendered, `${page.slug}: rendered ids vs extracted`).toEqual(
        extractHeadings(page.body).map((heading) => heading.id)
      );
      // the search sections follow the same headings
      expect(
        pageSections(page)
          .slice(1)
          .map((section) => section.headingId)
      ).toEqual(rendered);
      unmount();
    }
  }, 60_000);

  it('numbers repeated headings "-2", "-3"', () => {
    const { container } = render(<Markdown source={'## Set up\n\ntext\n\n## Set up\n\n### Set up'} />);
    expect([...container.querySelectorAll('h2, h3')].map((heading) => heading.id)).toEqual([
      'set-up',
      'set-up-2',
      'set-up-3'
    ]);
  });

  it('lands every docs link (in the pages and on the docs home) on a page and heading that exist', () => {
    const problems: string[] = [];
    for (const page of DOC_PAGES) {
      for (const href of docsLinks(page.body)) {
        const problem = checkDocsHref(href);
        if (problem) problems.push(`${page.slug} -> ${problem}`);
      }
    }
    const home = [
      DOCS_HOME.startHref,
      DOCS_HOME.conceptsHref,
      HELP_BAND.glossaryHref,
      HELP_BAND.troubleshootingHref,
      ...POPULAR_TASKS.map((task) => task.href),
      ...AI_CARDS.map((card) => card.href),
      ...RUN_WORKSPACE.map((row) => row.href),
      ...STOPS.flatMap((stop) => stop.guides.map((slug) => `/docs/${slug}`))
    ];
    for (const href of home) {
      const problem = checkDocsHref(href);
      if (problem) problems.push(`docs home -> ${problem}`);
    }
    expect(problems).toEqual([]);
  });
});

describe('docs search', () => {
  const index = buildSearchIndex();

  it('finds "row rules" on the access rules page', () => {
    const hits = searchDocs(index, 'row rules');
    expect(hits.length).toBeGreaterThan(0);
    expect(hits[0].slug).toBe('row-and-column-security');
  });

  it('finds pages by title and opens a hit at a heading that exists', () => {
    expect(searchDocs(index, 'quickstart')[0].slug).toBe('quickstart');
    const [hit] = searchDocs(index, 'automations');
    expect(hit.slug).toBe('workflows');
    if (hit.headingId) {
      expect(extractHeadings(getDocPage(hit.slug)!.body).map((heading) => heading.id)).toContain(hit.headingId);
    }
  });

  it('returns at most 8 results, and none for nonsense', () => {
    expect(searchDocs(index, 'data').length).toBeLessThanOrEqual(8);
    expect(searchDocs(index, 'zzqxv')).toEqual([]);
  });
});
