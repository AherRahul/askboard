import { ShieldCheck } from 'lucide-react';
import { ReactElement } from 'react';

/**
 * "Loading Workspace" (plan 00, 3.4): a ring spinner around a shield in a highlight circle, the title,
 * a grey line and a thin progress bar that fills from the left.
 */
export default function BootScreen(): ReactElement {
  return (
    <div className="grid min-h-dvh place-items-center bg-gray-50 px-6" role="status" aria-live="polite">
      <div className="flex flex-col items-center text-center">
        <div className="relative grid h-20 w-20 place-items-center">
          <span className="absolute inset-0 rounded-full border-4 border-blue-100" />
          <span className="absolute inset-0 animate-spin rounded-full border-4 border-transparent border-t-blue-600" />
          <span className="grid h-11 w-11 place-items-center rounded-full bg-highlight/60">
            <ShieldCheck className="h-5 w-5 text-blue-800" aria-hidden />
          </span>
        </div>
        <p className="mt-5 font-display text-lg font-bold text-gray-900">Loading Workspace</p>
        <p className="mt-1 text-sm text-gray-500">Connecting to secure data connections...</p>
        <div className="mt-4 h-1 w-40 overflow-hidden rounded-full bg-gray-200">
          <div className="dv-boot-bar h-full rounded-full bg-blue-600" />
        </div>
      </div>
    </div>
  );
}
