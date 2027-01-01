/**
 * "Add a source" (plan 01, 3.11): the picker, and in the same dialog the chosen type's form. Also
 * the edit dialog (3.20), which opens the same form prefilled. A form with typed values asks
 * "Discard changes?" before Esc, the X or a click outside closes it (3.23).
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { Search } from 'lucide-react';
import { KeyboardEvent, ReactElement, useCallback, useRef, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { IconTile } from './connection-visuals';
import ConnectorForm from './connector-form';
import { getConnection } from './databases-api';
import { Connection, ConnectionType, pickerGroups } from './databases-logic';

const DIALOG_WIDTH = 'max-w-[40rem]';
const DIALOG_LOOK = '!bg-gray-50 !max-h-[min(880px,calc(100dvh-2rem))]';

// ── The picker ──────────────────────────────────────────────────────────────────────────────────

/** Move focus to the tile on the left, right, above or below, by where the tiles sit on screen. */
function moveFocus(event: KeyboardEvent<HTMLDivElement>): void {
  const keys = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'];
  if (!keys.includes(event.key)) return;
  const tiles = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[data-tile]'));
  const index = tiles.indexOf(document.activeElement as HTMLButtonElement);
  if (index < 0) return;
  event.preventDefault();
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    tiles[Math.min(tiles.length - 1, Math.max(0, index + (event.key === 'ArrowRight' ? 1 : -1)))]?.focus();
    return;
  }
  const here = tiles[index].getBoundingClientRect();
  const centre = here.left + here.width / 2;
  const down = event.key === 'ArrowDown';
  const candidates = tiles.filter((tile) => {
    const rect = tile.getBoundingClientRect();
    return down ? rect.top >= here.bottom - 1 : rect.bottom <= here.top + 1;
  });
  if (candidates.length === 0) return;
  const rowTop = down
    ? Math.min(...candidates.map((tile) => tile.getBoundingClientRect().top))
    : Math.max(...candidates.map((tile) => tile.getBoundingClientRect().top));
  const row = candidates.filter((tile) => Math.abs(tile.getBoundingClientRect().top - rowTop) < 2);
  const nearest = row.reduce((best, tile) => {
    const rect = tile.getBoundingClientRect();
    const bestRect = best.getBoundingClientRect();
    return Math.abs(rect.left + rect.width / 2 - centre) < Math.abs(bestRect.left + bestRect.width / 2 - centre)
      ? tile
      : best;
  });
  nearest.focus();
}

function Picker({ types, onPick }: { types: ConnectionType[]; onPick: (type: ConnectionType) => void }): ReactElement {
  const [query, setQuery] = useState('');
  const groups = pickerGroups(types, query);
  const shown = groups.flatMap((group) => group.types);

  return (
    <>
      <div className="flex-none px-6 pt-6">
        {/* The title row leaves room for the close button; the search below runs the full width. */}
        <DialogTitle className="pr-10 text-lg font-bold text-gray-900">Add a source</DialogTitle>
        <DialogDescription className="mt-1 pr-10 text-sm text-gray-500">
          Choose a source. You&apos;ll only be asked for the details that source needs.
        </DialogDescription>
        <div className="relative mt-4">
          <Search
            className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            autoFocus
            aria-label="Search sources"
            placeholder="Search sources…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              // Enter opens the only tile left.
              if (event.key === 'Enter' && shown.length === 1) {
                event.preventDefault();
                onPick(shown[0]);
              }
            }}
            className="h-10 w-full !pl-10 text-sm"
          />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6" onKeyDown={moveFocus}>
        {groups.length === 0 ? (
          <p className="py-10 text-center text-sm text-gray-500">No source types match &quot;{query.trim()}&quot;.</p>
        ) : (
          <div className="space-y-5">
            {groups.map((group) => (
              <section key={group.category} aria-label={group.category}>
                <h3 className="mb-2 text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">
                  {group.category}
                </h3>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                  {group.types.map((type) => {
                    const wide = type.kind === 'documents';
                    return (
                      <button
                        key={type.db_type}
                        type="button"
                        data-tile
                        onClick={() => onPick(type)}
                        className={clsx(
                          'flex min-h-[3.75rem] items-center gap-3 rounded-xl border border-gray-200 bg-white px-3 py-2.5 text-left transition-colors hover:border-blue-600 focus-visible:border-blue-600',
                          wide && 'sm:col-span-3'
                        )}
                      >
                        <IconTile icon={type.icon} size="sm" />
                        <span className="min-w-0">
                          <span className="line-clamp-3 text-sm font-bold text-gray-900">{type.label}</span>
                          {wide && <span className="block text-xs text-gray-500">{type.description}</span>}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>
    </>
  );
}

// ── Discard changes? ────────────────────────────────────────────────────────────────────────────

function DiscardDialog({
  open,
  onKeep,
  onDiscard
}: {
  open: boolean;
  onKeep: () => void;
  onDiscard: () => void;
}): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onKeep()}>
      <DialogContent
        title="Discard changes?"
        description="What you typed in this form will be lost."
        width="max-w-[25rem]"
      >
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="soft" onClick={onKeep}>
            Keep editing
          </Button>
          <Button variant="danger" onClick={onDiscard}>
            Discard
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** Closing asks first while the form holds typed values. */
function useGuardedClose(onClose: () => void) {
  const dirty = useRef(false);
  const [asking, setAsking] = useState(false);
  const setDirty = useCallback((value: boolean) => {
    dirty.current = value;
  }, []);
  const requestClose = (): void => {
    if (dirty.current) setAsking(true);
    else onClose();
  };
  const discard = (
    <DiscardDialog
      open={asking}
      onKeep={() => setAsking(false)}
      onDiscard={() => {
        setAsking(false);
        dirty.current = false;
        onClose();
      }}
    />
  );
  return { setDirty, requestClose, discard };
}

// ── Add a source ────────────────────────────────────────────────────────────────────────────────

interface IConnectDialogProps {
  open: boolean;
  types: ConnectionType[];
  onClose: () => void;
  onSaved: (toastMessage: string) => void;
  onOpenDocuments: () => void;
}

export function ConnectDialog({ open, types, onClose, onSaved, onOpenDocuments }: IConnectDialogProps): ReactElement {
  const [chosen, setChosen] = useState<ConnectionType | null>(null);
  const close = (): void => {
    setChosen(null);
    onClose();
  };
  const { setDirty, requestClose, discard } = useGuardedClose(close);

  const pick = (type: ConnectionType): void => {
    if (type.kind === 'documents') {
      close();
      onOpenDocuments();
      return;
    }
    setChosen(type);
  };

  return (
    <>
      <Dialog open={open} onOpenChange={(next) => !next && requestClose()}>
        <DialogContent
          bare
          title={chosen?.label ?? 'Add a source'}
          description={chosen?.description ?? 'Choose a database, app or file type.'}
          width={DIALOG_WIDTH}
          className={DIALOG_LOOK}
        >
          {chosen ? (
            <ConnectorForm
              key={chosen.db_type}
              type={chosen}
              onChangeDatabase={() => {
                setDirty(false);
                setChosen(null);
              }}
              onDone={(message) => {
                setDirty(false);
                close();
                onSaved(message);
              }}
              onDirtyChange={setDirty}
            />
          ) : (
            <Picker types={types} onPick={pick} />
          )}
        </DialogContent>
      </Dialog>
      {discard}
    </>
  );
}

// ── Edit ────────────────────────────────────────────────────────────────────────────────────────

interface IEditDialogProps {
  connection: Connection | null;
  types: Map<string, ConnectionType>;
  onClose: () => void;
  onSaved: (toastMessage: string) => void;
  onTested: () => void;
}

export function EditDialog({ connection, types, onClose, onSaved, onTested }: IEditDialogProps): ReactElement {
  const { setDirty, requestClose, discard } = useGuardedClose(onClose);
  const detail = useQuery({
    queryKey: ['connections', 'detail', connection?.id],
    queryFn: () => getConnection(connection!.id),
    enabled: connection !== null,
    gcTime: 0
  });
  const type = connection ? types.get(connection.db_type) : undefined;

  return (
    <>
      <Dialog open={connection !== null} onOpenChange={(next) => !next && requestClose()}>
        <DialogContent
          bare
          title={connection ? `Edit ${connection.name}` : 'Edit'}
          description={type?.description ?? ' '}
          width={DIALOG_WIDTH}
          className={DIALOG_LOOK}
        >
          {detail.data && type ? (
            <ConnectorForm
              key={detail.data.id}
              type={type}
              detail={detail.data}
              onDone={(message) => {
                setDirty(false);
                onClose();
                onSaved(message);
              }}
              onTested={onTested}
              onDirtyChange={setDirty}
            />
          ) : (
            <div className="grid flex-1 place-items-center p-10 text-sm text-gray-600">
              <DialogTitle className="sr-only">{connection ? `Edit ${connection.name}` : 'Edit'}</DialogTitle>
              {detail.isError ? (
                <p role="alert">
                  Couldn&apos;t load this connection.{' '}
                  <button type="button" className="font-semibold text-blue-600" onClick={() => void detail.refetch()}>
                    Try again.
                  </button>
                </p>
              ) : (
                <Spinner className="h-6 w-6 text-blue-600" />
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>
      {discard}
    </>
  );
}
