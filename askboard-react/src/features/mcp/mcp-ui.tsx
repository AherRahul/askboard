/**
 * Small pieces the AI connectors pages share (plan 09, 3.4 to 3.18): the copy button, code blocks and read-only
 * secret fields, the white Access pills, the dashed empty box, and the check cards of the Access row and the
 * Toolsets grids (round check at the left, title and description, faded with a reason when locked or not allowed).
 */
import clsx from 'clsx';
import { Check, Copy } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useId, useRef, useState } from 'react';
import { toast } from '../../shared/ui/toast';
import { levelTitle, type ICardState } from './mcp-logic';

// ── Copy ────────────────────────────────────────────────────────────────────────────────────────

/**
 * A square copy button: copies `text` exactly, turns into a check for 1.5 s and says "Copied" in a toast (3.4).
 * `framed`: the 40 px bordered square beside a field; otherwise a bare icon (inside code blocks).
 */
export function CopyButton({
  text,
  label = 'Copy',
  framed = true
}: {
  text: string;
  label?: string;
  framed?: boolean;
}): ReactElement {
  const [copied, setCopied] = useState(false);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      toast.success('Copied');
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 1500);
    } catch {
      toast.error('Couldn’t copy. Select the text and copy it yourself.');
    }
  };

  const Icon = copied ? Check : Copy;
  return (
    <button
      type="button"
      onClick={() => void copy()}
      aria-label={label}
      className={clsx(
        'grid flex-none place-items-center text-gray-600 hover:text-gray-900',
        framed
          ? 'h-10 w-10 rounded-lg border border-gray-200 bg-white shadow-xs hover:bg-gray-50'
          : 'h-7 w-7 rounded-md hover:bg-gray-200/70'
      )}
    >
      <Icon className={clsx('h-4 w-4', copied && 'text-green-600')} aria-hidden />
    </button>
  );
}

/**
 * A code block (3.4): light grey fill, mono 12 px, a copy icon at the top right. `shown` is what the screen shows
 * (a masked key); the copy button always copies `code`.
 */
export function CodeBlock({
  code,
  shown,
  copyLabel = 'Copy code'
}: {
  code: string;
  shown?: string;
  copyLabel?: string;
}): ReactElement {
  return (
    <div className="relative min-w-0 rounded-xl border border-gray-200 bg-gray-50">
      {/* The right margin keeps a long line from running under the copy button: it scrolls before it. */}
      <pre className="mr-11 overflow-x-auto py-4 pr-2 pl-4 font-mono text-xs leading-relaxed whitespace-pre text-gray-800">
        {shown ?? code}
      </pre>
      <div className="absolute top-2.5 right-2.5">
        <CopyButton text={code} label={copyLabel} framed={false} />
      </div>
    </div>
  );
}

/** A read-only mono field with the copy button at its right (the MCP server URL, a new key, a client ID). */
export function CopyField({
  id,
  value,
  shown,
  copyLabel,
  ariaLabel
}: {
  id?: string;
  value: string;
  shown?: string;
  copyLabel: string;
  ariaLabel?: string;
}): ReactElement {
  return (
    <div className="flex min-w-0 items-center gap-2">
      <input
        id={id}
        readOnly
        value={shown ?? value}
        aria-label={ariaLabel}
        onFocus={(event) => event.currentTarget.select()}
        className="h-10 min-w-0 flex-1 rounded-lg !font-mono !text-[0.8125rem] text-gray-800"
      />
      <CopyButton text={value} label={copyLabel} />
    </div>
  );
}

// ── Pills and empty boxes ───────────────────────────────────────────────────────────────────────

/** "Read", "Write", "Admin" as white bordered pills (3.7). */
export function AccessPills({ access }: { access: string[] }): ReactElement {
  return (
    <span className="flex flex-wrap gap-1.5">
      {access.map((key) => (
        <span
          key={key}
          className="rounded-full border border-gray-200 bg-white px-2.5 py-0.5 text-xs font-medium text-gray-700"
        >
          {levelTitle(key)}
        </span>
      ))}
    </span>
  );
}

/** The dashed rounded box of an empty list, its text centred in grey. */
export function EmptyBox({ children }: { children: ReactNode }): ReactElement {
  return (
    <p className="rounded-xl border border-dashed border-gray-300 px-4 py-7 text-center text-sm text-gray-500">
      {children}
    </p>
  );
}

/** The 40 px highlight square with a header icon, as on the other settings cards. */
export function HeaderIcon({ children }: { children: ReactNode }): ReactElement {
  return (
    <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-highlight/45 text-blue-800">
      {children}
    </span>
  );
}

// ── Check cards ─────────────────────────────────────────────────────────────────────────────────

/**
 * One card of the Access row or a Toolsets grid: a round check at the left (filled when ticked), the title and
 * the description (or the reason it is locked). A native checkbox underneath keeps it keyboard- and
 * screen-reader-friendly; its name is the title, the text is its description.
 */
export function CheckCard({
  card,
  onChange
}: {
  card: ICardState;
  onChange: (key: string, checked: boolean) => void;
}): ReactElement {
  const textId = useId();
  return (
    <label
      className={clsx(
        'flex min-w-0 items-start gap-3 rounded-xl border border-gray-200 bg-white p-3.5 transition-colors',
        card.disabled ? 'cursor-not-allowed' : 'cursor-pointer hover:border-gray-300'
      )}
    >
      <input
        type="checkbox"
        className="peer sr-only"
        checked={card.checked}
        disabled={card.disabled}
        aria-label={card.title}
        aria-describedby={textId}
        onChange={(event) => onChange(card.key, event.target.checked)}
      />
      <span
        aria-hidden
        className={clsx(
          'mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-full border-2 border-blue-600',
          'peer-focus-visible:ring-3 peer-focus-visible:ring-blue-600/25',
          card.checked ? 'bg-blue-600 text-white' : 'bg-white',
          card.faded && 'opacity-40'
        )}
      >
        {card.checked && <Check className="h-3 w-3" strokeWidth={3.5} />}
      </span>
      <span className={clsx('min-w-0', card.faded && 'opacity-55')}>
        <span className="block text-sm font-semibold text-gray-900">{card.title}</span>
        <span id={textId} className="mt-0.5 block text-xs leading-snug break-words text-gray-500">
          {card.text}
        </span>
      </span>
    </label>
  );
}

const GRID = { row: 'sm:grid-cols-3', two: 'sm:grid-cols-2', three: 'sm:grid-cols-2 xl:grid-cols-3' };

/**
 * A labelled grid of check cards. Layouts: 'row' three in a row from small screens (the dialogs' Access row), 'two'
 * two columns (the dialogs' Toolsets), 'three' up to three columns (the policy page).
 */
export function CardGrid({
  id,
  label,
  help,
  aside,
  cards,
  layout,
  error,
  onChange
}: {
  id?: string;
  label: string;
  help?: ReactNode;
  aside?: ReactNode;
  cards: ICardState[];
  layout: 'row' | 'two' | 'three';
  error?: string;
  onChange: (key: string, checked: boolean) => void;
}): ReactElement {
  const labelId = useId();
  return (
    <div id={id} role="group" aria-labelledby={labelId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p id={labelId} className="text-sm font-semibold text-gray-900">
          {label}
        </p>
        {aside}
      </div>
      {help && <p className="mt-0.5 text-xs leading-snug text-gray-500">{help}</p>}
      <div className={clsx('mt-2 grid gap-2.5', GRID[layout])}>
        {cards.map((card) => (
          <CheckCard key={card.key} card={card} onChange={onChange} />
        ))}
      </div>
      {error && (
        <p role="alert" className="mt-1.5 text-xs text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}
