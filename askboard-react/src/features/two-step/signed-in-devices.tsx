/**
 * "Signed-in devices" under the two-step card in User Settings (plan 07, 4.12): each sign-in that is still
 * alive, newest browser and address, when it was last active, which workspaces it reached. "Sign out" ends
 * one; "Sign out everywhere else" ends all but this one. This device signs out from the account menu.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Monitor } from 'lucide-react';
import { ReactElement } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { lastActiveText, SESSIONS_QUERY } from './two-step-logic';

export default function SignedInDevices(): ReactElement {
  const queryClient = useQueryClient();
  const devices = useQuery({ queryKey: SESSIONS_QUERY, queryFn: () => unwrap(api.GET('/api/v2/me/sessions')) });
  const refresh = (): void => void queryClient.invalidateQueries({ queryKey: SESSIONS_QUERY });

  const signOutOne = useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE('/api/v2/me/sessions/{session_id}', { params: { path: { session_id: id } } })),
    onSuccess: () => {
      refresh();
      toast.success('Signed out on that device.');
    },
    onError: (error) => toast.error(error)
  });
  const signOutOthers = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v2/me/sessions/revoke-others')),
    onSuccess: ({ revoked }) => {
      refresh();
      toast.success(revoked === 1 ? 'Signed out on 1 other device.' : `Signed out on ${revoked} other devices.`);
    },
    onError: (error) => toast.error(error)
  });

  const list = devices.data ?? [];
  const others = list.filter((device) => !device.current).length;

  return (
    <section
      className="mt-4 rounded-lg border border-gray-200 p-4"
      aria-labelledby="devices-title"
      data-testid="signed-in-devices"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p id="devices-title" className="flex items-center gap-2 font-semibold text-gray-900">
          <Monitor className="h-4 w-4 text-blue-600" aria-hidden />
          Signed-in devices
        </p>
        <Button
          size="sm"
          variant="outline"
          disabled={others === 0}
          loading={signOutOthers.isPending}
          onClick={() => signOutOthers.mutate()}
        >
          Sign out everywhere else
        </Button>
      </div>
      {devices.isPending ? (
        <Skeleton className="mt-3 h-12 w-full" />
      ) : (
        <ul className="mt-3 divide-y divide-gray-100">
          {list.map((device) => (
            <li key={device.id} className="flex items-center gap-3 py-2.5">
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-gray-900">
                  <span className="truncate">{device.device}</span>
                  {device.current && (
                    <span className="rounded-full bg-highlight/45 px-2 py-0.5 text-[0.6875rem] font-bold text-blue-800">
                      This device
                    </span>
                  )}
                </p>
                <p className="truncate text-xs text-gray-500">
                  {[device.ip ?? 'Unknown address', lastActiveText(device.last_seen_at), device.workspaces.join(', ')]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </div>
              {!device.current && (
                <Button
                  size="sm"
                  variant="ghost"
                  loading={signOutOne.isPending && signOutOne.variables === device.id}
                  disabled={signOutOne.isPending}
                  onClick={() => signOutOne.mutate(device.id)}
                >
                  Sign out
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
