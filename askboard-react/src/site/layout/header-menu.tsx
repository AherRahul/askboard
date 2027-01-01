/**
 * A header menu: "Features" or "More" with a chevron, opening a white card of links under it. It is a disclosure (a button with aria-expanded that shows a list of links), with the menu habits people
 * expect on top:
 *
 * - opens on click, and on hover after 100 ms; one menu is open at a time (the header holds which);
 * - ArrowDown on the button opens it and moves to the first link; ArrowDown and ArrowUp move between links,
 *   Home and End jump to the ends;
 * - Escape closes it and puts focus back on the button; so does choosing a link (the page changes);
 * - a click outside, or Tab moving focus out of it, closes it.
 */
import clsx from 'clsx';
import { ChevronDown } from 'lucide-react';
import { KeyboardEvent, ReactElement, ReactNode, useEffect, useId, useRef } from 'react';

const HOVER_OPEN_MS = 100;
const HOVER_CLOSE_MS = 150;

export function HeaderMenu({
  label,
  active,
  open,
  onOpenChange,
  children,
  panelClassName,
  align = 'start'
}: {
  label: string;
  /** The current page is in this menu's section: marked with a saffron dot under the label (data-active). */
  active: boolean;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  children: ReactNode;
  panelClassName?: string;
  /** Where the panel hangs from: the button's left edge (the default), its centre or its right edge. */
  align?: 'start' | 'center' | 'end';
}): ReactElement {
  const panelId = useId();
  const wrapper = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);

  const links = (): HTMLAnchorElement[] => Array.from(panel.current?.querySelectorAll('a') ?? []);

  const focusLink = (index: number): void => {
    const list = links();
    if (list.length === 0) return;
    list[(index + list.length) % list.length].focus();
  };

  // a click anywhere outside closes the menu
  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent): void => {
      if (wrapper.current && !wrapper.current.contains(event.target as Node)) onOpenChange(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open, onOpenChange]);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const onTriggerKey = (event: KeyboardEvent<HTMLButtonElement>): void => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      onOpenChange(true);
      // the panel renders on the next frame
      window.requestAnimationFrame(() => focusLink(0));
    } else if (event.key === 'Escape' && open) {
      event.preventDefault();
      onOpenChange(false);
    }
  };

  const onPanelKey = (event: KeyboardEvent<HTMLDivElement>): void => {
    const list = links();
    const index = list.indexOf(document.activeElement as HTMLAnchorElement);
    if (event.key === 'ArrowDown') focusLink(index + 1);
    else if (event.key === 'ArrowUp') focusLink(index - 1);
    else if (event.key === 'Home') focusLink(0);
    else if (event.key === 'End') focusLink(list.length - 1);
    else if (event.key === 'Escape') {
      onOpenChange(false);
      trigger.current?.focus();
    } else return;
    event.preventDefault();
  };

  return (
    <div
      ref={wrapper}
      className="relative"
      onMouseEnter={() => {
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => onOpenChange(true), HOVER_OPEN_MS);
      }}
      onMouseLeave={() => {
        window.clearTimeout(timer.current);
        if (open) timer.current = window.setTimeout(() => onOpenChange(false), HOVER_CLOSE_MS);
      }}
      onBlur={(event) => {
        // Tab moved focus somewhere outside the button and its panel
        if (open && !wrapper.current?.contains(event.relatedTarget as Node | null)) onOpenChange(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => {
          window.clearTimeout(timer.current);
          onOpenChange(!open);
        }}
        onKeyDown={onTriggerKey}
        data-active={active ? 'true' : undefined}
        className={clsx(
          'relative inline-flex items-center gap-1 rounded-full px-3 py-2 text-[0.9375rem] font-medium transition-colors',
          'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
          open ? 'bg-ink/[0.06] text-ink' : active ? 'text-ink' : 'text-gray-600 hover:text-ink',
          active &&
            'after:absolute after:bottom-0 after:left-1/2 after:h-1 after:w-1 after:-translate-x-1/2 after:rounded-full after:bg-saffron'
        )}
      >
        {label}
        <ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', open && 'rotate-180')} aria-hidden="true" />
      </button>
      <div
        ref={panel}
        id={panelId}
        hidden={!open}
        onKeyDown={onPanelKey}
        onClick={(event) => {
          // choosing a link closes the menu (the router changes the page)
          if ((event.target as HTMLElement).closest('a')) onOpenChange(false);
        }}
        className={clsx(
          'absolute top-[calc(100%+0.75rem)] z-50 rounded-xl border border-ink/10 bg-white p-2 shadow-xl',
          align === 'start' && 'left-0',
          align === 'center' && 'left-1/2 -translate-x-1/2',
          align === 'end' && 'right-0',
          panelClassName
        )}
      >
        {children}
      </div>
    </div>
  );
}
