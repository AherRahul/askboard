/**
 * The site's Markdown renderer (plan 12, 4.12): react-markdown with GitHub-flavoured Markdown (tables, task lists,
 * autolinks), styled for the site, plus the docs' custom blocks. Used by the docs (src/site/docs) and the blog.
 *
 *   <Markdown source={body} />          the body only: front matter is removed by whoever loads the file
 *
 * Syntax on top of GFM (there's no remark-directive, so every block is something GFM already parses):
 *
 *   ```steps                            numbered steps; each starts with a "## Step title" line, and the lines up
 *   ## Open Sources                     to the next "## " are its text, in Markdown. If a step needs a code
 *   In the sidebar choose **Sources**.   block, open the steps block with four backticks and use three inside.
 *   ```
 *
 *   > [!TIP]                            a callout: [!TIP], [!NOTE] or [!WARNING] as the first line of a quote
 *   > Short advice.
 *
 *   ```cards                            two-up link cards, one per line: [Title](/path): description
 *   [Boards](/docs/dashboards): Put charts side by side.
 *   ```
 *
 *   ```video                            a video: key: value lines (title, length, poster, src, shows)
 *   title: Upload a CSV file
 *   ```
 *
 *   ```sql                              any other fenced block: code with its language label and a Copy button
 *
 * Headings (## to ####) get ids from their text (headings.ts: lower case, hyphens, duplicates "-2"), and a link
 * icon on hover. The page template prints the one H1, so a "#" heading in the body is drawn as an H2.
 */
import clsx from 'clsx';
import { Link2 } from 'lucide-react';
import { ComponentPropsWithoutRef, ReactElement, ReactNode } from 'react';
import ReactMarkdown, { Components, ExtraProps } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { CalloutKind, Callout, CodeBlock, IStep, LinkCards, SmartLink, Steps, VideoBlock } from './blocks';
import { createSlugger } from './headings';
import { parseCards, parseSteps, parseVideo } from './parse-blocks';

// -- The syntax tree step ----------------------------------------------------------------------

/** The few parts of a Markdown syntax tree node (mdast) this file reads or sets. */
interface IMdNode {
  type: string;
  value?: string;
  depth?: number;
  children?: IMdNode[];
  data?: { hProperties?: Record<string, unknown>; [key: string]: unknown };
}

/** The words of a node, as the reader sees them: text and inline code, emphasis and links unwrapped. */
function nodeText(node: IMdNode): string {
  if (node.type === 'text' || node.type === 'inlineCode') return node.value ?? '';
  return (node.children ?? []).map(nodeText).join('');
}

const CALLOUT_MARK = /^\[!(TIP|NOTE|WARNING)\][ \t]*\n?/i;

/**
 * A remark plugin (runs on the Markdown tree before it becomes HTML):
 * - gives every heading from # to #### its id, in reading order, with the same rule as `extractHeadings`;
 * - turns a quote that starts with [!TIP], [!NOTE] or [!WARNING] into a callout (the marker is removed and the
 *   kind is kept on the element for the blockquote component below).
 */
function remarkSiteBlocks() {
  return (tree: unknown): void => {
    const slug = createSlugger();
    const visit = (node: IMdNode): void => {
      if (node.type === 'heading' && (node.depth ?? 0) <= 4) {
        node.data = { ...node.data, hProperties: { ...node.data?.hProperties, id: slug(nodeText(node).trim()) } };
      }
      if (node.type === 'blockquote') markCallout(node);
      node.children?.forEach(visit);
    };
    visit(tree as IMdNode);
  };
}

function markCallout(quote: IMdNode): void {
  const first = quote.children?.[0];
  const lead = first?.type === 'paragraph' ? first.children?.[0] : undefined;
  if (!first || !lead || lead.type !== 'text') return;
  const match = CALLOUT_MARK.exec(lead.value ?? '');
  if (!match) return;
  lead.value = (lead.value ?? '').slice(match[0].length);
  // the marker stood alone in its paragraph: drop the now empty paragraph
  if (lead.value === '' && first.children?.length === 1) quote.children = quote.children?.slice(1);
  quote.data = { ...quote.data, hProperties: { ...quote.data?.hProperties, dataCallout: match[1].toLowerCase() } };
}

// -- The components ----------------------------------------------------------------------------

type HastNode = ExtraProps['node'];

/** The text inside a hast element (the code of a fenced block). */
function hastText(node: unknown): string {
  const item = node as { type?: string; value?: string; children?: unknown[] } | undefined;
  if (!item) return '';
  if (item.type === 'text') return item.value ?? '';
  return (item.children ?? []).map(hastText).join('');
}

/** A fenced block: its language (from the "language-x" class react-markdown puts on <code>) and its text. */
function fencedBlock(node: HastNode): { language: string; code: string } {
  const code = node?.children.find((child) => child.type === 'element' && child.tagName === 'code');
  // hast keeps a class list as an array; a plain string is allowed too
  const classes: unknown = code && code.type === 'element' ? code.properties.className : undefined;
  const list: string[] = Array.isArray(classes)
    ? classes.map(String)
    : typeof classes === 'string'
      ? classes.split(' ')
      : [];
  const language = list.find((name) => name.startsWith('language-'))?.slice('language-'.length) ?? '';
  return { language, code: hastText(code).replace(/\n$/, '') };
}

function Pre({ node }: ComponentPropsWithoutRef<'pre'> & ExtraProps): ReactElement {
  const { language, code } = fencedBlock(node);
  switch (language) {
    case 'steps': {
      const steps: IStep[] = parseSteps(code).map((step) => ({
        title: step.title,
        body: <Markdown source={step.body} nested />
      }));
      return <Steps steps={steps} />;
    }
    case 'cards':
      return <LinkCards cards={parseCards(code)} />;
    case 'video':
      return <VideoBlock video={parseVideo(code)} />;
    default:
      return <CodeBlock code={code} language={language} />;
  }
}

function Blockquote({ node, children }: ComponentPropsWithoutRef<'blockquote'> & ExtraProps): ReactElement {
  const kind = node?.properties?.dataCallout;
  if (kind === 'tip' || kind === 'note' || kind === 'warning') {
    return <Callout kind={kind as CalloutKind}>{children}</Callout>;
  }
  return <blockquote className="my-5 border-l-4 border-ink/15 pl-4 text-gray-600">{children}</blockquote>;
}

const HEADING_LOOK: Record<2 | 3 | 4, string> = {
  2: 'mt-12 mb-3 text-[1.6rem] leading-tight tracking-[-0.02em]',
  3: 'mt-8 mb-2 text-[1.2rem] leading-snug',
  4: 'mt-6 mb-2 text-base'
};

/** A heading with its id, and a link to itself that shows on hover (for copying the address of a section). */
function heading(level: 2 | 3 | 4) {
  const Tag = `h${level}` as const;
  return function Heading({ id, children }: ComponentPropsWithoutRef<'h2'> & ExtraProps): ReactElement {
    return (
      <Tag id={id} className={clsx('group scroll-mt-24 font-brand font-bold text-ink', HEADING_LOOK[level])}>
        {children}
        {id && (
          // a pointer convenience: keyboard and screen-reader users have the "On this page" list instead
          <a
            href={`#${id}`}
            aria-hidden="true"
            tabIndex={-1}
            className="ml-2 inline-block align-middle text-gray-300 opacity-0 transition-opacity group-hover:opacity-100 hover:text-saffron-ink"
          >
            <Link2 className="h-4 w-4" />
          </a>
        )}
      </Tag>
    );
  };
}

const COMPONENTS: Components = {
  h1: heading(2),
  h2: heading(2),
  h3: heading(3),
  h4: heading(4),
  p: ({ children }) => <p className="my-4">{children}</p>,
  a: ({ href, children }) => (
    <SmartLink
      href={href}
      className="font-medium text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink"
    >
      {children}
    </SmartLink>
  ),
  ul: ({ children, className }) => (
    <ul
      className={clsx('my-4 space-y-1.5 pl-6', className?.includes('contains-task-list') ? 'list-none' : 'list-disc')}
    >
      {children}
    </ul>
  ),
  ol: ({ children, start }) => (
    <ol start={start} className="my-4 list-decimal space-y-1.5 pl-6">
      {children}
    </ol>
  ),
  li: ({ children }) => <li className="pl-1 marker:text-saffron-ink [&>p]:my-1">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-ink">{children}</strong>,
  code: ({ children }) => (
    <code className="rounded bg-paper-deep px-1.5 py-0.5 font-mono text-[0.85em] text-ink">{children}</code>
  ),
  pre: Pre,
  blockquote: Blockquote,
  hr: () => <hr className="my-10 border-ink/10" />,
  // A wide table scrolls inside its own box, never the page. Phones get tighter cells and a step smaller text, so
  // the docs' two and three-column tables fit the screen instead of scrolling by a few pixels.
  table: ({ children }) => (
    <div className="my-6 overflow-x-auto border-t-2 border-ink">
      <table className="w-full border-collapse text-left text-sm sm:text-[0.9375rem]">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-paper text-ink">{children}</thead>,
  th: ({ children, style }) => (
    <th
      style={style}
      className="border-b border-ink/15 px-3 py-2.5 font-mono text-[0.75rem] font-semibold tracking-[0.06em] uppercase sm:px-4"
    >
      {children}
    </th>
  ),
  td: ({ children, style }) => (
    <td style={style} className="border-b border-ink/10 px-3 py-2.5 align-top sm:px-4">
      {children}
    </td>
  ),
  img: ({ src, alt, title }) => (
    <span className="my-6 block">
      <img src={src} alt={alt ?? ''} loading="lazy" className="block w-full rounded-xl border border-ink/10" />
      {title && <span className="mt-2 block text-center text-sm text-gray-500">{title}</span>}
    </span>
  )
};

/** Renders one Markdown document (front matter already removed). */
export function Markdown({
  source,
  className,
  nested = false
}: {
  source: string;
  className?: string;
  /** Inside a step: no outer spacing or text style of its own. */
  nested?: boolean;
}): ReactElement {
  const body: ReactNode = (
    <ReactMarkdown remarkPlugins={[remarkGfm, remarkSiteBlocks]} components={COMPONENTS}>
      {source}
    </ReactMarkdown>
  );
  if (nested) return <>{body}</>;
  return (
    <div className={clsx('text-[1.0625rem] leading-[1.75] text-gray-700 [&>*:first-child]:mt-0', className)}>
      {body}
    </div>
  );
}

export default Markdown;
