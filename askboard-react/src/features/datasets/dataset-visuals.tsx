/**
 * Small pieces the Datasets pages share: the icon tile (3.4, 3.14), the status badge (3.4.1) and the
 * small uppercase label style.
 */
import clsx from 'clsx';
import { Cloud, LucideIcon, Table2 } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { Tooltip } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { Kind, Status, STATUS_LABELS } from './datasets-logic';

export const LABEL = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';

/** Physical: a white table icon on solid brand; virtual and Python: a brand cloud on a light tile. */
export function DatasetIcon({ kind, size = 'sm' }: { kind: Kind; size?: 'sm' | 'lg' }): ReactElement {
  const Icon = kind === 'table' ? Table2 : Cloud;
  return (
    <span
      aria-hidden
      className={clsx(
        'grid flex-none place-items-center',
        size === 'lg' ? 'h-11 w-11 rounded-xl' : 'h-8 w-8 rounded-lg',
        kind === 'table' ? 'bg-blue-600 text-white' : 'bg-blue-50 text-blue-600'
      )}
    >
      <Icon className={size === 'lg' ? 'h-5 w-5' : 'h-4 w-4'} />
    </span>
  );
}

const BADGE: Record<Status, string> = {
  synced: 'bg-green-50 text-green-700',
  importing: 'bg-blue-50 text-blue-700',
  failed: 'bg-red-50 text-red-700',
  changed: 'bg-amber-50 text-amber-700',
  no_connection: 'bg-gray-100 text-gray-600'
};

const DOT: Record<Status, string> = {
  synced: 'bg-green-500',
  importing: '',
  failed: 'bg-red-500',
  changed: 'bg-amber-500',
  no_connection: 'bg-gray-400'
};

/** "● Synced"; an import that failed shows its error as a tooltip. */
export function StatusBadge({ status, error }: { status: Status; error?: string | null }): ReactElement {
  const badge = (
    <span
      className={clsx(
        'inline-flex h-6 flex-none items-center gap-1.5 rounded-full px-2.5 text-xs font-semibold whitespace-nowrap',
        BADGE[status]
      )}
    >
      {status === 'importing' ? (
        <Spinner className="h-3 w-3" />
      ) : (
        <span aria-hidden className={clsx('h-1.5 w-1.5 rounded-full', DOT[status])} />
      )}
      {STATUS_LABELS[status]}
    </span>
  );
  if (status === 'failed' && error) {
    return (
      <Tooltip label={<span className="block max-w-[20rem]">{error}</span>} side="top">
        {badge}
      </Tooltip>
    );
  }
  return badge;
}

/**
 * One of a pair of option cards (Table / SQL query, Direct query / Import query): an icon, a bold
 * title and a grey line. Selected: brand border and a light brand fill. The pair sits in a radiogroup.
 */
export function ChoiceCard({
  icon: Icon,
  title,
  description,
  selected,
  onSelect,
  disabled = false,
  iconClass,
  radio = false
}: {
  icon: LucideIcon;
  title: string;
  description: ReactNode;
  selected: boolean;
  onSelect: () => void;
  disabled?: boolean;
  /** The Save Dataset dialog's orange zap. */
  iconClass?: string;
  /** Draw a round radio at the right (the Save Dataset dialog). */
  radio?: boolean;
}): ReactElement {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      disabled={disabled}
      onClick={onSelect}
      className={clsx(
        'flex min-w-0 items-start gap-3 rounded-xl border p-4 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60',
        selected
          ? 'border-blue-600 bg-blue-50/60 ring-1 ring-blue-600'
          : 'border-gray-200 bg-white enabled:hover:border-gray-300'
      )}
    >
      <Icon
        className={clsx('mt-0.5 h-5 w-5 flex-none', iconClass ?? (selected ? 'text-blue-600' : 'text-gray-500'))}
        aria-hidden
      />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-bold text-gray-900">{title}</span>
        <span className="mt-0.5 block text-[0.8125rem] leading-snug text-gray-500">{description}</span>
      </span>
      {radio && (
        <span
          aria-hidden
          className={clsx(
            'mt-0.5 grid h-4.5 w-4.5 flex-none place-items-center rounded-full border-2',
            selected ? 'border-blue-600' : 'border-gray-300'
          )}
        >
          {selected && <span className="h-2 w-2 rounded-full bg-blue-600" />}
        </span>
      )}
    </button>
  );
}
