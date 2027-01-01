/**
 * The website's one extra face, served from our own build like the app's fonts (src/fonts.ts): no request
 * leaves for a font CDN. Imported by the site layout and the sign-in frame, so the app's pages never download it.
 *
 * - Instrument Serif, italic only: the one accent phrase in a headline (`font-serif`, components/brand.tsx).
 *
 * Bricolage Grotesque, the headings face (`font-brand`), is shared with the app and loads from src/fonts.ts.
 * Both are under the SIL Open Font License 1.1.
 */
import '@fontsource/instrument-serif/400-italic.css';
