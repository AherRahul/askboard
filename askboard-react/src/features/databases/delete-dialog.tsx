/**
 * Deleting a connection (plan 01, 3.7): the dependencies are read first. Nothing uses it: a short
 * confirm. Datasets still read from it: their names, and the connection's name typed to delete anyway
 * (`?force=true`); the datasets keep their data.
 */
import { useQuery } from '@tanstack/react-query';
import { ReactElement, useId, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { deleteConnection, getDependencies } from './databases-api';
import { Connection } from './databases-logic';

export const SIMPLE_BODY = "This removes the connection and its stored credentials. This can't be undone.";

function inUseText(datasets: number): string {
  const subject = datasets === 1 ? '1 dataset still reads' : `${datasets.toLocaleString()} datasets still read`;
  return `${subject} from this connection. It keeps its data, but its charts won't refresh until it is linked to a connection again.`;
}

interface IDeleteDialogProps {
  connection: Connection | null;
  onClose: () => void;
  onDeleted: () => void;
  onError: (error: unknown) => void;
}

export default function DeleteDialog({ connection, onClose, onDeleted, onError }: IDeleteDialogProps): ReactElement {
  const [typed, setTyped] = useState('');
  const [deleting, setDeleting] = useState(false);
  const inputId = useId();
  const dependencies = useQuery({
    queryKey: ['connections', 'dependencies', connection?.id],
    queryFn: () => getDependencies(connection!.id),
    enabled: connection !== null,
    gcTime: 0
  });

  const close = (): void => {
    setTyped('');
    onClose();
  };

  const remove = async (force: boolean): Promise<void> => {
    if (!connection) return;
    setDeleting(true);
    try {
      await deleteConnection(connection.id, force);
      setTyped('');
      onDeleted();
    } catch (error) {
      onError(error);
    } finally {
      setDeleting(false);
    }
  };

  const name = connection?.name ?? '';
  const data = dependencies.data;
  const inUse = data ? !data.can_delete : false;

  return (
    <Dialog open={connection !== null} onOpenChange={(next) => !next && close()}>
      <DialogContent
        role="alertdialog"
        title={`Delete ${name}?`}
        description={data ? (inUse ? inUseText(data.datasets.count) : SIMPLE_BODY) : undefined}
        width="max-w-[30rem]"
      >
        {!data ? (
          <div className="grid place-items-center px-6 py-8 text-sm text-gray-600">
            {dependencies.isError ? (
              <p role="alert">
                Couldn&apos;t check what uses this connection.{' '}
                <button
                  type="button"
                  className="font-semibold text-blue-600"
                  onClick={() => void dependencies.refetch()}
                >
                  Try again.
                </button>
              </p>
            ) : (
              <Spinner className="h-5 w-5 text-blue-600" />
            )}
          </div>
        ) : inUse ? (
          <div className="px-6 pt-4 pb-6">
            {data.datasets.items.length > 0 && (
              <ul className="mb-4 list-disc space-y-0.5 pl-5 text-sm text-gray-800">
                {data.datasets.items.slice(0, 5).map((item) => (
                  <li key={item.id}>{item.name}</li>
                ))}
                {data.datasets.count > 5 && (
                  <li className="list-none text-gray-500">and {(data.datasets.count - 5).toLocaleString()} more</li>
                )}
              </ul>
            )}
            {data.saved_queries.count > 0 && (
              <p className="mb-4 text-sm text-gray-600">
                {data.saved_queries.count === 1
                  ? '1 saved query uses it.'
                  : `${data.saved_queries.count.toLocaleString()} saved queries use it.`}
              </p>
            )}
            <label htmlFor={inputId} className="mb-1.5 block text-sm font-medium text-gray-900">
              Type {name} to delete it anyway
            </label>
            <input
              id={inputId}
              type="text"
              autoComplete="off"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              className="h-10 w-full text-sm"
            />
            <div className="mt-5 flex justify-end gap-2">
              <Button variant="soft" onClick={close}>
                Cancel
              </Button>
              <Button variant="danger" loading={deleting} disabled={typed !== name} onClick={() => void remove(true)}>
                Delete anyway
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="soft" onClick={close}>
              Cancel
            </Button>
            <Button variant="danger" loading={deleting} onClick={() => void remove(false)}>
              Delete
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
