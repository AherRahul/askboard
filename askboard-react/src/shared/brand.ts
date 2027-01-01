/**
 * Who we are, in one place (plan 00, 7.2 step 3). Screens read these instead of writing the product
 * name, domain or support address themselves, so no other product's name can reach the UI.
 */

// ── Product ─────────────────────────────────────────────────────────────────────────────────────

export const PRODUCT_NAME = 'Askboard';

/** Who makes it. Shown only in the footers, never in the logo or the tab titles. */
export const PRODUCT_BYLINE = 'by AlgoInsight';

/** "Askboard by AlgoInsight": the name with its byline, for the footers' copyright line. */
export const PRODUCT_FULL_NAME = `${PRODUCT_NAME} ${PRODUCT_BYLINE}`;

/** The address people write to; the server sends the same one in its emails. */
export const SUPPORT_EMAIL: string = import.meta.env.VITE_SUPPORT_EMAIL || 'support@algoinsight.io';

/** Where "Contact sales" writes to (the locked screen, the website); the support address until one is set. */
export const SALES_EMAIL: string = import.meta.env.VITE_SALES_EMAIL || SUPPORT_EMAIL;

/** The logo in public/brand: a vector icon with its own rounded tile (the favicon uses it too). */
export const LOGO_SRC = '/brand/askboard-icon.svg';

// ── Hosts ───────────────────────────────────────────────────────────────────────────────────────
// Development: the website on localhost, sign-up and sign-in on app.localhost, each workspace on
// <slug>.localhost, all on the Vite port.

/** The host that serves sign-up, root sign-in and Find your workspaces. */
export const ROOT_HOST: string = import.meta.env.VITE_ROOT_HOST || 'app.localhost';

/** Workspace addresses are <slug>.<this>. */
export const WORKSPACE_HOST_SUFFIX: string = import.meta.env.VITE_WORKSPACE_HOST_SUFFIX || 'localhost';

/** The marketing website (phase 12 builds it out; today it is the landing page). */
export const SITE_HOST: string = import.meta.env.VITE_SITE_HOST || 'localhost';
