/**
 * The shape of a live example's content (plan 12, 3.17 and 3.18). Each example is a board the seed builds
 * on made-up data (askboard-server/app/examples) and publishes with a fixed public link token; the questions,
 * the charts named in "What it answers" and the column table follow that seed's specs.py and generate.py.
 */
export interface IExampleAnswer {
  /** The chart or charts, as the small eyebrow ("Revenue, orders, average order value, return rate"). */
  charts: string;
  /** The question they answer. */
  question: string;
}

export interface IExampleColumn {
  /** One column or a few related ones, in monospace ("order_date, order_month"). */
  names: string;
  holds: string;
}

export interface IExample {
  /** The site address: /examples/<slug>. */
  slug: string;
  /** The public link token the seed gives the board (EXAMPLE_LINK_TOKENS in seed.py). */
  token: string;
  name: string;
  category: string;
  /** The index card's line. */
  line: string;
  /** The hero paragraph. */
  description: string;
  /** Meta description. */
  meta: string;
  answers: IExampleAnswer[];
  dataLine: string;
  columns: IExampleColumn[];
  /** "How it was built": five steps. */
  steps: string[];
  /** "Or just ask": three questions. */
  questions: string[];
  /** False hides the example from the grid and makes its page Not found (3.17). */
  published: boolean;
  updated: string;
}
