/**
 * The browser window around product pictures (plan 12, 3.11 `BrowserFrame`): a paper title bar with three dots
 * (the last one saffron, the site's pin) and the address in mono, inside a thin ink-tinted border. And `Zoomable` (3.11): on phones a picture gets an "Enlarge" button that opens it full
 * screen, wide enough to read, where the browser's own pinch zoom and scrolling work.
 */
import clsx from 'clsx';
import { Expand, Lock, X } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useRef, useState } from 'react';
import { ROOT_HOST } from '../../shared/brand';
import { useDialogFocus } from './use-dialog-focus';

export function BrowserFrame({
  children,
  address = ROOT_HOST,
  className,
  bodyClassName,
  shadow = true
}: {
  children: ReactNode;
  /** The text in the address pill; the root app host by default (app.localhost in development). */
  address?: string;
  className?: string;
  bodyClassName?: string;
  shadow?: boolean;
}): ReactElement {
  return (
    <div
      className={clsx(
        'min-w-0 overflow-hidden rounded-xl border border-ink/15 bg-white',
        shadow && 'shadow-[0_30px_70px_-35px_rgba(11,18,34,0.45)]',
        className
      )}
    >
      <div className="flex h-9 items-center gap-3 border-b border-ink/10 bg-paper px-3" aria-hidden="true">
        <span className="flex flex-none gap-1.5">
          <i className="h-2.5 w-2.5 rounded-full bg-ink/15" />
          <i className="h-2.5 w-2.5 rounded-full bg-ink/15" />
          <i className="h-2.5 w-2.5 rounded-full bg-saffron" />
        </span>
        <span className="mx-auto flex min-w-0 items-center gap-1.5 truncate rounded-full bg-white px-4 py-0.5 font-mono text-[0.6875rem] text-gray-500 ring-1 ring-ink/10">
          <Lock className="h-2.5 w-2.5 flex-none" />
          <span className="truncate">{address}</span>
        </span>
        <span className="w-[42px] flex-none" />
      </div>
      <div className={clsx('min-w-0', bodyClassName)}>{children}</div>
    </div>
  );
}

/**
 * A picture with an "Enlarge" button on phones. `label` names the picture for the dialog ("Connect a
 * database"); the picture itself is shown again inside, at least 760 px wide.
 */
export function Zoomable({
  children,
  label,
  className
}: {
  children: ReactNode;
  label: string;
  className?: string;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDivElement>(null);
  useDialogFocus(open, dialog, trigger, () => setOpen(false));

  // the page behind stays still while the picture is open
  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  return (
    <div className={clsx('relative min-w-0', className)}>
      {children}
      <button
        ref={trigger}
        type="button"
        onClick={() => setOpen(true)}
        className="absolute right-3 bottom-3 inline-flex items-center gap-1.5 rounded-full bg-ink/85 px-3 py-1.5 text-xs font-semibold text-white md:hidden"
      >
        <Expand className="h-3.5 w-3.5" aria-hidden="true" />
        Enlarge<span className="sr-only">: {label}</span>
      </button>
      {open ? (
        <div
          ref={dialog}
          role="dialog"
          aria-modal="true"
          aria-label={label}
          className="fixed inset-0 z-[80] flex flex-col bg-ink/95"
        >
          <div className="flex items-center justify-between gap-3 px-4 py-3 text-white">
            <span className="min-w-0 truncate text-sm font-semibold">{label}</span>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="grid h-9 w-9 flex-none place-items-center rounded-full bg-white/15 hover:bg-white/25"
            >
              <X className="h-4 w-4" aria-hidden="true" />
              <span className="sr-only">Close</span>
            </button>
          </div>
          <div className="min-h-0 flex-1 overflow-auto p-4">
            <div className="min-w-[760px]">{children}</div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
