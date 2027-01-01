/**
 * Small pieces the share dialog's tabs share: copying, the read-only address and code fields, chips,
 * avatars and the amber and grey notes.
 */
import clsx from 'clsx';
import { Check, Copy, TriangleAlert } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useRef, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { copyText } from './clipboard';
import type { IChip } from './sharing-logic';

/** An outline button that copies, then reads "Copied" for 2 seconds. */
export function CopyButton({
  text,
  label,
  toastMessage,
  className
}: {
  text: string;
  label: string;
  toastMessage?: string;
  className?: string;
}): ReactElement {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | null>(null);
  useEffect(() => () => void (timer.current && window.clearTimeout(timer.current)), []);
  return (
    <Button
      variant="outline"
      size="sm"
      className={clsx('h-9 flex-none', className)}
      onClick={() => {
        void copyText(text, toastMessage).then((ok) => {
          if (!ok) return;
          setCopied(true);
          if (timer.current) window.clearTimeout(timer.current);
          timer.current = window.setTimeout(() => setCopied(false), 2000);
        });
      }}
    >
      {copied ? <Check className="h-4 w-4 text-green-600" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />}
      {copied ? 'Copied' : label}
    </Button>
  );
}

/** A read-only monospace address; a click selects all of it. */
export function AddressField({
  value,
  label,
  autoSelect = false
}: {
  value: string;
  label: string;
  autoSelect?: boolean;
}): ReactElement {
  const ref = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    if (autoSelect) ref.current?.select();
  }, [autoSelect]);
  return (
    <input
      ref={ref}
      readOnly
      value={value}
      aria-label={label}
      onFocus={(event) => event.currentTarget.select()}
      onClick={(event) => event.currentTarget.select()}
      className="h-9 min-w-0 flex-1 truncate font-mono text-[0.8125rem] text-gray-800"
    />
  );
}

/** A read-only monospace block of code (the iframe snippet, the samples). */
export function CodeBlock({ value, label, rows = 3 }: { value: string; label: string; rows?: number }): ReactElement {
  return (
    <textarea
      readOnly
      value={value}
      aria-label={label}
      rows={rows}
      spellCheck={false}
      onFocus={(event) => event.currentTarget.select()}
      className="min-w-0 flex-1 resize-y rounded-md border border-gray-300 bg-white px-3 py-2 font-mono text-xs leading-relaxed text-gray-800"
    />
  );
}

export function Chips({ chips }: { chips: IChip[] }): ReactElement {
  return (
    <ul className="mt-1.5 flex flex-wrap gap-1.5">
      {chips.map((chip) => (
        <li
          key={chip.label}
          className={clsx(
            'max-w-full truncate rounded-md px-2 py-0.5 text-xs font-medium',
            chip.tone === 'off' && 'bg-red-50 text-red-700',
            chip.tone === 'muted' && 'bg-gray-100 text-gray-500',
            chip.tone === 'plain' && 'border border-gray-200 bg-gray-50 text-gray-800'
          )}
        >
          {chip.label}
        </li>
      ))}
    </ul>
  );
}

export function Avatar({ name }: { name: string }): ReactElement {
  const letters = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? '')
    .join('');
  return (
    <span
      aria-hidden
      className="grid h-8 w-8 flex-none place-items-center rounded-full bg-blue-100 text-xs font-bold text-blue-700"
    >
      {letters || '?'}
    </span>
  );
}

/** The amber warning box of the forms ("Anyone with the link sees what this role sees ..."). */
export function Warning({ children }: { children: ReactNode }): ReactElement {
  return (
    <p className="flex items-start gap-2 rounded-md bg-amber-50 px-3 py-2.5 text-[0.8125rem] leading-snug text-amber-800">
      <TriangleAlert className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

/** The grey footnote with a warning icon (the Embed tab's footer). */
export function Footnote({ children }: { children: ReactNode }): ReactElement {
  return (
    <p className="flex items-start gap-2.5 px-1 text-xs leading-relaxed text-gray-500">
      <TriangleAlert className="mt-0.5 h-3.5 w-3.5 flex-none" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

/** One radio of a group, with an optional hint under its label (disabled options say why). */
export function Radio({
  name,
  value,
  checked,
  onChange,
  disabled = false,
  hint,
  children
}: {
  name: string;
  value: string;
  checked: boolean;
  onChange: (value: string) => void;
  disabled?: boolean;
  hint?: string;
  children: ReactNode;
}): ReactElement {
  return (
    <label className={clsx('flex items-start gap-2.5 text-sm', disabled ? 'cursor-not-allowed' : 'cursor-pointer')}>
      <input
        type="radio"
        name={name}
        value={value}
        checked={checked}
        disabled={disabled}
        onChange={() => onChange(value)}
        className="mt-0.5 h-4 w-4 flex-none accent-blue-600"
      />
      <span>
        <span className={disabled ? 'text-gray-400' : 'text-gray-800'}>{children}</span>
        {hint && <span className="block text-xs text-gray-400">{hint}</span>}
      </span>
    </label>
  );
}
