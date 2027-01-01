/**
 * The phone and tablet menu sheet (below 1024 px): a full-screen paper layer with the logo and a close button
 * at the top; four big links first (Features, Live boards, Pricing, Docs), then the five feature pages as a
 * two-column grid of chips, then the "More" groups; and two full-width pill buttons at the bottom, "Sign in" and
 * "Try it free".
 *
 * It is a modal dialog: the page behind can't scroll, Tab stays inside, Escape or the close button shuts it and
 * focus returns to the menu button. Following a link changes the page, which closes it (the header listens).
 */
import { ArrowRight, X } from 'lucide-react';
import { ReactElement, RefObject, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { PRODUCT_NAME } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { rootUrl } from '../../shared/hosts';
import { SiteIcon } from '../components/icons';
import { START_FREE_LABEL } from '../components/primitives';
import { useDialogFocus } from '../components/use-dialog-focus';
import { FEATURES_MENU, MORE_MENU } from './navigation';

/** The four main destinations, as big rows with an arrow. */
const MAIN_LINKS = [
  { label: 'All features', href: '/features' },
  { label: 'Live boards', href: '/examples' },
  { label: 'Pricing', href: '/pricing' },
  { label: 'Docs', href: '/docs' }
];

function GroupHeading({ children }: { children: string }): ReactElement {
  return (
    <p className="px-2 pt-5 pb-2 font-mono text-[0.68rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
      {children}
    </p>
  );
}

export function PhoneMenu({
  open,
  onClose,
  trigger
}: {
  open: boolean;
  onClose: () => void;
  trigger: RefObject<HTMLButtonElement | null>;
}): ReactElement | null {
  const sheet = useRef<HTMLDivElement>(null);
  useDialogFocus(open, sheet, trigger, onClose);

  // the page behind the sheet stays still
  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  if (!open) return null;

  return (
    <div
      ref={sheet}
      role="dialog"
      aria-modal="true"
      aria-label="Menu"
      className="fixed inset-0 z-[60] flex flex-col bg-paper lg:hidden"
    >
      <div className="flex h-[4.25rem] flex-none items-center justify-between border-b border-ink/10 px-5">
        <Link to="/" onClick={onClose} aria-label={`${PRODUCT_NAME} home`} className="rounded-md">
          <BrandLogo />
        </Link>
        <button
          type="button"
          onClick={onClose}
          className="grid h-10 w-10 place-items-center rounded-full border border-ink/15 bg-white text-ink"
        >
          <X className="h-5 w-5" aria-hidden="true" />
          <span className="sr-only">Close menu</span>
        </button>
      </div>

      <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto px-3 pb-4">
        <ul className="mt-2 divide-y divide-ink/10">
          {MAIN_LINKS.map((link) => (
            <li key={link.href}>
              <Link
                to={link.href}
                onClick={onClose}
                className="flex items-center justify-between rounded-md px-2 py-3.5 font-brand text-[1.35rem] font-semibold text-ink"
              >
                {link.label}
                <ArrowRight className="h-5 w-5 text-gray-400" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>

        <GroupHeading>Features</GroupHeading>
        <ul className="grid grid-cols-2 gap-2 px-1">
          {FEATURES_MENU.map((item) => (
            <li key={item.href} className="min-w-0">
              <Link
                to={item.href}
                onClick={onClose}
                className="flex h-full items-center gap-2.5 rounded-lg border border-ink/10 bg-white px-3 py-2.5 text-sm font-semibold text-ink"
              >
                <SiteIcon name={item.icon} className="h-4 w-4 flex-none text-ink" />
                <span className="min-w-0">{item.title}</span>
              </Link>
            </li>
          ))}
        </ul>

        {MORE_MENU.map((column) => (
          <div key={column.heading}>
            <GroupHeading>{column.heading}</GroupHeading>
            <ul className="flex flex-wrap gap-2 px-1">
              {column.items.map((item) => (
                <li key={item.href}>
                  <Link
                    to={item.href}
                    onClick={onClose}
                    className="inline-flex items-center rounded-full border border-ink/10 bg-white px-3.5 py-2 text-sm font-medium text-gray-700"
                  >
                    {item.title}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="grid flex-none grid-cols-2 gap-2.5 border-t border-ink/10 px-5 pt-4 pb-6">
        <a
          href={rootUrl('/login')}
          className="block rounded-full border border-ink/15 bg-white py-3 text-center text-[0.9375rem] font-semibold text-ink"
        >
          Sign in
        </a>
        <a
          href={rootUrl('/signup')}
          className="block rounded-full bg-ink py-3 text-center text-[0.9375rem] font-semibold text-white"
        >
          {START_FREE_LABEL}
        </a>
      </div>
    </div>
  );
}
