/**
 * Saved Python Scripts (plan 11, 3.16): search (sent as `q`, 300 ms after typing stops), one row per script with
 * its name, description and "v{n} · updated {when} by {name}". Click a row to open it; on hover "Versions" lists
 * the earlier versions (each "Open") and the trash asks before deleting the script and its versions.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, History, Search, Trash2 } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import ConfirmDialog from './confirm-dialog';
import { deleteScript, IScript, listScriptVersions, pyKeys, useScripts } from './pythonlab-api';
import { relativeTime, scriptMeta } from './pythonlab-logic';

interface IScriptsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Open a script (its latest version, or `version`). */
  onOpen: (script: IScript, version: number | null) => void;
  canDelete: boolean;
  /** A deleted script: tabs that held it forget the link. */
  onDeleted: (id: number) => void;
}

export default function ScriptsDialog({
  open,
  onOpenChange,
  onOpen,
  canDelete,
  onDeleted
}: IScriptsDialogProps): ReactElement {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const q = useDebounced(search.trim(), 300);
  const scripts = useScripts(q, open);
  const [versionsOf, setVersionsOf] = useState<IScript | null>(null);
  const [deleting, setDeleting] = useState<IScript | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setSearch('');
    setVersionsOf(null);
  }, [open]);

  const remove = async (): Promise<void> => {
    if (!deleting) return;
    setBusy(true);
    try {
      await deleteScript(deleting.id);
      onDeleted(deleting.id);
      toast.success(`Deleted ${deleting.name}`);
      setDeleting(null);
      void queryClient.invalidateQueries({ queryKey: pyKeys.scripts });
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };

  const items = scripts.data ?? [];
  return (
    <>
      <Dialog open={open && deleting === null} onOpenChange={onOpenChange}>
        <DialogContent title="Saved Python Scripts" width="max-w-[35rem]">
          {versionsOf ? (
            <Versions
              script={versionsOf}
              onBack={() => setVersionsOf(null)}
              onOpen={(version) => onOpen(versionsOf, version)}
            />
          ) : (
            <div className="flex min-h-0 flex-col px-6 pt-4">
              <div className="relative flex-none">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
                  aria-hidden
                />
                <input
                  type="search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search saved scripts..."
                  aria-label="Search saved scripts"
                  autoFocus
                  className="h-10 w-full !pl-9 text-sm"
                />
              </div>
              <div className="mt-3 overflow-y-auto">
                {scripts.isPending ? (
                  <p className="grid place-items-center py-10">
                    <Spinner className="h-5 w-5 text-blue-600" />
                  </p>
                ) : scripts.isError ? (
                  <p role="alert" className="py-8 text-center text-sm text-red-600">
                    {scripts.error.message}
                  </p>
                ) : items.length === 0 ? (
                  <p className="rounded-lg border border-gray-200 py-6 text-center text-xs text-gray-600">
                    No saved scripts found.
                  </p>
                ) : (
                  <ul aria-label="Saved scripts" className="divide-y divide-gray-100">
                    {items.map((script) => (
                      <li key={script.id} className="group relative flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => onOpen(script, null)}
                          className="min-w-0 flex-1 rounded-md px-2 py-2.5 text-left hover:bg-gray-50"
                        >
                          <span className="block truncate text-sm font-semibold text-gray-900">{script.name}</span>
                          {script.description && (
                            <span className="block truncate text-xs text-gray-500">{script.description}</span>
                          )}
                          <span className="mt-0.5 block text-xs text-gray-500">
                            {scriptMeta(
                              script.version,
                              script.updated_at,
                              script.updated_by_name ?? script.created_by_name ?? null
                            )}
                          </span>
                        </button>
                        <div className="flex flex-none items-center gap-1 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setVersionsOf(script)}
                            aria-label={`Versions of ${script.name}`}
                          >
                            <History className="h-4 w-4" /> Versions
                          </Button>
                          {canDelete && (
                            <Tooltip label="Delete" side="top">
                              <button
                                type="button"
                                onClick={() => setDeleting(script)}
                                aria-label={`Delete ${script.name}`}
                                className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-red-100/60 hover:text-red-600"
                              >
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </Tooltip>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
          <div className="flex flex-none justify-end px-6 pt-4 pb-6">
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Close
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        title={`Delete ${deleting?.name ?? ''}?`}
        description="Its versions are deleted too."
        confirmLabel="Delete"
        danger
        busy={busy}
        onConfirm={() => void remove()}
        onCancel={() => setDeleting(null)}
      />
    </>
  );
}

function Versions({
  script,
  onBack,
  onOpen
}: {
  script: IScript;
  onBack: () => void;
  onOpen: (version: number) => void;
}): ReactElement {
  const versions = useQuery({
    queryKey: pyKeys.versions(script.id),
    queryFn: () => listScriptVersions(script.id)
  });
  const items = [...(versions.data ?? [])].sort((a, b) => b.version - a.version);
  return (
    <div className="flex min-h-0 flex-col px-6 pt-4">
      <button
        type="button"
        onClick={onBack}
        className="flex w-fit items-center gap-1 text-sm font-medium text-blue-600 hover:underline"
      >
        <ChevronLeft className="h-4 w-4" aria-hidden /> All scripts
      </button>
      <p className="mt-2 truncate text-sm font-semibold text-gray-900">Versions of {script.name}</p>
      <div className="mt-2 min-h-[8rem] overflow-y-auto">
        {versions.isPending ? (
          <p className="grid place-items-center py-10">
            <Spinner className="h-5 w-5 text-blue-600" />
          </p>
        ) : versions.isError ? (
          <p role="alert" className="py-8 text-center text-sm text-red-600">
            {versions.error.message}
          </p>
        ) : (
          <ul aria-label="Versions" className="divide-y divide-gray-100">
            {items.map((item) => (
              <li key={item.version} className="flex items-center gap-3 py-2">
                <span className="min-w-0 flex-1 text-sm text-gray-900">
                  <span className="font-semibold">v{item.version}</span>
                  <span className="text-gray-500">
                    {' '}
                    &middot; {relativeTime(item.created_at) ?? ''}
                    {item.created_by_name ? ` by ${item.created_by_name}` : ''}
                  </span>
                </span>
                <Button variant="outline" size="sm" onClick={() => onOpen(item.version)}>
                  Open
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
