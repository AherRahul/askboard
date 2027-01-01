/**
 * The shapes the website's content files fill in (plan 12, 4.12: page content as typed objects, one file per
 * page). Content files are plain data: no React, no icons, no JSX. Icons are named (IconName) and drawn by
 * components/icons.tsx, so the same files can be read by the build script that writes llms.txt, the sitemap and
 * the other machine-readable files (scripts/site-files.mjs).
 *
 * Text fields may carry inline links written like Markdown, "[try a live board](/examples)": RichText draws
 * them as links, and the generated text files keep only the label.
 */

/** The line icons the site draws (lucide names). */
export type IconName =
  | 'activity'
  | 'alarm'
  | 'arrow-right-left'
  | 'bell'
  | 'book'
  | 'bot'
  | 'building'
  | 'calendar'
  | 'chart'
  | 'check-shield'
  | 'clock'
  | 'code'
  | 'database'
  | 'eye-off'
  | 'file-spreadsheet'
  | 'file-text'
  | 'filter'
  | 'globe'
  | 'handshake'
  | 'history'
  | 'info'
  | 'key'
  | 'layers'
  | 'layout-dashboard'
  | 'life-buoy'
  | 'lightbulb'
  | 'lock'
  | 'mail'
  | 'message'
  | 'network'
  | 'play'
  | 'plug'
  | 'python'
  | 'refresh'
  | 'rocket'
  | 'scale'
  | 'search'
  | 'server'
  | 'shield'
  | 'sliders'
  | 'sparkles'
  | 'table'
  | 'terminal'
  | 'user-check'
  | 'users'
  | 'warehouse'
  | 'workflow'
  | 'zap';

/** What every page tells the browser and the generated files about itself. */
export interface IPageMeta {
  /** The address on the site, starting with "/". */
  path: string;
  /** The page's own name; the tab reads "<title> - Askboard". */
  title: string;
  /** The meta description (one or two sentences). */
  description: string;
  /** The one line llms-full.txt prints after the link; the description when left out. */
  summary?: string;
  /** When the page's content last changed (YYYY-MM-DD), for the sitemap. */
  updated: string;
}

export interface ILink {
  label: string;
  /** A site path ("/pricing"), a docs path ("/docs/quickstart"), or an absolute address. */
  href: string;
}

export interface IFaq {
  question: string;
  /** One or more paragraphs; inline links allowed. */
  answer: string[];
}

export interface IIconItem {
  icon: IconName;
  title: string;
  text: string;
}

export interface ITitledText {
  title: string;
  text: string;
}

/** A three-column comparison row: the topic, the other side, and ours (the tinted column). */
export interface ICompareRow {
  topic: string;
  theirs: string;
  ours: string;
}

/** A chapter of a video: where it starts and its name. */
export interface IVideoChapter {
  /** Seconds from the start. */
  at: number;
  title: string;
}
