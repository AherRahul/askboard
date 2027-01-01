/**
 * The custom blocks of the site's Markdown (plan 12, 3.31 "Article parts"), drawn by markdown.tsx:
 *
 *   ```steps      numbered circles on a vertical line, each with a bold title and its text   (Steps)
 *   > [!TIP]      a highlight box with an icon and a bold label: Tip, Note or Warning              (Callout)
 *   ```video      a poster with a play pill, and "What the video shows:" under it            (VideoBlock)
 *   ```cards      two-up link cards for "where next"                                           (LinkCards)
 *   ```sql        a code block with its language at the top left and Copy at the top right    (CodeBlock)
 *
 * These components only draw; reading the block's text into parts happens in markdown.tsx.
 */
import clsx from 'clsx';
import { ArrowRight, Check, Copy, Info, Lightbulb, Play, TriangleAlert } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useRef, useState } from 'react';
import { Link, useInRouterContext } from 'react-router-dom';

// -- Links -------------------------------------------------------------------------------------

/**
 * A link that stays in the single-page app for the site's own paths ("/docs/charts") and opens other sites in a
 * new tab. Outside a router (a unit test rendering Markdown alone) it falls back to a plain link.
 */
export function SmartLink({
  href = '',
  className,
  children,
  ...rest
}: {
  href?: string;
  className?: string;
  children: ReactNode;
  'aria-label'?: string;
}): ReactElement {
  const inRouter = useInRouterContext();
  if (inRouter && href.startsWith('/') && !href.startsWith('//')) {
    return (
      <Link to={href} className={className} {...rest}>
        {children}
      </Link>
    );
  }
  const external = /^https?:\/\//i.test(href);
  return (
    <a
      href={href}
      className={className}
      {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
      {...rest}
    >
      {children}
    </a>
  );
}

// -- Steps -------------------------------------------------------------------------------------

export interface IStep {
  title: string;
  body: ReactNode;
}

/** Numbered steps: a cobalt circle per step on a thin line that joins them. */
export function Steps({ steps }: { steps: IStep[] }): ReactElement {
  return (
    <ol className="my-6 list-none space-y-0 p-0">
      {steps.map((step, index) => (
        <li key={index} className="relative pb-6 pl-12 last:pb-1">
          {/* the line to the next circle */}
          {index < steps.length - 1 && (
            <span aria-hidden="true" className="absolute top-9 bottom-0 left-[0.95rem] w-px bg-ink/15" />
          )}
          <span
            aria-hidden="true"
            className="absolute top-0 left-0 grid h-8 w-8 place-items-center rounded-full bg-ink font-mono text-sm font-semibold text-white"
          >
            {index + 1}
          </span>
          <p className="pt-1 font-brand font-bold text-ink">
            <span className="sr-only">Step {index + 1}: </span>
            {step.title}
          </p>
          <div className="mt-1 [&>*:first-child]:mt-1 [&>*:last-child]:mb-0">{step.body}</div>
        </li>
      ))}
    </ol>
  );
}

// -- Callouts ----------------------------------------------------------------------------------

export type CalloutKind = 'tip' | 'note' | 'warning';

const CALLOUTS: Record<CalloutKind, { label: string; icon: typeof Info; box: string; iconColor: string }> = {
  tip: { label: 'Tip', icon: Lightbulb, box: 'border-saffron bg-saffron-soft/70', iconColor: 'text-saffron-ink' },
  note: { label: 'Note', icon: Info, box: 'border-ink bg-paper', iconColor: 'text-ink' },
  warning: {
    label: 'Warning',
    icon: TriangleAlert,
    box: 'border-amber-600 bg-amber-600/10',
    iconColor: 'text-amber-700'
  }
};

/** A Tip, Note or Warning box: saffron for tips, ink on paper for notes, amber for warnings, a bar on the left. */
export function Callout({ kind, children }: { kind: CalloutKind; children: ReactNode }): ReactElement {
  const look = CALLOUTS[kind];
  const Icon = look.icon;
  return (
    <div
      role="note"
      aria-label={look.label}
      className={clsx('my-6 flex gap-3 rounded-r-lg border-l-4 px-4 py-3', look.box)}
    >
      <Icon aria-hidden="true" className={clsx('mt-1 h-4 w-4 shrink-0', look.iconColor)} />
      <div className="min-w-0 text-gray-800 [&>*:last-child]:mb-0 [&>p:first-of-type]:mt-0">
        <p className="mb-1 font-brand font-bold text-ink">{look.label}</p>
        {children}
      </div>
    </div>
  );
}

// -- Code --------------------------------------------------------------------------------------

const LANGUAGE_LABELS: Record<string, string> = {
  sql: 'SQL',
  python: 'Python',
  py: 'Python',
  json: 'JSON',
  bash: 'Shell',
  sh: 'Shell',
  shell: 'Shell',
  powershell: 'PowerShell',
  http: 'HTTP',
  javascript: 'JavaScript',
  js: 'JavaScript',
  typescript: 'TypeScript',
  ts: 'TypeScript',
  html: 'HTML',
  yaml: 'YAML',
  csv: 'CSV',
  text: 'Text'
};

/** The label shown over a code block: "SQL" for sql, the language in capitals for anything unknown. */
function languageLabel(language: string): string {
  return LANGUAGE_LABELS[language.toLowerCase()] ?? language.toUpperCase();
}

/** A code block with its language at the top left and a Copy button at the top right. */
export function CodeBlock({ code, language }: { code: string; language: string }): ReactElement {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(code);
      setState('copied');
    } catch {
      setState('failed');
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState('idle'), 2000);
  };

  return (
    <div className="my-6 overflow-hidden rounded-xl border border-ink/10 bg-paper">
      <div className="flex items-center justify-between border-b border-ink/10 px-3 py-1.5">
        <span className="font-mono text-[0.7rem] font-semibold tracking-[0.12em] text-gray-500 uppercase">
          {language ? languageLabel(language) : 'Code'}
        </span>
        <button
          type="button"
          onClick={() => void copy()}
          className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold text-gray-600 hover:bg-paper-deep hover:text-ink"
        >
          {state === 'copied' ? (
            <Check aria-hidden="true" className="h-3.5 w-3.5" />
          ) : (
            <Copy aria-hidden="true" className="h-3.5 w-3.5" />
          )}
          {state === 'copied' ? 'Copied' : state === 'failed' ? 'Press Ctrl+C to copy' : 'Copy'}
          {/* says the result out loud for screen readers */}
          <span className="sr-only" aria-live="polite">
            {state === 'copied' ? 'Code copied' : ''}
          </span>
        </button>
      </div>
      <pre className="overflow-x-auto px-4 py-3 font-mono text-[0.8125rem] leading-6 text-ink">
        <code>{code}</code>
      </pre>
    </div>
  );
}

// -- Video -------------------------------------------------------------------------------------

export interface IVideo {
  title: string;
  /** "0:53" */
  length?: string;
  poster?: string;
  src?: string;
  /** What the video shows, for people who can't or don't play it. */
  shows?: string;
}

/** A poster with a play pill; playing swaps in the video with its controls. The description stays under it. */
export function VideoBlock({ video }: { video: IVideo }): ReactElement {
  const [playing, setPlaying] = useState(false);
  return (
    <figure className="my-6">
      <div className="relative overflow-hidden rounded-xl border border-ink/10 bg-ink">
        {playing && video.src ? (
          <video src={video.src} poster={video.poster} controls autoPlay className="block aspect-video w-full" />
        ) : (
          <button
            type="button"
            disabled={!video.src}
            onClick={() => setPlaying(true)}
            className="group relative block aspect-video w-full"
            aria-label={`Play ${video.title}${video.length ? ` (${video.length})` : ''}`}
          >
            {video.poster && (
              <img src={video.poster} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" />
            )}
            <span className="absolute bottom-4 left-4 inline-flex items-center gap-2 rounded-full bg-white px-3 py-1.5 text-sm font-semibold text-ink shadow-md group-hover:bg-saffron-soft">
              <Play aria-hidden="true" className="h-4 w-4 fill-current text-saffron" />
              {video.title}
              {video.length && <span className="font-normal text-gray-500">{video.length}</span>}
            </span>
          </button>
        )}
      </div>
      {video.shows && (
        <figcaption className="mt-3 text-sm text-gray-600">
          <span className="font-semibold text-gray-800">What the video shows: </span>
          {video.shows}
        </figcaption>
      )}
    </figure>
  );
}

// -- Link cards --------------------------------------------------------------------------------

export interface ILinkCard {
  title: string;
  href: string;
  description: string;
}

/** Two cards a row (one on phones): a bold title with an arrow, and a line under it. */
export function LinkCards({ cards }: { cards: ILinkCard[] }): ReactElement {
  return (
    <ul className="my-6 grid list-none gap-3 p-0 sm:grid-cols-2">
      {cards.map((card) => (
        <li key={card.href + card.title} className="m-0">
          <SmartLink
            href={card.href}
            className="group flex h-full flex-col rounded-xl border border-ink/10 bg-white p-4 no-underline transition-colors hover:border-ink"
          >
            <span className="flex items-center justify-between gap-3 font-brand font-bold text-ink">
              {card.title}
              <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0 text-gray-400 group-hover:text-ink" />
            </span>
            {card.description && <span className="mt-1 text-sm leading-6 text-gray-600">{card.description}</span>}
          </SmartLink>
        </li>
      ))}
    </ul>
  );
}
