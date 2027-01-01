/**
 * The DOCUMENTS tab of the Sources page (plan 13, 3.10; plan 01, 3.9). One card per collection: folder icon,
 * name, description, "{n} files · {size}", "Updated {date}", an amber "Indexing 2 files" or red "1 file failed" pill,
 * and a "..." menu (Add files, Rename, Delete). A card opens into its file table: File, Pages, Size, Status, Added by,
 * Added, and a trash button per row. The list asks again every 2 seconds while files are being indexed.
 */
import clsx from 'clsx';
import { ChevronDown, FileCode2, FileText, Folder, MoreHorizontal, Pencil, Plus, Trash2, Upload } from 'lucide-react';
import { ReactElement, useId, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldLabel } from '../../shared/ui/field';
import { Dialog, DialogContent, Menu, MenuContent, MenuItem, MenuTrigger } from '../../shared/ui/overlays';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { formatBytes } from '../databases/databases-logic';
import {
  deleteCollection,
  deleteDocument,
  refreshDocuments,
  updateCollection,
  useCollectionFiles,
  useDocumentCollections
} from './documents-api';
import DocumentsDialog from './documents-dialog';
import {
  cardMeta,
  contentHref,
  deleteCollectionText,
  deleteFileText,
  DocumentCollection,
  DocumentFile,
  DOCUMENTS_EMPTY,
  DOCUMENTS_SUBTITLE,
  fileKind,
  fileStatusText,
  isPending,
  shortDate,
  statusPills,
  updatedText
} from './documents-logic';

// ── Confirm and rename dialogs ──────────────────────────────────────────────────────────────────

function ConfirmDelete({
  title,
  body,
  onConfirm,
  onClose
}: {
  title: string | null;
  body: string;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}): ReactElement {
  const [busy, setBusy] = useState(false);
  const confirm = async (): Promise<void> => {
    setBusy(true);
    try {
      await onConfirm();
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={title !== null} onOpenChange={(next) => !next && !busy && onClose()}>
      <DialogContent title={title ?? ''} description={body}>
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="soft" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={() => void confirm()} loading={busy}>
            Delete
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function RenameDialog({
  collection,
  onClose
}: {
  collection: DocumentCollection | null;
  onClose: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [shownFor, setShownFor] = useState<number | null>(null);
  const nameId = useId();
  const errorId = useId();
  const descriptionId = useId();

  // Fill the fields each time a (different) collection opens the dialog.
  if (collection && shownFor !== collection.id) {
    setShownFor(collection.id);
    setName(collection.name);
    setDescription(collection.description ?? '');
    setError(null);
  }

  const close = (): void => {
    setShownFor(null);
    onClose();
  };

  const save = async (): Promise<void> => {
    if (!collection) return;
    setSaving(true);
    try {
      await updateCollection(collection.id, { name: name.trim(), description: description.trim() });
      toast.success('Collection renamed.');
      void refreshDocuments(queryClient);
      close();
    } catch (failure) {
      if (failure instanceof ApiError && (failure.code === 'name_taken' || failure.fields.name))
        setError(failure.fields.name ?? failure.message);
      else toast.error(failure);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={collection !== null} onOpenChange={(next) => !next && !saving && close()}>
      <DialogContent title="Rename collection">
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim() && !saving) void save();
          }}
        >
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-5">
            <div>
              <FieldLabel htmlFor={nameId}>Name</FieldLabel>
              <input
                id={nameId}
                type="text"
                autoFocus
                maxLength={120}
                value={name}
                aria-invalid={error ? true : undefined}
                aria-describedby={error ? errorId : undefined}
                onChange={(event) => {
                  setName(event.target.value);
                  setError(null);
                }}
                className="h-10 w-full text-sm"
              />
              <FieldError id={errorId}>{error}</FieldError>
            </div>
            <div>
              <FieldLabel htmlFor={descriptionId}>Description (optional)</FieldLabel>
              <textarea
                id={descriptionId}
                rows={2}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                className="w-full resize-y text-sm"
              />
            </div>
          </div>
          <div className="flex flex-none justify-end gap-2 px-6 pt-5 pb-6">
            <Button type="button" variant="soft" onClick={close} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim()} loading={saving}>
              Save
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ── The file table ──────────────────────────────────────────────────────────────────────────────

function FileIcon({ mediaType }: { mediaType: string }): ReactElement {
  const kind = fileKind(mediaType);
  const Icon = kind === 'markdown' ? FileCode2 : FileText;
  return <Icon className={clsx('h-4 w-4 flex-none', kind === 'pdf' ? 'text-red-600' : 'text-blue-600')} aria-hidden />;
}

function StatusCell({ file }: { file: DocumentFile }): ReactElement {
  if (isPending(file))
    return (
      <span className="inline-flex items-center gap-1.5 text-amber-700">
        <Spinner className="h-3.5 w-3.5" />
        {fileStatusText(file)}
      </span>
    );
  return (
    <span className={clsx('break-words', file.status === 'failed' ? 'text-red-600' : 'text-gray-700')}>
      {fileStatusText(file)}
    </span>
  );
}

function FileTable({
  collection,
  canManage,
  onDelete
}: {
  collection: DocumentCollection;
  canManage: boolean;
  onDelete: (file: DocumentFile) => void;
}): ReactElement {
  const list = useCollectionFiles(collection.id, true);
  if (list.isPending) return <Skeleton className="mx-4 mb-4 h-20 rounded-xl" />;
  if (list.isError)
    return (
      <p role="alert" className="px-4 pb-4 text-sm text-red-700">
        Couldn&apos;t load the files.{' '}
        <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>
          Try again
        </button>
      </p>
    );
  if (list.data.length === 0)
    return <p className="px-4 pb-4 text-sm text-gray-500">No files in this collection yet.</p>;
  return (
    <div className="overflow-x-auto border-t border-gray-200">
      <table className="w-full min-w-[45rem] text-left text-sm">
        <thead className="text-xs font-semibold text-gray-500 uppercase">
          <tr>
            <th scope="col" className="px-4 py-2.5">
              File
            </th>
            <th scope="col" className="px-3 py-2.5">
              Pages
            </th>
            <th scope="col" className="px-3 py-2.5">
              Size
            </th>
            <th scope="col" className="px-3 py-2.5">
              Status
            </th>
            <th scope="col" className="px-3 py-2.5">
              Added by
            </th>
            <th scope="col" className="px-3 py-2.5">
              Added
            </th>
            {canManage && (
              <th scope="col" className="w-12 px-3 py-2.5">
                <span className="sr-only">Delete</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {list.data.map((file) => (
            <tr key={file.id} className="align-top">
              <td className="max-w-[18rem] px-4 py-2.5">
                <a
                  href={contentHref(file.id)}
                  target="_blank"
                  rel="noreferrer"
                  className="flex min-w-0 items-center gap-2 font-medium text-gray-900 hover:text-blue-700 hover:underline"
                >
                  <FileIcon mediaType={file.media_type} />
                  <span className="min-w-0 truncate">{file.file_name}</span>
                </a>
              </td>
              <td className="px-3 py-2.5 text-gray-700">{file.page_count ?? '-'}</td>
              <td className="px-3 py-2.5 whitespace-nowrap text-gray-700">{formatBytes(file.size_bytes)}</td>
              <td className="max-w-[16rem] px-3 py-2.5">
                <StatusCell file={file} />
              </td>
              <td className="px-3 py-2.5 text-gray-700">{file.uploaded_by?.name ?? '-'}</td>
              <td className="px-3 py-2.5 whitespace-nowrap text-gray-700">{shortDate(file.created_at)}</td>
              {canManage && (
                <td className="px-3 py-1.5">
                  <button
                    type="button"
                    aria-label={`Delete ${file.file_name}`}
                    onClick={() => onDelete(file)}
                    className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-red-50 hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── A collection card ───────────────────────────────────────────────────────────────────────────

interface ICardActions {
  canManage: boolean;
  onAddFiles: (collection: DocumentCollection) => void;
  onRename: (collection: DocumentCollection) => void;
  onDelete: (collection: DocumentCollection) => void;
  onDeleteFile: (file: DocumentFile) => void;
}

function CollectionCard({ collection, ...actions }: { collection: DocumentCollection } & ICardActions): ReactElement {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  return (
    <li className="min-w-0 rounded-2xl border border-gray-200 bg-white">
      <div className="flex min-w-0 items-start gap-2 px-4 py-3.5">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((value) => !value)}
          className="flex min-w-0 flex-1 items-start gap-3 rounded-lg text-left"
        >
          <Folder className="mt-0.5 h-5 w-5 flex-none text-blue-600" aria-hidden />
          <div className="min-w-0 flex-1">
            <p className="truncate font-bold text-gray-900">{collection.name}</p>
            {collection.description && <p className="truncate text-sm text-gray-500">{collection.description}</p>}
            <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.8125rem] text-gray-500">
              <span>{cardMeta(collection)}</span>
              <span>{updatedText(collection.updated_at)}</span>
              {statusPills(collection).map((pill) => (
                <span
                  key={pill.text}
                  className={clsx(
                    'rounded-full border px-2 py-px text-[0.6875rem] font-bold',
                    pill.tone === 'amber'
                      ? 'border-amber-600/40 bg-amber-50 text-amber-700'
                      : 'border-red-200 bg-red-100/60 text-red-700'
                  )}
                >
                  {pill.text}
                </span>
              ))}
            </p>
          </div>
          <ChevronDown
            className={clsx('mt-1 h-4 w-4 flex-none text-gray-500 transition-transform', open && 'rotate-180')}
            aria-hidden
          />
        </button>
        {actions.canManage && (
          <Menu>
            <MenuTrigger asChild>
              <button
                type="button"
                aria-label={`Actions for ${collection.name}`}
                className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
              >
                <MoreHorizontal className="h-4 w-4" />
              </button>
            </MenuTrigger>
            <MenuContent>
              <MenuItem onSelect={() => actions.onAddFiles(collection)}>
                <Upload className="h-4 w-4" aria-hidden />
                Add files
              </MenuItem>
              <MenuItem onSelect={() => actions.onRename(collection)}>
                <Pencil className="h-4 w-4" aria-hidden />
                Rename
              </MenuItem>
              <MenuItem danger onSelect={() => actions.onDelete(collection)}>
                <Trash2 className="h-4 w-4" aria-hidden />
                Delete
              </MenuItem>
            </MenuContent>
          </Menu>
        )}
      </div>
      {open && (
        <div id={panelId}>
          <FileTable collection={collection} canManage={actions.canManage} onDelete={actions.onDeleteFile} />
        </div>
      )}
    </li>
  );
}

// ── The tab ─────────────────────────────────────────────────────────────────────────────────────

export default function DocumentsTab({
  canManage,
  onNewCollection
}: {
  canManage: boolean;
  onNewCollection: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const collections = useDocumentCollections(true);
  const [addingTo, setAddingTo] = useState<DocumentCollection | null>(null);
  const [renaming, setRenaming] = useState<DocumentCollection | null>(null);
  const [deleting, setDeleting] = useState<DocumentCollection | null>(null);
  const [deletingFile, setDeletingFile] = useState<DocumentFile | null>(null);

  const removeCollection = async (): Promise<void> => {
    if (!deleting) return;
    try {
      await deleteCollection(deleting.id);
      toast.success('Collection deleted.');
      setDeleting(null);
      void refreshDocuments(queryClient);
    } catch (error) {
      toast.error(error);
    }
  };

  const removeFile = async (): Promise<void> => {
    if (!deletingFile) return;
    try {
      await deleteDocument(deletingFile.id);
      toast.success('File deleted.');
      setDeletingFile(null);
      void refreshDocuments(queryClient);
    } catch (error) {
      toast.error(error);
    }
  };

  return (
    <section aria-labelledby="documents-heading">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h2 id="documents-heading" className="text-lg font-bold text-gray-900">
            Documents
          </h2>
          <p className="mt-1 text-sm text-gray-500">{DOCUMENTS_SUBTITLE}</p>
        </div>
        {canManage && (
          <Button variant="outline" onClick={onNewCollection}>
            <Plus className="h-4 w-4" aria-hidden />
            New collection
          </Button>
        )}
      </div>
      <div className="mt-5">
        {collections.isPending ? (
          <Skeleton className="h-28 w-full rounded-2xl" />
        ) : collections.isError ? (
          <p role="alert" className="rounded-2xl border border-red-200 bg-red-100/60 px-4 py-3 text-sm text-red-700">
            Couldn&apos;t load documents.{' '}
            <button type="button" className="font-semibold underline" onClick={() => void collections.refetch()}>
              Try again
            </button>
          </p>
        ) : collections.data.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-12 text-center text-sm text-gray-600">
            {DOCUMENTS_EMPTY}
          </div>
        ) : (
          <ul className="space-y-3" aria-label="Collections">
            {collections.data.map((collection) => (
              <CollectionCard
                key={collection.id}
                collection={collection}
                canManage={canManage}
                onAddFiles={setAddingTo}
                onRename={setRenaming}
                onDelete={setDeleting}
                onDeleteFile={setDeletingFile}
              />
            ))}
          </ul>
        )}
      </div>

      <DocumentsDialog open={addingTo !== null} collection={addingTo} onClose={() => setAddingTo(null)} />
      <RenameDialog collection={renaming} onClose={() => setRenaming(null)} />
      <ConfirmDelete
        title={deleting ? 'Delete collection' : null}
        body={deleting ? deleteCollectionText(deleting.name, deleting.file_count) : ''}
        onConfirm={removeCollection}
        onClose={() => setDeleting(null)}
      />
      <ConfirmDelete
        title={deletingFile ? 'Delete file' : null}
        body={deletingFile ? deleteFileText(deletingFile.file_name) : ''}
        onConfirm={removeFile}
        onClose={() => setDeletingFile(null)}
      />
    </section>
  );
}
