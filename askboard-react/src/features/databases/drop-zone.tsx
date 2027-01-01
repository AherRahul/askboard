/**
 * The file drop zone of the file connectors (plan 01, 3.18): idle, drag over, file chosen, uploading,
 * and the refusals (wrong extension; the server adds wrong content and too large). In the edit dialog
 * it starts with the saved file's name and takes a new file to replace the data.
 */
import clsx from 'clsx';
import { FileSpreadsheet, Upload, X } from 'lucide-react';
import { DragEvent, KeyboardEvent, ReactElement, useId, useRef, useState } from 'react';
import {
  ConnectionType,
  dropZoneHeadline,
  formatBytes,
  hasAcceptedExtension,
  wrongExtensionMessage
} from './databases-logic';

export const DROP_HELP =
  'We store the uploaded file with your workspace. File connections never open paths on the server.';

interface IDropZoneProps {
  type: ConnectionType;
  file: File | null;
  /** The saved file of the connection being edited. */
  savedFileName?: string | null;
  onFile: (file: File | null) => void;
  /** A refusal to show in red (the server's message, or the wrong-extension one from here). */
  error?: string;
  /** 0 to 1 while the file uploads. */
  progress: number | null;
  disabled?: boolean;
}

export default function DropZone({
  type,
  file,
  savedFileName,
  onFile,
  error,
  progress,
  disabled = false
}: IDropZoneProps): ReactElement {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const helpId = useId();
  const shownError = localError ?? error;

  const take = (files: FileList | null): void => {
    const chosen = files?.[0];
    if (!chosen) return;
    // Several dropped files: the first one counts.
    if (!hasAcceptedExtension(chosen.name, type.extensions)) {
      setLocalError(wrongExtensionMessage(type.extensions));
      return;
    }
    setLocalError(null);
    onFile(chosen);
  };

  const open = (): void => {
    if (!disabled) inputRef.current?.click();
  };

  const onDrop = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setOver(false);
    if (!disabled) take(event.dataTransfer.files);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      open();
    }
  };

  const shownName = file?.name ?? savedFileName ?? null;
  const uploading = progress !== null;

  return (
    <div>
      <p className="mb-1.5 text-sm font-medium text-gray-900">File</p>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-label={shownName ? `File ${shownName}. Choose another file` : dropZoneHeadline(type.label)}
        aria-describedby={helpId}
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
          'flex min-h-[8.25rem] w-full flex-col items-center justify-center rounded-xl border border-dashed px-4 py-5 text-center transition-colors',
          disabled ? 'cursor-not-allowed opacity-70' : 'cursor-pointer',
          shownError
            ? 'border-red-500 bg-red-100/30'
            : over
              ? 'border-blue-600 bg-blue-50'
              : 'border-gray-300 bg-white hover:border-blue-400'
        )}
      >
        {uploading ? (
          <div className="w-full max-w-sm">
            <p className="text-sm font-bold text-gray-900">Uploading {Math.round((progress ?? 0) * 100)}%</p>
            <div
              className="mt-3 h-1.5 overflow-hidden rounded-full bg-gray-100"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round((progress ?? 0) * 100)}
              aria-label="Upload progress"
            >
              <div
                className="h-full rounded-full bg-blue-600 transition-[width]"
                style={{ width: `${Math.round((progress ?? 0) * 100)}%` }}
              />
            </div>
          </div>
        ) : over ? (
          <>
            <Upload className="h-6 w-6 text-blue-600" aria-hidden />
            <p className="mt-2 text-sm font-bold text-blue-700">Drop to upload</p>
          </>
        ) : shownName ? (
          <div className="flex w-full max-w-md items-center gap-3 rounded-lg border border-gray-200 bg-gray-50 px-3 py-2.5 text-left">
            <FileSpreadsheet className="h-5 w-5 flex-none text-blue-600" aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-gray-900">{shownName}</p>
              <p className="text-xs text-gray-500">{file ? formatBytes(file.size) : 'Saved file'}</p>
            </div>
            <span className="text-sm font-semibold text-blue-600">Replace</span>
            {file && (
              <button
                type="button"
                aria-label="Remove the file"
                onClick={(event) => {
                  event.stopPropagation();
                  setLocalError(null);
                  onFile(null);
                }}
                className="grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-200 hover:text-gray-900"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
        ) : (
          <>
            <Upload className="h-6 w-6 text-gray-500" aria-hidden />
            <p className="mt-2 text-sm font-bold text-gray-900">{dropZoneHeadline(type.label)}</p>
          </>
        )}
      </div>
      <p
        id={helpId}
        role={shownError ? 'alert' : undefined}
        className={clsx('mt-1.5 text-[0.8125rem] leading-snug', shownError ? 'text-red-600' : 'text-gray-500')}
      >
        {shownError ?? DROP_HELP}
      </p>
      <input
        ref={inputRef}
        type="file"
        hidden
        accept={type.extensions.join(',')}
        onChange={(event) => {
          take(event.target.files);
          event.target.value = '';
        }}
      />
    </div>
  );
}
