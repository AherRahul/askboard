/**
 * Each site page's head (plan 12, 3.0): the tab title "<Page> - Askboard", the meta description, the
 * canonical address, and on some pages extras: `noindex` (the Not found page, 3.33: a client-routed app can't
 * send a real 404), the blog's RSS link (3.23) and the Home page's JSON-LD (3.12).
 *
 * Tags this hook adds are removed again when the page goes, and the title and description it changed are put
 * back, so the app's own pages (on other hosts) never inherit a site page's head.
 */
import { useEffect } from 'react';
import { PRODUCT_NAME } from '../shared/brand';
import { siteHref } from './content/site-config';

export interface IPageHead {
  /** The page's name; the Home page passes the product name alone. */
  title: string;
  description: string;
  /** The page's path, for the canonical link. */
  path: string;
  noindex?: boolean;
  /** The blog's feed, linked as an RSS alternate. */
  rss?: string;
  /** Structured data, written as one application/ld+json script. */
  jsonLd?: Record<string, unknown>;
}

/** "Pricing - Askboard"; the product name alone stays as it is. */
export function pageTitle(title: string): string {
  return title === PRODUCT_NAME ? PRODUCT_NAME : `${title} - ${PRODUCT_NAME}`;
}

function ensureMeta(name: string): { element: HTMLMetaElement; created: boolean } {
  const found = document.head.querySelector<HTMLMetaElement>(`meta[name="${name}"]`);
  if (found) return { element: found, created: false };
  const element = document.createElement('meta');
  element.name = name;
  document.head.appendChild(element);
  return { element, created: true };
}

export function usePageMeta(head: IPageHead): void {
  const { title, description, path, noindex = false, rss, jsonLd } = head;
  const jsonText = jsonLd ? JSON.stringify(jsonLd) : null;

  useEffect(() => {
    const added: Element[] = [];
    const previousTitle = document.title;
    document.title = pageTitle(title);

    const meta = ensureMeta('description');
    const previousDescription = meta.element.content;
    meta.element.content = description;
    if (meta.created) added.push(meta.element);

    const canonical = document.createElement('link');
    canonical.rel = 'canonical';
    canonical.href = siteHref(path);
    canonical.dataset.site = 'meta';
    document.head.querySelectorAll('link[rel="canonical"]').forEach((node) => node.remove());
    document.head.appendChild(canonical);
    added.push(canonical);

    if (noindex) {
      const robots = document.createElement('meta');
      robots.name = 'robots';
      robots.content = 'noindex';
      document.head.appendChild(robots);
      added.push(robots);
    }
    if (rss) {
      const feed = document.createElement('link');
      feed.rel = 'alternate';
      feed.type = 'application/rss+xml';
      feed.title = `${PRODUCT_NAME} blog`;
      feed.href = rss;
      document.head.appendChild(feed);
      added.push(feed);
    }
    if (jsonText) {
      const script = document.createElement('script');
      script.type = 'application/ld+json';
      script.textContent = jsonText;
      document.head.appendChild(script);
      added.push(script);
    }

    return () => {
      added.forEach((node) => node.remove());
      document.title = previousTitle;
      if (!meta.created) meta.element.content = previousDescription;
    };
  }, [title, description, path, noindex, rss, jsonText]);
}
