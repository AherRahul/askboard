/**
 * The "Documents for Ask AI" dialog (plan 13, 3.11; plan 01, 3.10). Step 1 names the collection and creates it
 * (`POST /documents/collections`); step 2, "Add files to {name}", takes PDF, text and Markdown files by drop or
 * browse, lists them with their size and any refusal, and uploads them one at a time with a bar each. When every
 * upload went through the dialog closes with "{n} files added. Indexing has started."; refusals stay listed. "Add
 * files" on a collection card opens step 2 directly.
 */
import clsx from 'clsx';
import { Check, FileText, Upload, X } from 'lucide-react';
import { DragEvent, KeyboardEvent, ReactElement, useId, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldLabel } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { formatBytes } from '../databases/databases-logic';
import { createCollection, refreshDocuments, uploadDocument } from './documents-api';
import {
  ACCEPT,
  addChosen,
  addedMessage,
  DIALOG_DESCRIPTION,
  DROP_HEADLINE,
  IChosenFile,
  MAX_FILE_MB,
  uploadable,
  uploadLabel
} from './documents-logic';

interface ITarget {
  id: number;
  name: string;
}

interface IDocumentsDialogProps {
  open: boolean;
  /** "Add files" on a card: open at step 2 for this collection. */
  collection?: ITarget | null;
  onClose: () => void;
}

// ── Step 2: the drop zone and the chosen files ──────────────────────────────────────────────────

function FilesDrop({ onFiles, disabled }: { onFiles: (files: File[]) => void; disabled: boolean }): ReactElement {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const open = (): void => {
    if (!disabled) inputRef.current?.click();
  };
  const onDrop = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setOver(false);
    if (!disabled) onFiles(Array.from(event.dataTransfer.files));
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      open();
    }
  };
  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-label={DROP_HEADLINE}
      aria-disabled={disabled || undefined}
      onClick={open}
      onKeyDown={onKeyDown}
      onDragOver={(event) => {
        event.preventDefault();
        if (!disabled) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      className={clsx(
        'flex min-h-[7.5rem] w-full flex-col items-center justify-center rounded-xl border border-dashed px-4 py-5 text-center transition-colors',
        disabled ? 'cursor-not-allowed opacity-70' : 'cursor-pointer',
        over ? 'border-blue-600 bg-blue-50' : 'border-gray-300 bg-white hover:border-blue-400'
      )}
    >
      <Upload className={clsx('h-6 w-6', over ? 'text-blue-600' : 'text-gray-500')} aria-hidden />
      <p className="mt-2 text-sm font-bold text-gray-900">
        Drop PDF, text or Markdown files here, or <span className="text-blue-600 underline">browse</span>
      </p>
      <p className="mt-1 text-xs text-gray-500">Up to {MAX_FILE_MB} MB each. Several at once is fine.</p>
      <input
        ref={inputRef}
        type="file"
        multiple
        hidden
        accept={ACCEPT}
        onChange={(event) => {
          onFiles(Array.from(event.target.files ?? []));
          event.target.value = '';
        }}
      />
    </div>
  );
}

function ChosenRow({
  item,
  onRemove,
  locked
}: {
  item: IChosenFile;
  onRemove: () => void;
  locked: boolean;
}): ReactElement {
  const percent = Math.round(item.progress * 100);
  return (
    <li className="min-w-0 py-2.5">
      <div className="flex min-w-0 items-center gap-3">
        <FileText
          className={clsx('h-5 w-5 flex-none', item.state === 'failed' ? 'text-red-600' : 'text-blue-600')}
          aria-hidden
        />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-gray-900">{item.file.name}</p>
          <p className="text-xs text-gray-500">{formatBytes(item.file.size)}</p>
        </div>
        {item.state === 'done' ? (
          <Check className="h-4 w-4 flex-none text-blue-600" aria-label="Uploaded" />
        ) : (
          item.state !== 'uploading' &&
          !locked && (
            <button
              type="button"
              aria-label={`Remove ${item.file.name}`}
              onClick={onRemove}
              className="grid h-7 w-7 flex-none place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
            >
              <X className="h-4 w-4" />
            </button>
          )
        )}
      </div>
      {item.state === 'uploading' && (
        <div
          className="mt-2 h-1.5 overflow-hidden rounded-full bg-gray-100"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-label={`Uploading ${item.file.name}`}
        >
          <div className="h-full rounded-full bg-blue-600 transition-[width]" style={{ width: `${percent}%` }} />
        </div>
      )}
      {item.error && (
        <p role="alert" className="mt-1 text-[0.8125rem] text-red-600">
          {item.error}
        </p>
      )}
    </li>
  );
}

// ── The dialog ──────────────────────────────────────────────────────────────────────────────────

export default function DocumentsDialog({ open, collection = null, onClose }: IDocumentsDialogProps): ReactElement {
  const queryClient = useQueryClient();
  const [created, setCreated] = useState<ITarget | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [nameError, setNameError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [chosen, setChosen] = useState<IChosenFile[]>([]);
  const [uploading, setUploading] = useState(false);
  const nameId = useId();
  const nameErrorId = useId();
  const descriptionId = useId();

  const target = created ?? collection;
  const ready = uploadable(chosen);

  const close = (): void => {
    if (uploading) return;
    setCreated(null);
    setName('');
    setDescription('');
    setNameError(null);
    setChosen([]);
    onClose();
  };

  const create = async (): Promise<void> => {
    setCreating(true);
    setNameError(null);
    try {
      const made = await createCollection({ name: name.trim(), description: description.trim() });
      setCreated({ id: made.id, name: made.name });
      void refreshDocuments(queryClient);
    } catch (error) {
      if (error instanceof ApiError && (error.code === 'name_taken' || error.fields.name))
        setNameError(error.fields.name ?? error.message);
      else toast.error(error);
    } finally {
      setCreating(false);
    }
  };

  const patchItem = (key: string, change: Partial<IChosenFile>): void =>
    setChosen((list) => list.map((item) => (item.key === key ? { ...item, ...change } : item)));

  const upload = async (): Promise<void> => {
    if (!target) return;
    setUploading(true);
    let added = 0;
    let refused = 0;
    for (const item of ready) {
      patchItem(item.key, { state: 'uploading', progress: 0, error: null });
      try {
        const reply = await uploadDocument(target.id, item.file, (progress) => patchItem(item.key, { progress }));
        if (reply.files.length > 0) {
          added += 1;
          patchItem(item.key, { state: 'done', progress: 1 });
        } else {
          refused += 1;
          patchItem(item.key, { state: 'failed', error: reply.rejected[0]?.reason ?? "This file couldn't be added." });
        }
      } catch (error) {
        refused += 1;
        patchItem(item.key, { state: 'failed', error: error instanceof Error ? error.message : String(error) });
      }
    }
    setUploading(false);
    if (added > 0) {
      toast.success(addedMessage(added));
      void refreshDocuments(queryClient);
    }
    if (refused === 0) {
      setCreated(null);
      setName('');
      setDescription('');
      setChosen([]);
      onClose();
    } else {
      // Keep only what still needs attention: the refusals.
      setChosen((list) => list.filter((item) => item.state !== 'done'));
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !next && close()}>
      {target ? (
        <DialogContent
          title={`Add files to ${target.name}`}
          description="PDF, text or Markdown files. Ask AI can answer from them once they're indexed."
        >
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-6 pt-5">
            <FilesDrop onFiles={(files) => setChosen((list) => addChosen(list, files))} disabled={uploading} />
            {chosen.length > 0 && (
              <ul className="divide-y divide-gray-100" aria-label="Chosen files">
                {chosen.map((item) => (
                  <ChosenRow
                    key={item.key}
                    item={item}
                    locked={uploading}
                    onRemove={() => setChosen((list) => list.filter((other) => other.key !== item.key))}
                  />
                ))}
              </ul>
            )}
          </div>
          <div className="flex flex-none justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="soft" onClick={close} disabled={uploading}>
              {created ? 'Skip for now' : 'Cancel'}
            </Button>
            <Button onClick={() => void upload()} disabled={ready.length === 0 || uploading} loading={uploading}>
              {uploadLabel(ready.length)}
            </Button>
          </div>
        </DialogContent>
      ) : (
        <DialogContent title="Documents for Ask AI" description={DIALOG_DESCRIPTION}>
          <form
            className="flex min-h-0 flex-1 flex-col"
            onSubmit={(event) => {
              event.preventDefault();
              if (name.trim() && !creating) void create();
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
                  placeholder="HR policies"
                  value={name}
                  aria-invalid={nameError ? true : undefined}
                  aria-describedby={nameError ? nameErrorId : undefined}
                  onChange={(event) => {
                    setName(event.target.value);
                    setNameError(null);
                  }}
                  className="h-10 w-full text-sm"
                />
                <FieldError id={nameErrorId}>{nameError}</FieldError>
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
              <Button type="button" variant="soft" onClick={close}>
                Cancel
              </Button>
              <Button type="submit" disabled={!name.trim() || creating} loading={creating}>
                Create and add files
              </Button>
            </div>
          </form>
        </DialogContent>
      )}
    </Dialog>
  );
}
