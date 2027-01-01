/**
 * "Sources" under an answer's "Sources and steps" (plan 13, 3.12): each passage the answer's document searches
 * returned, as the file name, the page and a two-line quote. A source opens the original at that page in a new tab
 * (`GET /documents/files/{id}/content#page=3`).
 */
import { FileText } from 'lucide-react';
import { ReactElement } from 'react';
import { contentHref, IPassage, pageLabel } from './documents-logic';

export default function DocumentSources({ passages }: { passages: IPassage[] }): ReactElement {
  return (
    <div className="min-w-0 py-2.5">
      <p className="text-xs font-bold tracking-wide text-gray-500 uppercase">Sources</p>
      <ul className="mt-1.5 space-y-1">
        {passages.map((passage) => (
          <li key={`${passage.file_id}:${passage.page}:${passage.quote}`} className="min-w-0">
            <a
              href={contentHref(passage.file_id, passage.page)}
              target="_blank"
              rel="noreferrer"
              className="group flex min-w-0 items-start gap-2.5 rounded-md px-1.5 py-1.5 hover:bg-gray-50"
            >
              <FileText className="mt-0.5 h-4 w-4 flex-none text-gray-500" aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="flex min-w-0 items-baseline gap-2 text-sm">
                  <span className="min-w-0 truncate font-medium text-gray-900 group-hover:text-blue-700 group-hover:underline">
                    {passage.file_name}
                  </span>
                  <span className="flex-none text-gray-500">{pageLabel(passage.page)}</span>
                </span>
                <span className="mt-0.5 line-clamp-2 text-[0.8125rem] leading-snug text-gray-600">{passage.quote}</span>
              </span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
