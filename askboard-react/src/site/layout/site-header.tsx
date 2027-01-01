/**
 * The website header.
 *
 * Desktop (1024 px and up): sticky, 68 px, see-through paper with a blur once the page scrolls (and a hairline
 * under it). The logo at the left with the navigation right beside it: "Features" (menu), "Live boards",
 * "Pricing", "Docs" and "More" (menu). "Sign in" and "Try it free" sit at the right. The item for the current
 * section gets a small saffron dot under its label.
 *
 * Phone: the logo, a small "Try it free" and a menu button that opens the full-screen sheet (phone-menu.tsx).
 *
 * "Sign in" and "Try it free" are absolute addresses on the root app host.
 */
import clsx from 'clsx';
import { ArrowRight, Menu } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { PRODUCT_NAME } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { rootUrl } from '../../shared/hosts';
import { PAGE_FRAME } from '../../shared/page-frame';
import { SiteIcon } from '../components/icons';
import { StartFreeButton } from '../components/primitives';
import { HeaderMenu } from './header-menu';
import { FEATURES_MENU, INavItem, MORE_MENU, NavSection, sectionOf } from './navigation';
import { PhoneMenu } from './phone-menu';

type MenuKey = 'features' | 'more';

/** One row of a header menu: the ink icon square, the title and the grey line. */
function MenuRow({ item }: { item: INavItem }): ReactElement {
  return (
    <Link
      to={item.href}
      className="group flex items-start gap-3 rounded-lg px-3 py-2.5 outline-none hover:bg-paper focus-visible:bg-paper focus-visible:ring-2 focus-visible:ring-ink"
    >
      <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-ink text-white transition-colors group-hover:bg-saffron group-hover:text-ink">
        <SiteIcon name={item.icon} className="h-[1.05rem] w-[1.05rem]" />
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-semibold text-ink">{item.title}</span>
        <span className="block text-xs leading-snug text-gray-500">{item.description}</span>
      </span>
    </Link>
  );
}

/** A plain header link (Live boards, Pricing, Docs), marked like the menus when its section is current. */
function PlainItem({
  to,
  label,
  section,
  current
}: {
  to: string;
  label: string;
  section: NavSection;
  current: NavSection;
}): ReactElement {
  const active = section === current;
  return (
    <Link
      to={to}
      data-active={active ? 'true' : undefined}
      aria-current={active ? 'page' : undefined}
      className={clsx(
        'relative rounded-full px-3 py-2 text-[0.9375rem] font-medium transition-colors',
        'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
        active
          ? 'text-ink after:absolute after:bottom-0 after:left-1/2 after:h-1 after:w-1 after:-translate-x-1/2 after:rounded-full after:bg-saffron'
          : 'text-gray-600 hover:text-ink'
      )}
    >
      {label}
    </Link>
  );
}

export function SiteHeader(): ReactElement {
  const { pathname } = useLocation();
  const section = sectionOf(pathname);
  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const sheetButton = useRef<HTMLButtonElement>(null);

  // a new page closes whatever was open
  useEffect(() => {
    setOpenMenu(null);
    setSheetOpen(false);
  }, [pathname]);

  // the blur and the hairline appear once the page has scrolled
  useEffect(() => {
    const onScroll = (): void => setScrolled(window.scrollY > 4);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const menuChange = useCallback(
    (key: MenuKey) => (open: boolean) => setOpenMenu((current) => (open ? key : current === key ? null : current)),
    []
  );
  const closeSheet = useCallback(() => setSheetOpen(false), []);

  return (
    <header
      className={clsx(
        // print:hidden: a printed page (the security pack, a legal page) is the content alone
        'sticky top-0 z-40 border-b transition-[background-color,border-color] print:hidden',
        scrolled ? 'border-ink/10 bg-paper/85 backdrop-blur-md' : 'border-transparent bg-paper'
      )}
    >
      {/*
        The one page frame (shared/page-frame.ts) on every page, the docs included: the logo and the buttons sit in
        exactly the same place everywhere, and line up with the content below them.
      */}
      <div className={clsx(PAGE_FRAME, 'flex h-[4.25rem] items-center gap-6')}>
        <Link to="/" className="min-w-0 flex-none rounded-md" aria-label={`${PRODUCT_NAME} home`}>
          <BrandLogo />
        </Link>

        <nav aria-label="Main" className="hidden lg:block">
          <ul className="flex items-center gap-0.5">
            <li>
              <HeaderMenu
                label="Features"
                active={section === 'features'}
                open={openMenu === 'features'}
                onOpenChange={menuChange('features')}
                panelClassName="w-[640px]"
              >
                <div className="grid grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] gap-2">
                  <ul>
                    {FEATURES_MENU.map((item) => (
                      <li key={item.href}>
                        <MenuRow item={item} />
                      </li>
                    ))}
                  </ul>
                  {/* the promo tile: an ink card that sends people to a board they can open right now */}
                  <div className="flex flex-col justify-between rounded-lg bg-ink p-5 text-white dot-grid-dark">
                    <div>
                      <p className="font-mono text-[0.68rem] font-semibold tracking-[0.16em] text-white/60 uppercase">
                        No sign-up
                      </p>
                      <p className="mt-2 font-brand text-xl leading-snug font-semibold">
                        Open a live board and click around.
                      </p>
                    </div>
                    <div className="mt-6 space-y-2">
                      <Link
                        to="/examples"
                        className="flex items-center justify-between rounded-md bg-white/10 px-3 py-2 text-sm font-semibold hover:bg-white/15 focus-visible:ring-2 focus-visible:ring-saffron focus-visible:outline-none"
                      >
                        See the live boards
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                      <Link
                        to="/features"
                        className="flex items-center justify-between rounded-md px-3 py-2 text-sm font-semibold text-white/80 hover:text-white focus-visible:ring-2 focus-visible:ring-saffron focus-visible:outline-none"
                      >
                        All features
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                    </div>
                  </div>
                </div>
              </HeaderMenu>
            </li>
            <li>
              <PlainItem to="/examples" label="Live boards" section="examples" current={section} />
            </li>
            <li>
              <PlainItem to="/pricing" label="Pricing" section="pricing" current={section} />
            </li>
            <li>
              <PlainItem to="/docs" label="Docs" section="docs" current={section} />
            </li>
            <li>
              <HeaderMenu
                label="More"
                active={section === 'more'}
                open={openMenu === 'more'}
                onOpenChange={menuChange('more')}
                panelClassName="w-[760px]"
                align="center"
              >
                <div className="grid grid-cols-3 gap-1">
                  {MORE_MENU.map((column) => (
                    <div key={column.heading} className="min-w-0">
                      <p className="px-3 pt-2 pb-1 font-mono text-[0.68rem] font-semibold tracking-[0.14em] text-gray-500 uppercase">
                        {column.heading}
                      </p>
                      <ul>
                        {column.items.map((item) => (
                          <li key={item.href}>
                            <MenuRow item={item} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </HeaderMenu>
            </li>
          </ul>
        </nav>

        <div className="ml-auto flex flex-none items-center gap-1.5">
          <a
            href={rootUrl('/login')}
            className="hidden rounded-full px-4 py-2 text-[0.9375rem] font-semibold text-ink hover:bg-ink/[0.06] focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none lg:inline-block"
          >
            Sign in
          </a>
          <StartFreeButton size="sm" variant="ink" arrow={false} className="lg:px-5" />
          <button
            ref={sheetButton}
            type="button"
            onClick={() => setSheetOpen(true)}
            aria-expanded={sheetOpen}
            aria-haspopup="dialog"
            className="grid h-10 w-10 place-items-center rounded-full text-ink hover:bg-ink/[0.06] lg:hidden"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
            <span className="sr-only">Open menu</span>
          </button>
        </div>
      </div>
      <PhoneMenu open={sheetOpen} onClose={closeSheet} trigger={sheetButton} />
    </header>
  );
}
