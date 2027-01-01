/**
 * Delete dataset (plan 03, 3.24). It reads the dataset's dependencies first:
 *
 * - nothing depends on it: "Delete {name}?", "This can't be undone.", Delete;
 * - charts are built on it: the count, the Used by groups, "Also delete the {n} charts" and the name
 *   typed to confirm, then DELETE ?cascade=true;
 * - something that can't be deleted with it uses it: the groups, and no way to delete yet.
 */
import { useQueryClient } from '@tanstack/react-query';
import { FormEvent, ReactElement, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { TextField } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { DATASETS_KEY, deleteDataset, Dependencies, useDependencies } from './datasets-api';
import { cascadeText, DEPENDENCY_GROUPS, itemNames } from './datasets-logic';

interface IDeleteProps {
  dataset: { id: number; name: string } | null;
  onClose: () => void;
  onDeleted: () => void;
}

/** "{n} charts" and the names, one block per group that has items (3.22's layout). */
export function DependencyGroups({ dependencies }: { dependencies: Dependencies }): ReactElement {
  return (
    <div className="space-y-3">
      {DEPENDENCY_GROUPS.filter((group) => dependencies[group.key].count > 0).map((group) => {
        const names = itemNames(dependencies[group.key]);
        return (
          <div key={group.key}>
            <p className="text-sm font-bold text-gray-900">
              {dependencies[group.key].count} {group.noun}
              {group.note && <span className="ml-1.5 font-normal text-gray-500">{group.note}</span>}
            </p>
            <p className="mt-0.5 text-sm text-gray-700">{names.map((name) => `“${name}”`).join(', ')}</p>
          </div>
        );
      })}
    </div>
  );
}

export default function DeleteDatasetDialog({ dataset, onClose, onDeleted }: IDeleteProps): ReactElement {
  const queryClient = useQueryClient();
  const open = dataset !== null;
  const dependencies = useDependencies(dataset?.id ?? 0, open);
  const [alsoCharts, setAlsoCharts] = useState(false);
  const [typed, setTyped] = useState('');
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (open) {
      setAlsoCharts(false);
      setTyped('');
    }
  }, [open, dataset?.id]);

  const deps = dependencies.data;
  const cascade = deps !== undefined && !deps.can_delete && deps.can_delete_with_cascade;
  const blocked = deps !== undefined && !deps.can_delete && !deps.can_delete_with_cascade;
  const ready =
    deps !== undefined && !blocked && (!cascade || (alsoCharts && typed.trim() === (dataset?.name ?? '').trim()));

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!dataset || !ready || deleting) return;
    setDeleting(true);
    try {
      await deleteDataset(dataset.id, cascade);
      toast.success(`Dataset "${dataset.name}" deleted`);
      // The list and counts reload; the deleted dataset's own page is left as it is while it closes.
      await queryClient.invalidateQueries({
        queryKey: DATASETS_KEY,
        predicate: (query) => query.queryKey[1] !== 'one'
      });
      onDeleted();
    } catch (failure) {
      toast.error(failure);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !next && !deleting && onClose()}>
      <DialogContent
        title={`Delete ${dataset?.name ?? ''}?`}
        description={deps?.can_delete ? "This can't be undone." : undefined}
        width="max-w-[32.5rem]"
      >
        <form onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-col">
          <div className="min-h-0 overflow-y-auto px-6 pt-4">
            {dependencies.isPending ? (
              <div className="space-y-2" aria-busy>
                <Skeleton className="h-4 w-3/4" />
                <Skeleton className="h-4 w-1/2" />
              </div>
            ) : dependencies.isError ? (
              <p className="text-sm text-red-600">{dependencies.error.message}</p>
            ) : deps && !deps.can_delete ? (
              <>
                <p className="text-sm text-gray-700">
                  {cascade
                    ? cascadeText(deps)
                    : 'Things that use this dataset have to be removed or moved to another dataset before it can be deleted.'}
                </p>
                <div className="mt-3 max-h-[12rem] overflow-y-auto rounded-lg border border-gray-200 bg-gray-50 p-3">
                  <DependencyGroups dependencies={deps} />
                </div>
                {cascade && (
                  <div className="mt-4 space-y-4">
                    <Checkbox id="delete-also-charts" checked={alsoCharts} onChange={setAlsoCharts}>
                      Also delete the {deps.charts.count} chart{deps.charts.count === 1 ? '' : 's'}
                    </Checkbox>
                    <TextField
                      label="Type the dataset's name to confirm"
                      value={typed}
                      onChange={(event) => setTyped(event.target.value)}
                      placeholder={dataset?.name}
                      autoComplete="off"
                    />
                  </div>
                )}
              </>
            ) : null}
          </div>
          <div className="flex flex-none justify-end gap-3 px-6 pt-6 pb-6">
            <DialogClose asChild>
              <Button variant="soft" disabled={deleting}>
                Cancel
              </Button>
            </DialogClose>
            {!blocked && (
              <Button type="submit" variant="danger" disabled={!ready} loading={deleting}>
                {cascade ? 'Delete dataset' : 'Delete'}
              </Button>
            )}
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
