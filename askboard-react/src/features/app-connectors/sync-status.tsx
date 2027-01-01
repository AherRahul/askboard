/**
 * An app connection's copy on its card and table row (plan 13, 3.14 and 3.15): "Updating..." with a spinner,
 * "{n} tables · {rows} rows · updated {time ago}", "Update failed: {reason}" in red (the last good copy is kept),
 * or for the Tally program "Waiting for the Tally program" and then "Last sent {time ago}". Under it, in amber,
 * which MongoDB collections the last copy holds only part of.
 */
import clsx from 'clsx';
import { CircleAlert, RefreshCw, TriangleAlert } from 'lucide-react';
import { ReactElement } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { SyncState, cutShortNote, syncLine } from './app-connectors-logic';

const TONE = {
  busy: 'text-blue-700',
  ok: 'text-gray-600',
  error: 'text-red-700',
  muted: 'text-gray-500'
} as const;

const LINE = 'flex min-w-0 items-start gap-1.5 text-[0.78125rem] leading-snug';

export default function SyncStatus({
  sync,
  now,
  className
}: {
  sync: SyncState | null | undefined;
  now: number;
  className?: string;
}): ReactElement | null {
  const line = syncLine(sync, now);
  if (!line) return null;
  const cut = cutShortNote(sync);
  const status = (
    <p aria-live="polite" className={clsx(LINE, TONE[line.tone], !cut && className)} title={line.text}>
      {line.tone === 'busy' ? (
        <Spinner className="mt-px h-3.5 w-3.5 flex-none" />
      ) : line.tone === 'error' ? (
        <CircleAlert className="mt-px h-3.5 w-3.5 flex-none" aria-hidden />
      ) : (
        <RefreshCw className="mt-px h-3.5 w-3.5 flex-none" aria-hidden />
      )}
      <span className={clsx(line.tone === 'error' ? 'line-clamp-2' : 'truncate')}>{line.text}</span>
    </p>
  );
  if (!cut) return status;
  // The wrapper takes the caller's spacing so the two lines sit together as one block
  return (
    <div className={clsx('flex min-w-0 flex-col gap-1', className)}>
      {status}
      <p className={clsx(LINE, 'text-amber-700')} title={cut.detail}>
        <TriangleAlert className="mt-px h-3.5 w-3.5 flex-none" aria-hidden />
        {/* three lines: on a card one collection's sentence needs them, and the tooltip has the rest */}
        <span className="line-clamp-3">{cut.text}</span>
      </p>
    </div>
  );
}
