/**
 * The shape of a feature page's content (plan 12, 3.16): one template, five files. "What you get" titles are
 * short labels; every sentence describes what our build does.
 *
 * The page (pages/feature-page.tsx) reads them in this order: the hero (name, title + titleAccent, lead) over
 * the feature's board, the bento of what it gives you (getTitle, whatYouGet), the ink band with the one moment
 * that matters most (moment), the three steps (stepsTitle, steps, guides), the questions (faq), and the two
 * features it pairs with (worksWith).
 */
import type { MockName } from '../../components/mocks';
import { IconName, IFaq, ILink, ITitledText } from '../types';

export type FeatureSlug = 'insight-ai' | 'mcp' | 'row-level-security' | 'alerts-and-reports' | 'sql-and-python';

/** The ink band's moment: a headline, a paragraph and a small key-value panel (example values, labelled). */
export interface IFeatureMoment {
  eyebrow: string;
  title: string;
  /** the serif phrase that ends the headline */
  accent: string;
  text: string;
  /** the panel's caption, which says the values are an example */
  caption: string;
  /** label, value */
  rows: [string, string][];
}

export interface IFeature {
  slug: FeatureSlug;
  /** The kicker and short name ("Ask AI"). */
  name: string;
  /** The icon on the features map and list. */
  icon: IconName;
  /** The features index line and the "pairs well with" tiles. */
  cardTitle: string;
  cardText: string;
  /** The page's H1: the title, then the accent phrase in serif italic. */
  title: string;
  titleAccent: string;
  lead: string;
  /** Meta description. */
  description: string;
  /** "Read the guide": the feature's main docs page. */
  guide: string;
  /** The product sketch that stands for the feature where one picture is enough. */
  mock: MockName;
  /** The bento's heading and its six tiles. */
  getTitle: string;
  whatYouGet: ITitledText[];
  moment: IFeatureMoment;
  /** The timeline's heading and its three one-line steps. */
  stepsTitle: string;
  steps: string[];
  /** Three docs links shown beside the steps. */
  guides: ILink[];
  faq: IFaq[];
  /** "Pairs well with": two other features. */
  worksWith: FeatureSlug[];
  updated: string;
}
