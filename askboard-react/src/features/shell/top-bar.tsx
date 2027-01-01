/**
 * The top bar (plan 00, 3.12) and its menus: Notifications (3.16), Help & Resources (3.17) with the
 * Keyboard Shortcuts dialog, and the Account menu (3.18). The phone header (3.14) reuses the same
 * bell, help and account pieces.
 */
import * as DialogPrimitive from '@radix-ui/react-dialog';
import { useQueryClient } from '@tanstack/react-query';
import { CircleHelp, LogOut, Menu as MenuIcon, Search, Settings, X } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, setCsrfToken, unwrap } from '../../shared/api/client';
import { LOGO_SRC, PRODUCT_NAME, SUPPORT_EMAIL } from '../../shared/brand';
import BrandLogo from '../../shared/components/brand-logo';
import { Dialog, DialogContent, Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { fullName, initials, isMac, modKeyLabel } from '../../shared/utils/people';
import NotificationsBell from '../chat/notifications-bell';
import { useSession } from '../session/session';
import { visibleGroups } from './nav';
import { NavList, UpgradeButton } from './sidebar';
import UserSettingsDialog from './user-settings-dialog';

const iconButton = 'relative grid h-10 w-10 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900';

// ── Notifications ───────────────────────────────────────────────────────────────────────────────

// The bell, its badge and the populated panel are Team chat's (phase 13, 3.6): features/chat/notifications-bell.tsx.
function NotificationsButton(): ReactElement {
  return <NotificationsBell className={iconButton} />;
}

// ── Help & Resources ────────────────────────────────────────────────────────────────────────────

const SHORTCUTS: { keys: string; where: string; what: string }[] = [
  { keys: 'Ctrl+K', where: 'Anywhere', what: 'Open the quick launcher' },
  { keys: 'Ctrl+Enter', where: 'SQL editor, Python editor', what: "Run what's in the editor" },
  { keys: 'Ctrl+S', where: 'Data glossary', what: 'Save the current description' },
  { keys: 'Esc', where: 'Dialogs and the launcher', what: 'Close without saving' }
];

function KeyboardShortcutsDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }): ReactElement {
  const mod = modKeyLabel();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Keyboard Shortcuts" width="max-w-[35rem]">
        <div className="overflow-y-auto px-6 pt-4 pb-6">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-gray-200 text-xs tracking-wide text-gray-500 uppercase">
                <th className="py-2 pr-4 font-semibold">Keys</th>
                <th className="py-2 pr-4 font-semibold">Where</th>
                <th className="py-2 font-semibold">What it does</th>
              </tr>
            </thead>
            <tbody>
              {SHORTCUTS.map((row) => (
                <tr key={row.keys} className="border-b border-gray-100 last:border-0">
                  <td className="py-2.5 pr-4">
                    <kbd className="rounded-md border border-gray-200 bg-gray-50 px-1.5 py-0.5 font-mono text-xs text-gray-800">{row.keys.replace('Ctrl', mod)}</kbd>
                  </td>
                  <td className="py-2.5 pr-4 text-gray-600">{row.where}</td>
                  <td className="py-2.5 text-gray-900">{row.what}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!isMac() && <p className="mt-4 text-xs text-gray-500">On a Mac, press ⌘ where it says Ctrl.</p>}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function HelpMenu(): ReactElement {
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  return (
    <>
      <Menu>
        <MenuTrigger className={iconButton} aria-label="Help & Resources">
          <CircleHelp className="h-5 w-5" />
        </MenuTrigger>
        <MenuContent>
          <MenuLabel>Help &amp; Resources</MenuLabel>
          {/* our docs page arrives with the website (phase 12); until then the shortcuts dialog is the reference */}
          <MenuItem onSelect={() => window.open('/app/help/quick-reference', '_blank', 'noopener')}>Quick Reference</MenuItem>
          <MenuItem onSelect={() => setShortcutsOpen(true)}>Keyboard Shortcuts</MenuItem>
          <MenuSeparator />
          <MenuItem onSelect={() => (window.location.href = `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(`${PRODUCT_NAME} help`)}`)}>
            Contact Support
          </MenuItem>
        </MenuContent>
      </Menu>
      <KeyboardShortcutsDialog open={shortcutsOpen} onOpenChange={setShortcutsOpen} />
    </>
  );
}

// ── Account ─────────────────────────────────────────────────────────────────────────────────────

function Avatar({ firstName, lastName }: { firstName: string; lastName: string }): ReactElement {
  return (
    <span aria-hidden className="grid h-9 w-9 flex-none place-items-center rounded-full bg-highlight/60 text-xs font-bold text-blue-800">
      {initials(firstName, lastName)}
    </span>
  );
}

function AccountMenu({ compact = false }: { compact?: boolean }): ReactElement {
  const { me } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const name = fullName(me.user);

  const signOut = async (): Promise<void> => {
    try {
      await unwrap(api.POST('/api/v2/auth/logout'));
    } catch (error) {
      toast.error(error);
      return;
    }
    setCsrfToken(null);
    queryClient.clear();
    navigate('/login', { replace: true });
  };

  return (
    <>
      <Menu>
        <MenuTrigger className="flex items-center gap-3 rounded-md py-1 pr-1 pl-2 text-right hover:bg-gray-50" aria-label={`Account: ${name}`}>
          {!compact && (
            <span className="hidden min-w-0 flex-col lg:flex">
              <span className="truncate text-sm font-semibold text-gray-900">{name}</span>
              <span className="truncate text-[0.6875rem] text-gray-500 uppercase">{me.organization?.name}</span>
            </span>
          )}
          <Avatar firstName={me.user.first_name} lastName={me.user.last_name} />
        </MenuTrigger>
        <MenuContent>
          <MenuLabel>Account</MenuLabel>
          <MenuItem onSelect={() => setSettingsOpen(true)}>
            <Settings className="h-4 w-4 text-blue-600" aria-hidden />
            User Settings
          </MenuItem>
          <MenuItem danger onSelect={() => void signOut()}>
            <LogOut className="h-4 w-4" aria-hidden />
            Sign out
          </MenuItem>
        </MenuContent>
      </Menu>
      <UserSettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} />
    </>
  );
}

// ── Desktop top bar ─────────────────────────────────────────────────────────────────────────────

export function TopBar({ onOpenLauncher }: { onOpenLauncher: () => void }): ReactElement {
  const mod = modKeyLabel();
  return (
    <header className="sticky top-0 z-30 hidden h-16 flex-none items-center gap-4 border-b border-gray-200 bg-white px-6 md:flex">
      {/* looks like a field, opens the launcher */}
      <button
        type="button"
        onClick={onOpenLauncher}
        className="flex h-10 w-full max-w-[36rem] items-center gap-3 rounded-md border border-gray-200 bg-gray-50/60 px-3 text-left text-sm text-gray-500 hover:border-gray-300"
      >
        <Search className="h-4 w-4 flex-none" aria-hidden />
        <span className="min-w-0 flex-1 truncate">Find a board, chart, dataset or command…</span>
        <kbd className="flex-none rounded-md border border-gray-200 bg-white px-1.5 py-0.5 font-mono text-[0.6875rem] text-gray-600">{mod} K</kbd>
      </button>
      <div className="ml-auto flex items-center gap-1">
        <NotificationsButton />
        <HelpMenu />
        <span aria-hidden className="mx-2 h-8 w-px bg-gray-200" />
        <AccountMenu />
      </div>
    </header>
  );
}

// ── Phone header and drawer ─────────────────────────────────────────────────────────────────────

export function PhoneHeader({ onOpenLauncher }: { onOpenLauncher: () => void }): ReactElement {
  const { can } = useSession();
  const [drawerOpen, setDrawerOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 flex h-16 flex-none items-center gap-2 border-b border-gray-200 bg-white px-3 md:hidden">
      <DialogPrimitive.Root open={drawerOpen} onOpenChange={setDrawerOpen}>
        <DialogPrimitive.Trigger className={iconButton} aria-label="Open the menu">
          <MenuIcon className="h-5 w-5" />
        </DialogPrimitive.Trigger>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-scrim/50" />
          <DialogPrimitive.Content aria-describedby={undefined} className="fixed inset-y-0 left-0 z-50 flex w-[16.875rem] flex-col bg-white shadow-xl focus:outline-none">
            <DialogPrimitive.Title className="sr-only">Menu</DialogPrimitive.Title>
            <div className="flex h-16 flex-none items-center justify-between gap-2 border-b border-gray-200 px-4">
              <BrandLogo size="sm" className="min-w-0" />
              <DialogPrimitive.Close aria-label="Close the menu" className="grid h-9 w-9 flex-none place-items-center rounded-md border border-gray-300 text-gray-700">
                <X className="h-4 w-4" />
              </DialogPrimitive.Close>
            </div>
            {/* Scrolls without a visible bar, like the sidebar's nav. */}
            <div className="no-scrollbar min-h-0 flex-1 overflow-y-auto px-3 py-4">
              <NavList groups={visibleGroups(can)} expanded onNavigate={() => setDrawerOpen(false)} />
              <div className="mt-6">
                <UpgradeButton expanded />
              </div>
            </div>
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>
      <img src={LOGO_SRC} alt={PRODUCT_NAME} className="h-8 w-8 rounded-lg" />
      <div className="ml-auto flex items-center">
        <button type="button" className={iconButton} aria-label="Search" onClick={onOpenLauncher}>
          <Search className="h-5 w-5" />
        </button>
        <NotificationsButton />
        <HelpMenu />
        <AccountMenu compact />
      </div>
    </header>
  );
}
