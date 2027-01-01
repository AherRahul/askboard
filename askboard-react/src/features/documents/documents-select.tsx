/**
 * Ask AI's "Documents" select in the conversation header (plan 13, 3.12), next to the scope select. It shows
 * only when `GET /documents/searchable` lists at least one collection. Its menu lists the collections with a box
 * each and their ready files indented under them; "None" is the default. The button reads "Documents (2)" with two
 * files chosen. Each change is saved on the conversation at once by the caller (`PATCH` with `document_ids`).
 */
import clsx from 'clsx';
import { Check, ChevronDown, FileText } from 'lucide-react';
import { ReactElement, useId } from 'react';
import { Checkbox } from '../../shared/ui/controls';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { useSearchable } from './documents-api';
import {
  collectionCheck,
  documentsLabel,
  NEVER_CHARTS,
  stillListed,
  toggleCollection,
  toggleFile
} from './documents-logic';

interface IDocumentsSelectProps {
  chosen: number[];
  disabled: boolean;
  onChange: (documentIds: number[]) => void;
}

export default function DocumentsSelect({ chosen, disabled, onChange }: IDocumentsSelectProps): ReactElement | null {
  const searchable = useSearchable(true);
  const prefix = useId();
  const collections = searchable.data ?? [];
  if (collections.length === 0) return null;
  const picked = stillListed(chosen, collections);

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          disabled={disabled}
          className={clsx(
            'inline-flex h-9 items-center gap-1.5 rounded-md border bg-white px-2.5 text-sm hover:bg-gray-50 disabled:opacity-60',
            picked.length > 0 ? 'border-blue-600 text-blue-700' : 'border-gray-300 text-gray-700'
          )}
        >
          <FileText className="h-4 w-4" aria-hidden />
          {/* Icon only on phones, so the header's controls fit one row; screen readers still hear the label. */}
          <span className="sr-only sm:not-sr-only">{documentsLabel(picked.length)}</span>
          <ChevronDown className="h-3.5 w-3.5 text-gray-500" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-80 p-0">
        <div className="border-b border-gray-200 px-4 py-3">
          <p className="text-sm font-bold text-gray-900">Documents</p>
          <p className="mt-0.5 text-xs leading-relaxed text-gray-500">
            Ask AI searches the chosen files when a question is about them. {NEVER_CHARTS}
          </p>
        </div>
        <div className="max-h-80 overflow-y-auto p-1.5">
          <button
            type="button"
            onClick={() => onChange([])}
            disabled={disabled}
            className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm text-gray-800 hover:bg-gray-100"
          >
            <span className="grid h-5 w-5 flex-none place-items-center">
              {picked.length === 0 && <Check className="h-4 w-4 text-blue-600" aria-hidden />}
            </span>
            None
          </button>
          {collections.map((collection, index) => (
            <div
              key={collection.collection_id}
              role="group"
              aria-label={collection.name}
              className="mt-1 border-t border-gray-100 pt-1"
            >
              <div className="rounded-md px-2.5 py-2 hover:bg-gray-50">
                <Checkbox
                  id={`${prefix}-c${index}`}
                  checked={collectionCheck(picked, collection) === 'all'}
                  disabled={disabled}
                  onChange={() => onChange(toggleCollection(picked, collection))}
                >
                  <span className="font-semibold text-gray-900">{collection.name}</span>
                </Checkbox>
              </div>
              <ul>
                {collection.files.map((file) => (
                  <li key={file.id} className="rounded-md py-1.5 pr-2.5 pl-9 hover:bg-gray-50">
                    <Checkbox
                      id={`${prefix}-f${file.id}`}
                      checked={picked.includes(file.id)}
                      disabled={disabled}
                      onChange={() => onChange(toggleFile(picked, file.id))}
                    >
                      <span className="break-all">{file.file_name}</span>
                    </Checkbox>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}
