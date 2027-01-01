/**
 * The public website's routes (plan 12, 3.0 and 7.3 step 1), mounted by src/router.tsx on the marketing host.
 *
 * Every page is its own chunk (React.lazy), and so is the layout, so the site loads none of the app's heavy parts
 * (ECharts, Monaco, Plotly) and the app's hosts load none of the site. The docs area is one more chunk with its
 * own nested routes (src/site/docs/docs-app.tsx). Unknown paths get the site's Not found page (3.33), not a
 * redirect.
 */
import { lazy } from 'react';
import { RouteObject } from 'react-router-dom';
import { SiteShell } from './layout/site-shell';

const HomePage = lazy(() => import('./pages/home-page'));
const SolutionsPage = lazy(() => import('./pages/solutions-page'));
const PricingPage = lazy(() => import('./pages/pricing-page'));
const FeaturesPage = lazy(() => import('./pages/features-page'));
const FeaturePage = lazy(() => import('./pages/feature-page'));
const ExamplesPage = lazy(() => import('./pages/examples-page'));
const ExamplePage = lazy(() => import('./pages/example-page'));
const ComparePage = lazy(() => import('./pages/compare-page'));
const CompareToolPage = lazy(() => import('./pages/compare-tool-page'));
const EnterprisePage = lazy(() => import('./pages/enterprise-page'));
const SecurityPage = lazy(() => import('./pages/security-page'));
const BlogPage = lazy(() => import('./pages/blog-page'));
const BlogPostPage = lazy(() => import('./pages/blog-post-page'));
const VideosPage = lazy(() => import('./pages/videos-page'));
const VideoPage = lazy(() => import('./pages/video-page'));
const ResourcesPage = lazy(() => import('./pages/resources-page'));
const AboutPage = lazy(() => import('./pages/about-page'));
const ContactPage = lazy(() => import('./pages/contact-page'));
const StatusPage = lazy(() => import('./pages/status-page'));
const LegalPage = lazy(() => import('./pages/legal-page'));
const NewsletterPage = lazy(() => import('./pages/newsletter-page'));
const IntegrationsPage = lazy(() => import('./pages/integrations-page'));
const IntegrationPage = lazy(() => import('./pages/integration-page'));
const ChangelogPage = lazy(() => import('./pages/changelog-page'));
const SupportPage = lazy(() => import('./pages/support-page'));
const PartnersPage = lazy(() => import('./pages/partners-page'));
const TrustPage = lazy(() => import('./pages/trust-page'));
const SecurityPackPage = lazy(() => import('./pages/security-pack-page'));
const NotFoundPage = lazy(() => import('./pages/not-found-page'));
// development builds only: a production build leaves the gallery's chunk out
const SiteKitPage = import.meta.env.DEV ? lazy(() => import('./pages/site-kit-page')) : null;
const DocsApp = lazy(() => import('./docs/docs-app'));

const PAGES: RouteObject[] = [
  { index: true, element: <HomePage /> },
  { path: 'solutions', element: <SolutionsPage /> },
  { path: 'pricing', element: <PricingPage /> },
  { path: 'features', element: <FeaturesPage /> },
  { path: 'features/:slug', element: <FeaturePage /> },
  { path: 'examples', element: <ExamplesPage /> },
  { path: 'examples/:slug', element: <ExamplePage /> },
  { path: 'compare', element: <ComparePage /> },
  { path: 'compare/:tool', element: <CompareToolPage /> },
  { path: 'enterprise', element: <EnterprisePage /> },
  { path: 'security', element: <SecurityPage /> },
  { path: 'security/pack', element: <SecurityPackPage /> },
  { path: 'integrations', element: <IntegrationsPage /> },
  { path: 'integrations/:slug', element: <IntegrationPage /> },
  { path: 'blog', element: <BlogPage /> },
  { path: 'blog/:slug', element: <BlogPostPage /> },
  { path: 'videos', element: <VideosPage /> },
  { path: 'videos/:slug', element: <VideoPage /> },
  { path: 'resources', element: <ResourcesPage /> },
  { path: 'about', element: <AboutPage /> },
  { path: 'contact', element: <ContactPage /> },
  { path: 'changelog', element: <ChangelogPage /> },
  { path: 'support', element: <SupportPage /> },
  { path: 'partners', element: <PartnersPage /> },
  { path: 'trust', element: <TrustPage /> },
  { path: 'status', element: <StatusPage /> },
  { path: 'privacy', element: <LegalPage page="privacy" /> },
  { path: 'terms', element: <LegalPage page="terms" /> },
  { path: 'cookie-policy', element: <LegalPage page="cookie-policy" /> },
  { path: 'dpa', element: <LegalPage page="dpa" /> },
  // the links in the newsletter's emails (plan 12, 6.6); the token is in the fragment
  { path: 'newsletter/confirm', element: <NewsletterPage action="confirm" /> },
  { path: 'newsletter/unsubscribe', element: <NewsletterPage action="unsubscribe" /> },
  // the docs render their own nested routes for /docs and /docs/:slug
  { path: 'docs/*', element: <DocsApp /> },
  // the component gallery (7.3 step 3), in development builds only
  ...(SiteKitPage ? [{ path: '__site-kit', element: <SiteKitPage /> }] : []),
  { path: '*', element: <NotFoundPage /> }
];

/** The site's page routes under the one layout; router.tsx adds the public dashboard pages and redirects. */
export const SITE_PAGE_ROUTES: RouteObject[] = [{ path: '/', element: <SiteShell />, children: PAGES }];
