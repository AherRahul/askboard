/**
 * The website's settings (plan 12, 7.3 step 1), read from VITE_ keys with safe defaults, so a fresh checkout
 * builds the site with no .env at all. Brand-wide values (product name, support and sales addresses) stay in
 * shared/brand.ts; these are the ones only the site uses.
 */
import { SALES_EMAIL, SUPPORT_EMAIL } from '../../shared/brand';

const env = import.meta.env;

/**
 * Where the site lives, for canonical links, the sitemap and the feeds. Without a setting: the local dev
 * server's address (the generated files and the page meta then agree in development).
 */
export const SITE_ORIGIN: string = String(env.VITE_SITE_ORIGIN || 'http://localhost:5173').replace(/\/+$/, '');

/** The addresses the Contact page lists (3.27); each is also a mail link elsewhere on the site. All four are the support address until a VITE_ key gives one its own. */
export const EMAILS = {
  sales: SALES_EMAIL,
  support: SUPPORT_EMAIL,
  security: String(env.VITE_SITE_EMAIL_SECURITY || SUPPORT_EMAIL),
  privacy: String(env.VITE_SITE_EMAIL_PRIVACY || SUPPORT_EMAIL)
};

/**
 * Who runs the service, for the legal pages (who we are, the grievance officer, governing law). Fill these in
 * with the VITE_SITE_LEGAL_* keys before launch: while one is empty, the pages show "[... to be added]" in its
 * place, so a gap is visible rather than silently missing.
 */
export const LEGAL = {
  /** The registered name of the business that runs the service. */
  operator: String(env.VITE_SITE_LEGAL_NAME || 'AlgoInsight'),
  /** Its registered address in India. */
  address: String(env.VITE_SITE_LEGAL_ADDRESS || ''),
  /** The city whose courts hear disputes under the Terms. */
  city: String(env.VITE_SITE_LEGAL_CITY || ''),
  /** The named Grievance Officer the IT rules and the DPDP rules ask us to publish. */
  grievanceOfficer: String(env.VITE_SITE_LEGAL_GRIEVANCE_OFFICER || ''),
  /** Where the servers and the database run, as a place ("Mumbai, India"). */
  dataLocation: String(env.VITE_SITE_LEGAL_DATA_LOCATION || '')
};

/** Our YouTube channel; the footer's YouTube button is hidden while this is empty (3.10). */
export const YOUTUBE_URL: string = String(env.VITE_SITE_YOUTUBE_URL || '');

/** A full address on the site: siteHref('/pricing') -> "http://localhost:5173/pricing". */
export function siteHref(path: string): string {
  return `${SITE_ORIGIN}${path.startsWith('/') ? path : `/${path}`}`;
}
