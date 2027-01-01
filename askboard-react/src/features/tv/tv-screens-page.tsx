/**
 * TV screens (plan 06, 3.16): /app/dashboards/tv, reached from the Boards "..." menu.
 *
 * One row per TV: its name, what it is doing ("Playing", "Paused", "Offline since ...", "Waiting for a TV"),
 * the playlist in a line, the role it sees as, a switch to play or pause it, and a menu with "Edit",
 * "Connect a TV" and "Remove". The list refreshes every 30 seconds, so a TV that comes online shows up.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ArrowLeft, MoreHorizontal, Pencil, Plus, Trash2, Tv, Unplug } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Link } from 'react-router-dom';
import { rootUrl } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { removeTv, TV_KEY, TvScreen, TvStatus, updateTv, useTvScreens } from './tv-api';
import { TvDialog, TvDialogMode } from './tv-dialog';
import { playlistSummary, statusText } from './tv-logic';

const SUBTITLE = 'Play boards on a screen with no one signed in.';
const TV_ADDRESS = rootUrl('/tv').replace(/^https?:\/\//, '');

const DOT: Record<TvStatus, string> = {
  playing: 'bg-emerald-500',
  paused: 'bg-gray-400',
  waiting: 'bg-amber-500',
  offline: 'bg-red-500',
  needs_setup: 'bg-red-500'
};

export default function TvScreensPage(): ReactElement {
  const screens = useTvScreens();
  const [dialog, setDialog] = useState<TvDialogMode | null>(null);
  const [removing, setRemoving] = useState<TvScreen | null>(null);
  const queryClient = useQueryClient();

  const remove = async (screen: TvScreen): Promise<void> => {
    try {
      await removeTv(screen.id);
      toast.success('TV removed');
      await queryClient.invalidateQueries({ queryKey: TV_KEY });
      setRemoving(null);
    } catch (caught) {
      toast.error(caught);
    }
  };

  const list = screens.data ?? [];
  return (
    <div className="mx-auto max-w-[62rem]">
      <Link
        to="/app/dashboards"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-gray-600 hover:text-gray-900"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        Boards
      </Link>
      <header className="mt-2 flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">TV screens</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">{SUBTITLE}</p>
        </div>
        {list.length > 0 && (
          <Button size="lg" onClick={() => setDialog({ kind: 'add' })}>
            <Plus className="h-4 w-4" aria-hidden />
            Add a TV
          </Button>
        )}
      </header>

      <div className="mt-6">
        {screens.isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-20" />
            <Skeleton className="h-20" />
          </div>
        ) : screens.isError ? (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {screens.error.message}
          </p>
        ) : list.length === 0 ? (
          <div className="grid place-items-center rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-14 text-center">
            <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
              <Tv className="h-6 w-6" aria-hidden />
            </span>
            <h2 className="mt-4 text-lg font-bold text-gray-900">No TV screens yet</h2>
            <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
              Open <strong className="font-semibold text-gray-900">{TV_ADDRESS}</strong> on the TV to get a code.
            </p>
            <Button className="mt-5" onClick={() => setDialog({ kind: 'add' })}>
              <Plus className="h-4 w-4" aria-hidden />
              Add a TV
            </Button>
          </div>
        ) : (
          <ul aria-label="TV screens" className="divide-y divide-gray-100 rounded-2xl border border-gray-200 bg-white">
            {list.map((screen) => (
              <ScreenRow
                key={screen.id}
                screen={screen}
                onEdit={() => setDialog({ kind: 'edit', screen })}
                onConnect={() => setDialog({ kind: 'connect', screen })}
                onRemove={() => setRemoving(screen)}
              />
            ))}
          </ul>
        )}
      </div>

      {dialog && <TvDialog mode={dialog} onClose={() => setDialog(null)} />}
      {removing && (
        <ConfirmDialog
          title="Remove this TV?"
          body={`“${removing.name}” stops playing and goes back to showing a code.`}
          confirm="Remove"
          onConfirm={() => remove(removing)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  );
}

function ScreenRow({
  screen,
  onEdit,
  onConnect,
  onRemove
}: {
  screen: TvScreen;
  onEdit: () => void;
  onConnect: () => void;
  onRemove: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [busy, setBusy] = useState(false);

  const toggle = async (on: boolean): Promise<void> => {
    setBusy(true);
    try {
      await updateTv(screen.id, { is_enabled: on });
      toast.success(on ? 'TV playing' : 'TV paused');
      await queryClient.invalidateQueries({ queryKey: TV_KEY });
    } catch (caught) {
      toast.error(caught);
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="flex items-center gap-4 px-4 py-4 sm:px-5">
      <span className="grid h-10 w-10 flex-none place-items-center rounded-lg bg-gray-100 text-gray-600">
        <Tv className="h-5 w-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h2 className="truncate text-[0.9375rem] font-bold text-gray-900">{screen.name}</h2>
          <span className="inline-flex items-center gap-1.5 text-sm text-gray-700">
            <span className={clsx('h-2 w-2 flex-none rounded-full', DOT[screen.status])} aria-hidden />
            {statusText(screen)}
          </span>
        </div>
        <p className="mt-0.5 truncate text-sm text-gray-600" title={screen.dashboards.map((d) => d.name).join(', ')}>
          {playlistSummary(screen)}
        </p>
        {screen.role && <p className="mt-0.5 text-xs text-gray-500">Sees what {screen.role.name} sees</p>}
      </div>
      <Switch
        checked={screen.is_enabled}
        disabled={busy}
        onChange={(on) => void toggle(on)}
        label={`Play on ${screen.name}`}
      />
      <Menu>
        <MenuTrigger asChild>
          <button
            type="button"
            aria-label={`Options for ${screen.name}`}
            className="grid h-9 w-9 flex-none place-items-center rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-800"
          >
            <MoreHorizontal className="h-4 w-4" aria-hidden />
          </button>
        </MenuTrigger>
        <MenuContent>
          <MenuItem onSelect={onEdit}>
            <Pencil className="h-4 w-4 text-gray-500" aria-hidden />
            Edit
          </MenuItem>
          <MenuItem onSelect={onConnect}>
            <Unplug className="h-4 w-4 text-gray-500" aria-hidden />
            Connect a TV
          </MenuItem>
          <MenuSeparator />
          <MenuItem danger onSelect={onRemove}>
            <Trash2 className="h-4 w-4" aria-hidden />
            Remove
          </MenuItem>
        </MenuContent>
      </Menu>
    </li>
  );
}
