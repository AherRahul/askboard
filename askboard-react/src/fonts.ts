/**
 * The theme's three fonts, served from our own build (plan 12, 4.12: no third-party requests, the website's
 * cookie policy says so): Bricolage Grotesque for headings and big numbers (the app's `font-display` and the
 * website's `font-brand`), Inter for text, JetBrains Mono for SQL and ids. Bricolage loads with its optical-size
 * axis (opsz.css): the plain weight file is cut for display sizes only and squeezes a 13px heading, while this one
 * lets the browser open small headings up and keep big ones tight (index.css pins the website's display cut).
 * Each weight's files are split by script, so a page only downloads the ones its text needs. The website's one
 * extra face (Instrument Serif) loads from src/site/site-fonts.ts.
 *
 * All three are under the SIL Open Font License 1.1.
 */
import '@fontsource-variable/bricolage-grotesque/opsz.css';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/jetbrains-mono/400.css';
import '@fontsource/jetbrains-mono/500.css';
import '@fontsource/jetbrains-mono/600.css';
