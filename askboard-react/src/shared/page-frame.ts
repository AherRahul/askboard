/**
 * The one page frame of the public pages: the website, the docs and the sign-in pages. The header's logo and
 * buttons, and the content under them, all line up to it, so the header sits in exactly the same place on
 * every page and nothing jumps sideways when you move between them. Change the width here and nowhere else.
 *
 * Used by the site header and Container (src/site), the docs frame (src/site/docs/docs-layout.tsx) and the
 * sign-in pages' header and body (src/features/auth/auth-frame.tsx).
 */

/** The widest the frame gets: about 1200 px of content between the side paddings. */
export const FRAME_MAX_WIDTH = 'max-w-[1264px]';

/** The side padding inside the frame: narrower on phones. */
export const FRAME_PADDING = 'px-5 sm:px-8';

/** Width, centring and padding together, for a plain frame. */
export const PAGE_FRAME = `mx-auto w-full ${FRAME_MAX_WIDTH} ${FRAME_PADDING}`;

/**
 * Put on the root of a page that uses the frame. index.css then keeps the scrollbar's room reserved
 * (`scrollbar-gutter: stable`), so a page too short to scroll is centred in the same width as one that scrolls.
 */
export const STABLE_GUTTER = 'dv-stable-gutter';

/**
 * The app's list pages (Charts, Datasets, Users and the rest) keep the footer with the pager at the bottom of the
 * screen, even under a short list. LIST_PAGE goes on the page's root: the shell's <main> turns into a column when
 * a child carries it. LIST_FILL goes on every box between that root and the ListFooter (src/shared/ui/list-footer),
 * so each one grows to the screen's height, and the footer's mt-auto pushes it to the bottom.
 */
export const LIST_PAGE = 'dv-list-page flex w-full grow flex-col';

/** A box between a LIST_PAGE root and its ListFooter. */
export const LIST_FILL = 'flex grow flex-col';
