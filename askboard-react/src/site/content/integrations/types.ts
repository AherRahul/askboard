/**
 * The shapes of the integrations content: one IIntegration per page at `/integrations/<slug>`, the groups the
 * index sorts them into, and the three ways data reaches a workspace (asked live, copied on a schedule, or
 * loaded from a file).
 *
 * Plain data, like every content file (content/types.ts): icons are named, inline links are written
 * "[label](/path)" and drawn by RichText. The build script (src/site/build/generate.ts) reads `slug`, `name`,
 * `summary` and `updated` for the sitemap and llms-full.txt, so those four stay as they are.
 *
 * Every fact here comes from the product's own code: the connection registry
 * (askboard-server/app/connections/registry.py), the app connectors (app/connectors), the delivery channels
 * (app/integrations), sharing (app/sharing) and the AI and MCP settings. Nothing is claimed that the code
 * doesn't do.
 */
import { IconName, IFaq, IIconItem, ILink, ITitledText } from '../types';

/** The index's sections, in page order. */
export type IntegrationGroupKey = 'databases' | 'warehouses' | 'apps' | 'files' | 'delivery' | 'ai';

/** How data reaches the workspace: asked for live, copied on a schedule, or loaded from a file. */
export type DataMode = 'live' | 'sync' | 'upload';

/** One section of the index. */
export interface IIntegrationGroup {
  key: IntegrationGroupKey;
  /** The section's name ("Databases"); also the jump link's label. */
  label: string;
  /** One line under the name. */
  line: string;
  icon: IconName;
}

/** One of the three ways data gets in, as the index's ink band and each data page's strip show them. */
export interface IDataModeInfo {
  key: DataMode;
  label: string;
  /** A short promise ("Nothing copied"). */
  tag: string;
  text: string;
}

/** A field of the connect form (or of a settings dialog), as the "What you need" ledger lists it. */
export interface IIntegrationField {
  /** The field's label, as the form shows it. */
  name: string;
  /** What goes in it, and its default when it has one. */
  note: string;
  required?: boolean;
}

/** The tile drawn for an integration: up to three letters for a product, a line icon for a family. */
export type IntegrationMark = { letters: string } | { icon: IconName };

export interface IIntegration {
  slug: string;
  name: string;
  /** One sentence, for the card, the meta description and llms-full.txt. */
  summary: string;
  /** YYYY-MM-DD, for the sitemap. */
  updated: string;

  /** A shorter name for headings when `name` is long ("Excel online"); `name` when left out. */
  short?: string;
  /** The browser tab's title; "<name> integration" when left out. */
  metaTitle?: string;
  group: IntegrationGroupKey;
  /** What it is, in a few words ("Relational database"): the kicker and the tile's caption. */
  kind: string;
  mark: IntegrationMark;
  /** More words the index's filter matches (other names, file extensions). */
  keywords?: string[];
  /** The products or formats a family page covers, shown as chips. */
  covers?: string[];

  /** The H1 and the serif accent phrase that follows it. */
  title: string;
  accent: string;
  lead: string;
  /** The hero's side panel: label and value rows. */
  glance: [string, string][];

  /** What it does in the product: three items. */
  uses: IIconItem[];
  /** The form or dialog fields, with the advice the form itself gives. */
  needs: {
    lead: string;
    fields: IIntegrationField[];
    /** The one piece of setup advice that matters most (a read-only login, a sharing step). */
    hint?: string;
  };
  /** How the data stays current (or, for channels and AI clients, how it sends or connects). */
  current: {
    eyebrow: string;
    title: string;
    accent: string;
    text: string;
    /** Data pages light up their mode on the strip; channels and AI pages leave it out. */
    mode?: DataMode;
    points: string[];
  };
  /** How credentials and data are kept safe. */
  security: string[];
  /** Three or four set-up steps. */
  steps: ITitledText[];
  /** The docs pages that cover it ("Read the guide"). The first is the main one. */
  guides: ILink[];
  /** Slugs of three related integrations. */
  related: string[];
  faq?: IFaq[];
}
