/**
 * Every site page (plan 12, 7.4 "Site"): rendered through the site's own routes, each one has exactly one H1, a
 * tab title "<Page> - Askboard", a meta description and a canonical link; the skip link and the one <main> are
 * on every page; no page uses the banned wording or product name below; and no page text holds an em or en
 * dash.
 *
 * The site's API calls are replaced: the plans fail (the pricing page must fall back), the status check answers
 * "up", and the newsletter links succeed.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { ReactElement } from 'react';
import { MemoryRouter, useRoutes } from 'react-router-dom';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { PRODUCT_NAME } from '../shared/brand';
import { POSTS } from './blog/posts';
import { COMPARE_TOOLS } from './content/compare';
import { EXAMPLES } from './content/examples';
import { FEATURES } from './content/features';
import { PAGES } from './content/pages';
import { siteHref } from './content/site-config';
import { SITE_PAGE_ROUTES } from './site-routes';

vi.mock('./site-api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('./site-api')>();
  return {
    ...actual,
    fetchPublicPlans: vi.fn(() => Promise.reject(new Error('offline'))),
    checkStatus: vi.fn(() => Promise.resolve({ state: 'up', checkedAt: new Date(), ms: 42 })),
    confirmNewsletter: vi.fn(() => Promise.resolve({ status: 'confirmed' })),
    unsubscribeNewsletter: vi.fn(() => Promise.resolve({ status: 'unsubscribed' })),
    subscribeNewsletter: vi.fn(() => Promise.resolve({ status: 'pending' }))
  };
});

// The first visit compiles the layout and the home page; do that once, before any test's clock starts.
beforeAll(async () => {
  await Promise.all([import('./layout/site-layout'), import('./pages/home-page')]);
}, 60_000);

beforeAll(() => {
  // jsdom has no layout: the page-change scroll and the reduced-motion query get harmless stand-ins
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  Element.prototype.scrollIntoView = vi.fn();
  window.matchMedia ??= ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn()
  })) as unknown as typeof window.matchMedia;
});

/** The site's route tree (a plain router: under Vitest the data router's RouterProvider resolves a second copy of
 * react-router, and the pages need nothing from a data router). */
function SiteRoutes(): ReactElement | null {
  return useRoutes(SITE_PAGE_ROUTES);
}

/** The site as the marketing host mounts it, on one address. */
async function renderSite(path: string): Promise<void> {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <SiteRoutes />
      </MemoryRouter>
    </QueryClientProvider>
  );
  // pages are lazy chunks: wait for the page's heading, then for the head tags its effect writes
  await screen.findAllByRole('heading', { level: 1 }, { timeout: 20_000 });
  await waitFor(() => expect(document.head.querySelector('link[rel="canonical"]')).not.toBeNull());
}

/**
 * A banned product name (with or without the space, any case) and banned wording: neither may show on any
 * page. Written in pieces so this file doesn't trip the guard.
 */
const OTHER_PRODUCT = new RegExp(`data${'\\s*viz'}\\s*ai\\b`, 'i');
const REPLICA_WORDING = /study replica|study (build|project)|learning project|not affiliated with or endorsed/i;

/** Fixed pages: [path, the title and description their content entry gives]. */
const FIXED = Object.values(PAGES).map((page) => [page.path, page] as const);

/** Pages made from a template, plus the pages that aren't in the content list. */
const OTHERS: string[] = [
  ...FEATURES.map((feature) => `/features/${feature.slug}`),
  ...EXAMPLES.map((example) => `/examples/${example.slug}`),
  ...COMPARE_TOOLS.map((tool) => `/compare/${tool.slug}`),
  ...POSTS.map((post) => `/blog/${post.slug}`),
  '/docs',
  '/docs/quickstart',
  '/newsletter/confirm#token=abc',
  '/newsletter/unsubscribe#token=abc',
  '/no-such-page',
  '/features/no-such-feature'
];

/** The checks every page shares. */
function checkFrame(path: string): void {
  expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
  expect(document.title === PRODUCT_NAME || document.title.endsWith(` - ${PRODUCT_NAME}`)).toBe(true);
  const description = document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content ?? '';
  expect(description.length).toBeGreaterThan(20);
  const canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  expect(canonical?.getAttribute('href')).toBe(siteHref(path.split('#')[0]));

  // the frame: a skip link to the one <main>
  expect(screen.getByRole('link', { name: 'Skip to main content' })).toHaveAttribute('href', '#main');
  expect(document.querySelectorAll('main')).toHaveLength(1);

  // no banned wording or product name, and hyphens instead of dashes
  const text = document.body.textContent ?? '';
  expect(text).not.toMatch(OTHER_PRODUCT);
  expect(text).not.toMatch(REPLICA_WORDING);
  expect(text).not.toMatch(/[\u2013\u2014]/);
}

describe('site pages', () => {
  it.each(FIXED)(
    '%s has its title, description and one H1',
    async (path, page) => {
      await renderSite(path);
      checkFrame(path);
      expect(document.title).toBe(page.title === PRODUCT_NAME ? PRODUCT_NAME : `${page.title} - ${PRODUCT_NAME}`);
      expect(document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content).toBe(page.description);
    },
    30_000
  );

  it.each(OTHERS)(
    '%s has a title, a description and one H1',
    async (path) => {
      await renderSite(path);
      checkFrame(path);
    },
    30_000
  );

  it('shows the Not found page, marked noindex, for an unknown address', async () => {
    await renderSite('/no-such-page');
    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute('content')).toBe('noindex');
  }, 30_000);

  it('falls back to the built-in trial when the plans can not be loaded', async () => {
    await renderSite('/pricing');
    expect(await screen.findByText('Every feature switched on')).toBeInTheDocument();
  }, 30_000);

  it('keeps the trademark note on the compare pages', async () => {
    await renderSite('/compare/tableau');
    expect(await screen.findByText(/is not affiliated with Salesforce/)).toBeInTheDocument();
  }, 30_000);
});
