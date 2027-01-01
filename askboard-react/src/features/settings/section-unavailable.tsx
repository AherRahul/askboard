/**
 * A settings section you can't open (plan 07, 3.22): the frame renders as usual (no section link highlighted for
 * an address that isn't a section) and the right column shows this light red card.
 */
import { TriangleAlert } from 'lucide-react';
import { ReactElement } from 'react';

export default function SectionUnavailable(): ReactElement {
  return (
    <div role="alert" className="flex items-center gap-3 rounded-2xl border border-red-200 bg-red-50 px-5 py-4">
      <TriangleAlert className="h-5 w-5 flex-none text-red-600" aria-hidden />
      <p className="text-sm font-semibold text-red-700">This section isn&apos;t available to you.</p>
    </div>
  );
}
