/**
 * "You used a recovery code. {n} left. Make new codes in User Settings." (plan 07, 3.24): the banner above
 * the page after a sign-in that used a recovery code. It reads GET /me/two-step, which says whether this
 * sign-in used one (the workspace address and the root address share the sign-in, so it shows after a
 * handoff too). Dismissed for this browser tab, and gone once new codes are made.
 */
import { useQuery } from '@tanstack/react-query';
import { KeyRound, X } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import UserSettingsDialog from '../shell/user-settings-dialog';
import { TWO_STEP_QUERY, usedRecoveryCodeText } from './two-step-logic';

const DISMISSED_KEY = 'two-step:recovery-banner-dismissed';
const FULL_SET = 10;

export default function RecoveryCodeBanner(): ReactElement | null {
  const state = useQuery({
    queryKey: TWO_STEP_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/me/two-step')),
    staleTime: 60_000
  });
  const [dismissed, setDismissed] = useState(() => sessionStorage.getItem(DISMISSED_KEY) === '1');
  const [settingsOpen, setSettingsOpen] = useState(false);

  const info = state.data;
  // A full set means new codes were made since: nothing left to warn about.
  const shown = Boolean(info?.enabled && info.used_recovery_code && info.recovery_codes_left < FULL_SET && !dismissed);

  return (
    <>
      {shown && info && (
        <div
          role="status"
          data-testid="recovery-code-banner"
          className="flex flex-wrap items-center gap-3 border-b border-amber-600/30 bg-amber-600/10 px-6 py-2 text-sm text-amber-800"
        >
          <KeyRound className="h-4 w-4 flex-none" aria-hidden />
          <span className="min-w-0 flex-1">{usedRecoveryCodeText(info.recovery_codes_left)}</span>
          <Button size="sm" variant="outline" onClick={() => setSettingsOpen(true)}>
            User Settings
          </Button>
          <button
            type="button"
            aria-label="Dismiss"
            onClick={() => {
              sessionStorage.setItem(DISMISSED_KEY, '1');
              setDismissed(true);
            }}
            className="text-current/70 hover:text-current"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
      {/* Outside the banner: making new codes hides the banner, and the new codes must stay on screen. */}
      <UserSettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} />
    </>
  );
}
