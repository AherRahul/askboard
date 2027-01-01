/**
 * Small pieces every Sources surface shares: the type icon (from the registry's `icon` name), the
 * tinted icon tile, and the status badge (plan 01, 3.4 and 3.11).
 */
import clsx from 'clsx';
import { Braces, Database, FileSpreadsheet, FileText, LucideIcon, Server, Sheet } from 'lucide-react';
import { ReactElement } from 'react';
import { STATUS_LABEL, Status } from './databases-logic';

const ICONS: Record<string, LucideIcon> = {
  server: Server,
  database: Database,
  'file-spreadsheet': FileSpreadsheet,
  sheet: Sheet,
  'file-text': FileText,
  // MongoDB: a document database keeps JSON-like documents, so curly braces rather than a third-party logo
  braces: Braces
};

function typeIcon(name: string | undefined): LucideIcon {
  return (name && ICONS[name]) || Database;
}

/** The type's bare icon (the table's SOURCE column). */
export function TypeIcon({ icon, className }: { icon: string | undefined; className?: string }): ReactElement {
  const Icon = typeIcon(icon);
  return <Icon className={className} aria-hidden />;
}

/** The brand icon on a light tint: 36 px in the picker, 40 px on cards and the form header. */
export function IconTile({ icon, size = 'md' }: { icon: string | undefined; size?: 'sm' | 'md' | 'lg' }): ReactElement {
  const Icon = typeIcon(icon);
  return (
    <span
      className={clsx(
        'grid flex-none place-items-center rounded-lg bg-blue-50 text-blue-600',
        size === 'sm' && 'h-9 w-9',
        size === 'md' && 'h-10 w-10',
        size === 'lg' && 'h-11 w-11'
      )}
    >
      <Icon className={size === 'sm' ? 'h-4 w-4' : 'h-5 w-5'} aria-hidden />
    </span>
  );
}

const BADGE: Record<Status, string> = {
  untested: 'border-gray-200 bg-gray-100 text-gray-600',
  connected: 'border-green-200 bg-green-100 text-green-800',
  error: 'border-red-200 bg-red-100 text-red-700'
};

const DOT: Record<Status, string> = { untested: 'bg-gray-500', connected: 'bg-green-500', error: 'bg-red-600' };

/** "NOT TESTED", "CONNECTED", "ERROR": the word carries the meaning, the colour only backs it up. */
export function StatusBadge({ status, wide = false }: { status: Status; wide?: boolean }): ReactElement {
  return (
    <span
      className={clsx(
        'inline-flex flex-none items-center gap-1.5 rounded-full border text-[0.65625rem] font-bold tracking-wide whitespace-nowrap',
        wide ? 'px-3 py-1' : 'px-2 py-0.5',
        BADGE[status]
      )}
    >
      <span className={clsx('h-1.5 w-1.5 rounded-full', DOT[status])} aria-hidden />
      {STATUS_LABEL[status]}
    </span>
  );
}
