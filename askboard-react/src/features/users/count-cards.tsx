/**
 * The four count cards above a list (Team & roles, Roles): a label, a number, an icon chip; the card
 * matching the current filter has a brand border, and clicking one picks that filter.
 */
import clsx from 'clsx';
import { LucideIcon } from 'lucide-react';
import { ReactElement } from 'react';
import { Skeleton } from '../../shared/ui/spinner';

const labelClass = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';

export function CountCards<K extends string>({
  cards,
  counts,
  active,
  onPick
}: {
  cards: { chip: K; key: string; label: string; icon: LucideIcon }[];
  counts: Record<string, number> | null;
  active: K;
  onPick: (chip: K) => void;
}): ReactElement {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {cards.map((card) => {
        const selected = active === card.chip;
        const Icon = card.icon;
        return (
          <button
            key={card.key}
            type="button"
            aria-pressed={selected}
            onClick={() => onPick(card.chip)}
            className={clsx(
              'flex items-center justify-between gap-3 rounded-2xl border bg-white p-4 text-left transition-colors sm:p-5',
              selected ? 'border-blue-600 ring-1 ring-blue-600' : 'border-gray-200 hover:border-gray-300'
            )}
          >
            <span className="min-w-0">
              <span className={clsx(labelClass, 'block truncate')}>{card.label}</span>
              {counts === null ? (
                <Skeleton className="mt-2 h-7 w-10" />
              ) : (
                <span className="mt-1 block text-2xl font-extrabold text-gray-900">
                  {(counts[card.key] ?? 0).toLocaleString()}
                </span>
              )}
            </span>
            <span className="hidden h-11 w-11 flex-none place-items-center rounded-xl bg-blue-50 text-blue-600 sm:grid">
              <Icon className="h-5 w-5" aria-hidden />
            </span>
          </button>
        );
      })}
    </div>
  );
}
