/**
 * Banners above the page content (plan 00, 3.23):
 *   - maintenance (amber), from GET /public/status;
 *   - the plan's grace period (amber, admins only; plan 12, 3.6);
 *   - announcements (one per item, dismissible for this browser tab), from GET /workspace/announcements;
 *   - "Confirm your email" (highlight) while the signed-in person's email is unconfirmed (and a workspace asks);
 *   - "You used a recovery code" (phase 07) after a sign-in with one.
 */
import { useQuery } from '@tanstack/react-query';
import { Info, MailCheck, TriangleAlert, X } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { toast } from '../../shared/ui/toast';
import GraceBanner from '../plans/grace-banner';
import { useSession } from '../session/session';
import RecoveryCodeBanner from '../two-step/recovery-banner';

const DISMISSED_KEY = 'announcements:dismissed';

function readDismissed(): number[] {
  try {
    return JSON.parse(sessionStorage.getItem(DISMISSED_KEY) ?? '[]') as number[];
  } catch {
    return [];
  }
}

function formatUntil(value: string): string {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

export function usePublicStatus() {
  return useQuery({ queryKey: ['public', 'status'], queryFn: () => unwrap(api.GET('/api/v2/public/status')), staleTime: 60_000 });
}

export default function Banners(): ReactElement {
  const { me } = useSession();
  const status = usePublicStatus();
  const announcements = useQuery({
    queryKey: ['workspace', 'announcements'],
    queryFn: () => unwrap(api.GET('/api/v2/workspace/announcements')),
    staleTime: 60_000
  });
  const [dismissed, setDismissed] = useState<number[]>(readDismissed);
  const [sending, setSending] = useState(false);

  const dismiss = (id: number): void => {
    const next = [...dismissed, id];
    sessionStorage.setItem(DISMISSED_KEY, JSON.stringify(next));
    setDismissed(next);
  };

  // Following the emailed link confirms the address (the same link as "Email me a link").
  const sendLink = async (): Promise<void> => {
    setSending(true);
    try {
      await unwrap(api.POST('/api/v2/auth/magic-link', { body: { email: me.user.email } }));
      toast.success(`We've sent a link to ${me.user.email}. Opening it confirms your email.`);
    } catch (error) {
      toast.error(error);
    } finally {
      setSending(false);
    }
  };

  const maintenance = status.data?.maintenance;
  const items = (announcements.data ?? []).filter((item) => !dismissed.includes(item.id));

  return (
    <div className="flex flex-col">
      {maintenance?.enabled && (
        <div role="status" className="flex items-center gap-2 bg-amber-600 px-6 py-2 text-sm font-medium text-white">
          <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
          <span>
            {maintenance.message || 'Maintenance is under way.'}
            {maintenance.until && ` Until ${formatUntil(maintenance.until)}.`}
          </span>
        </div>
      )}

      <GraceBanner />

      {items.map((item) => (
        <div key={item.id} role="status" className={item.level === 'warning' ? 'flex items-center gap-2 border-b border-amber-600/30 bg-amber-600/10 px-6 py-2 text-sm text-amber-700' : 'flex items-center gap-2 border-b border-blue-200 bg-blue-50 px-6 py-2 text-sm text-blue-800'}>
          <Info className="h-4 w-4 flex-none" aria-hidden />
          <span className="min-w-0 flex-1">
            {item.message}
            {item.link_url && (
              <a href={item.link_url} target="_blank" rel="noreferrer" className="ml-2 font-semibold underline">
                Learn more
              </a>
            )}
          </span>
          <button type="button" aria-label="Dismiss" onClick={() => dismiss(item.id)} className="text-current/70 hover:text-current">
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}

      {/* Phase 07: the server says whether to ask (the workspace can switch the requirement off). */}
      {me.requires_email_verification && (
        <div role="status" className="flex flex-wrap items-center gap-3 border-b border-highlight bg-highlight/30 px-6 py-2 text-sm text-highlight-ink">
          <MailCheck className="h-4 w-4 flex-none" aria-hidden />
          <span className="min-w-0 flex-1">Confirm your email to keep using your workspace.</span>
          <Button size="sm" variant="outline" loading={sending} onClick={() => void sendLink()}>
            Send link
          </Button>
        </div>
      )}

      <RecoveryCodeBanner />
    </div>
  );
}
