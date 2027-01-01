/**
 * The site's content rules and generated files (plan 12, 3.34, 4.12 and 7.4 "Site"): the identity guard passes on
 * the site and on freshly generated files, and catches what it is for; the front-matter reader, the trial's
 * checklist, the blog's posts and the machine-readable files hold what the plan asks.
 */
import { describe, expect, it } from 'vitest';
// The guard is a Node script (scripts/site-guard.mjs, typed by site-guard.d.mts); the tests run it directly.
import { runGuard, scanText } from '../../scripts/site-guard.mjs';
import { PRODUCT_NAME } from '../shared/brand';
import { POSTS } from './blog/posts';
import { llmsFullTxt, llmsTxt, robotsTxt, rssXml, securityTxt, siteFiles, sitemapEntries } from './build/generate';
import { COMPARE_TOOLS } from './content/compare';
import { EXAMPLES } from './content/examples';
import { FEATURES } from './content/features';
import { parseFrontMatter, readMinutes } from './content/front-matter';
import { INTEGRATIONS } from './content/integrations';
import { PAGES } from './content/pages';
import { TRIAL_FALLBACK, trialChecks } from './content/pricing';
import { EMAILS, siteHref } from './content/site-config';
import { PUBLISHED_VIDEOS } from './content/videos';
import { DOC_PAGES } from './docs/docs-content';

/** The name the guard keeps off the site, written in pieces so this file doesn't trip the guard itself. */
const OTHER_PRODUCT = `Data${'Viz'} AI`;

describe('site guard', () => {
  it('passes on the site, the docs and the generated files', () => {
    const { files, problems } = runGuard();
    expect(problems).toEqual([]);
    expect(files).toBeGreaterThan(50);
  });

  it('passes on files generated now', () => {
    for (const [name, text] of Object.entries(siteFiles(new Date('2026-12-25T10:00:00Z')))) {
      expect(scanText(text, `public/${name}`)).toEqual([]);
    }
  });

  it('catches dashes, and the name of the product this one was first modelled on in any file', () => {
    const text = `One \u2014 two \u2013 three. ${OTHER_PRODUCT} here.`;
    expect(scanText(text, 'src/site/pages/home-page.tsx').map((problem) => problem.rule)).toEqual([
      'dash',
      'dash',
      'studied-name'
    ]);
    expect(scanText(`${OTHER_PRODUCT}.`, 'public/llms.txt').map((problem) => problem.rule)).toEqual(['studied-name']);
  });

  it("catches a retired feature name, but not plain words or another product's own feature", () => {
    // Built from pieces, like OTHER_PRODUCT, so this file passes the guard.
    const retired = `SQL ${'Lab'}`;
    const problems = scanText(`Open ${retired} and ask Insight${' AI'}.`, 'src/site/docs/pages/sql-lab.md');
    expect(problems.map((problem) => problem.rule)).toEqual(['retired-name', 'retired-name']);
    expect(scanText('Add data context to the query history.', 'src/site/content/home.ts')).toEqual([]);
    expect(scanText(`Superset's ${retired} is its editor.`, 'src/site/content/compare/superset.ts')).toEqual([]);
  });
});

describe('front matter', () => {
  it('reads strings, lists, booleans and numbers, and returns the body', () => {
    const source = [
      '---',
      'title: "A post: with a colon"',
      "navTitle: 'Short'",
      'tags: ["AI", "Data quality"]',
      'published: true',
      'order: 3',
      'video:',
      '  src: /skipped.mp4',
      '---',
      '',
      'Body text.'
    ].join('\r\n');
    const { data, body } = parseFrontMatter(source);
    expect(data).toEqual({
      title: 'A post: with a colon',
      navTitle: 'Short',
      tags: ['AI', 'Data quality'],
      published: true,
      order: 3,
      video: null
    });
    expect(body).toBe('Body text.');
  });

  it('leaves a file without front matter as it is', () => {
    expect(parseFrontMatter('# Title')).toEqual({ data: {}, body: '# Title' });
  });

  it('counts reading time at 220 words a minute, at least one', () => {
    expect(readMinutes('word '.repeat(10))).toBe(1);
    expect(readMinutes('word '.repeat(441))).toBe(3);
  });
});

describe('pricing', () => {
  it("lists the trial's unlimited counts and every feature, as the plan reply says", () => {
    const checks = trialChecks(TRIAL_FALLBACK);
    expect(checks[0]).toBe('Unlimited members');
    expect(checks).toContain('Unlimited boards');
    expect(checks[checks.length - 1]).toBe('Every feature switched on');
  });

  it('leaves out limits that are set, and the features line when one is off', () => {
    const plan = {
      ...TRIAL_FALLBACK,
      limits: TRIAL_FALLBACK.limits.map((limit) => (limit.key === 'members' ? { ...limit, max: 5 } : limit)),
      features: TRIAL_FALLBACK.features.map((feature, index) => ({ ...feature, enabled: index > 0 }))
    };
    const checks = trialChecks(plan);
    expect(checks).not.toContain('Unlimited members');
    expect(checks).not.toContain('Every feature switched on');
  });
});

describe('blog', () => {
  it('has published posts with the front matter the pages need, newest first', () => {
    expect(POSTS.length).toBeGreaterThanOrEqual(3);
    for (const post of POSTS) {
      expect(post.title.length).toBeGreaterThan(10);
      expect(post.description.length).toBeGreaterThan(40);
      expect(post.date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(post.tags.length).toBeGreaterThan(0);
      // the page prints the title as the H1; the body starts at H2 (code fences aside)
      expect(post.body.replace(/```[\s\S]*?```/g, '')).not.toMatch(/^# /m);
    }
    const dates = POSTS.map((post) => post.date);
    expect([...dates].sort().reverse()).toEqual(dates);
  });
});

describe('generated files', () => {
  it('llms.txt: the product name, what it is in one line, pages and every docs page', () => {
    const text = llmsTxt();
    expect(text.startsWith(`# ${PRODUCT_NAME}\n\n> ${PRODUCT_NAME} is a web-based business intelligence`)).toBe(true);
    expect(text).not.toMatch(/replica|study project|learning project/i);
    expect(text).toContain('## Pages');
    expect(text).toContain('## Documentation');
    for (const page of DOC_PAGES) expect(text).toContain(siteHref(`/docs/${page.slug}`));
  });

  it('llms-full.txt: product, pricing, every example and feature, the docs groups and the FAQ', () => {
    const text = llmsFullTxt();
    for (const heading of [
      '## Product',
      '## Pricing',
      '## Pages',
      '## Documentation',
      '## Frequently asked questions'
    ]) {
      expect(text).toContain(`\n${heading}\n`);
    }
    for (const example of EXAMPLES) expect(text).toContain(siteHref(`/examples/${example.slug}`));
    for (const feature of FEATURES) expect(text).toContain(siteHref(`/features/${feature.slug}`));
    expect(text).toContain('### Start here');
    // the prices are published: the real figures, never "(placeholder)"
    expect(text).not.toContain('placeholder');
    expect(text).toContain('₹4,999 a month');
    expect(text).toContain('before 18% GST');
    // links inside FAQ answers are full addresses
    expect(text).not.toMatch(/\]\(\//);
  });

  it('sitemap.xml: every page, feature, integration, example, compare page, post and docs page, with lastmod', () => {
    const paths = sitemapEntries().map((entry) => entry.path);
    const expected = [
      ...Object.values(PAGES).map((page) => page.path),
      ...FEATURES.map((item) => `/features/${item.slug}`),
      ...INTEGRATIONS.map((item) => `/integrations/${item.slug}`),
      ...EXAMPLES.map((item) => `/examples/${item.slug}`),
      ...COMPARE_TOOLS.map((item) => `/compare/${item.slug}`),
      ...POSTS.map((item) => `/blog/${item.slug}`),
      ...PUBLISHED_VIDEOS.map((item) => `/videos/${item.slug}`),
      '/docs',
      ...DOC_PAGES.map((item) => `/docs/${item.slug}`)
    ];
    expect([...paths].sort()).toEqual([...expected].sort());
    expect(sitemapEntries().every((entry) => /^\d{4}-\d{2}-\d{2}$/.test(entry.updated))).toBe(true);
  });

  it('robots.txt, rss.xml and security.txt', () => {
    expect(robotsTxt()).toContain(`Sitemap: ${siteHref('/sitemap.xml')}`);
    expect(robotsTxt()).toContain('Disallow: /app');

    const rss = rssXml();
    expect(rss).toContain('<rss version="2.0"');
    expect(rss.match(/<item>/g)).toHaveLength(POSTS.length);

    const security = securityTxt(new Date('2026-12-25T10:00:00Z'));
    expect(security).toContain(`Contact: mailto:${EMAILS.security}`);
    expect(security).toContain('Expires: 2027-12-25T00:00:00Z');
    expect(security).toContain('Preferred-Languages: en');
    expect(security).toContain(`Policy: ${siteHref('/security')}`);
  });
});
