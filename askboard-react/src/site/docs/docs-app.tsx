/**
 * The docs area (plan 12, 3.30 to 3.32), one lazily loaded chunk that the site mounts at /docs/* inside its layout
 * (site header and footer come from there). Its own nested routes:
 *
 *   /docs          the docs home (docs-home.tsx)
 *   /docs/:slug    an article (docs-article.tsx); an unknown slug shows a docs "Page not found"
 *
 * Both sit in the docs frame (docs-layout.tsx): the sidebar of guides, the phone "Guides" drawer and search.
 * The guides are Markdown files in ./pages, bundled into this chunk (docs-content.ts).
 */
import { ReactElement } from 'react';
import { Route, Routes } from 'react-router-dom';
import DocsArticle from './docs-article';
import DocsHome from './docs-home';
import DocsLayout from './docs-layout';

/** The docs routes, relative to /docs. */
export default function DocsApp(): ReactElement {
  return (
    <Routes>
      <Route element={<DocsLayout />}>
        <Route index element={<DocsHome />} />
        <Route path=":slug" element={<DocsArticle />} />
        <Route path="*" element={<DocsArticle />} />
      </Route>
    </Routes>
  );
}
