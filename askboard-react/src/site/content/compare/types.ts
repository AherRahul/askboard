/**
 * The shape of a compare page's content (plan 12, 3.20). Facts about the other tool are third-party claims
 * that change: each file carries the date they were listed (`checkedOn`) and the vendor's own pages
 * (`sources`). Until we re-check them ourselves, the page says so (notes.ts factsNote).
 * Our own column describes the product as it is, with the prices of prices.ts.
 */
import { ICompareRow, IFaq, ILink } from '../types';

/**
 * A worked example from the other tool's own published prices (the "What it costs" section): a team size and
 * what that team pays there, worked out from the pricing row and nothing else. The page sets our calculator to
 * the same team size beside it.
 */
export interface ICostExample {
  members: number;
  theirs: string;
}

export interface ICompareTool {
  /** The site address: /compare/<slug>. */
  slug: string;
  /** "Power BI", "Apache Superset" */
  tool: string;
  /** The vendor, as the index tile's small mono caption ("Microsoft"). */
  vendor: string;
  /** The vendor's legal name for the trademark note ("Microsoft"). */
  vendorLegal: string;
  /** The index tile's line and the tool page's verdict: who should pick us. */
  summary: string;
  /** Their pricing in one short line, for the index tile; a shortening of the pricing row, never a new fact. */
  priceLine: string;
  /** A same-team example, only where the pricing row gives a total for a named team size. */
  costExample?: ICostExample;
  intro: string;
  description: string;
  fitsTheirs: string[];
  fitsOurs: string[];
  /** The first row is the pricing row ("Pricing", or "Plans and users"): the page shows it in "What it costs". */
  rows: ICompareRow[];
  strong: string[];
  moving: string;
  faq: IFaq[];
  sources: ILink[];
  /** The vendor's trademark line, before our own note. */
  marks: string;
  /** "27 November 2026" */
  checkedOn: string;
  updated: string;
}
