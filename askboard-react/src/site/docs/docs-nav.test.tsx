/**
 * Docs navigation (plan 12, 7.4 "Docs"): every page reachable from the sidebar and opening on its own page,
 * Previous / Next in sidebar order, and the docs "Page not found".
 *
 * The article bodies don't matter here, so the Markdown renderer is a stub: rendering 39 full pages would make
 * this file slow for nothing (docs.test.tsx renders every body once, for the anchors).
 */
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import DocsApp from './docs-app';
import { DOC_NAV, DOC_PAGES, neighbours } from './docs-content';

vi.mock('../markdown/markdown', () => ({ Markdown: () => null, default: () => null }));

/** The docs mounted the way the site mounts them: at /docs/*. */
function renderDocs(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/docs/*" element={<DocsApp />} />
      </Routes>
    </MemoryRouter>
  );
}

describe('docs navigation', () => {
  it('reaches every page from the sidebar', () => {
    renderDocs('/docs');
    const nav = screen.getAllByRole('navigation', { name: 'Docs' })[0];
    const hrefs = within(nav)
      .getAllByRole('link')
      .map((link) => link.getAttribute('href'));
    for (const page of DOC_PAGES) expect(hrefs, page.slug).toContain(`/docs/${page.slug}`);
    expect(hrefs).toContain('/docs');
  });

  // plain selectors here: role queries over 39 pages are slow in jsdom
  it('opens each sidebar link on its page, with one H1 and the page current in the sidebar', () => {
    for (const page of DOC_PAGES) {
      const { container, unmount } = renderDocs(`/docs/${page.slug}`);
      expect([...container.querySelectorAll('h1')].map((heading) => heading.textContent)).toEqual([page.title]);
      const current = container.querySelectorAll('nav[aria-label="Docs"] a[aria-current="page"]');
      expect([...current].map((link) => link.getAttribute('href'))).toEqual([`/docs/${page.slug}`]);
      unmount();
    }
  }, 30_000);

  it('links Previous and Next in sidebar order', () => {
    const order = DOC_NAV.flatMap((group) => group.pages.map((page) => page.slug));
    expect(DOC_PAGES.map((page) => page.slug)).toEqual(order);
    order.forEach((slug, index) => {
      const { previous, next } = neighbours(slug);
      expect(previous?.slug, `${slug} previous`).toBe(order[index - 1]);
      expect(next?.slug, `${slug} next`).toBe(order[index + 1]);
    });

    // and the article shows them as links
    renderDocs(`/docs/${order[1]}`);
    const pager = screen.getByRole('navigation', { name: 'Previous and next guides' });
    const links = within(pager).getAllByRole('link');
    expect(links.map((link) => link.getAttribute('href'))).toEqual([`/docs/${order[0]}`, `/docs/${order[2]}`]);
    expect(links[0]).toHaveTextContent(`Previous${DOC_PAGES[0].title}`);
  });

  it('shows a docs "Page not found" for an unknown slug', () => {
    renderDocs('/docs/no-such-page');
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Page not found');
  });
});
