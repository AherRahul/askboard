/**
 * "Choose Visualization", the chart type picker (plan 04, 3.2).
 *
 * A wide modal: categories with counts on the left ("All charts" 35, "Featured" 9, then the nine
 * categories), the type cards on the right (three per row, an illustration, a FEATURED badge, the name and
 * the description), and a footer naming the selection with Cancel and Select. "All charts" shows one
 * section per category with "View all"; a search filters every card by name and description. Table is
 * preselected from the Charts page; from the editor, the current type. Double-click picks and confirms.
 */
import clsx from 'clsx';
import { CheckCircle2, Search } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { ChartIllustration } from './chart-illustrations';
import type { ChartType } from './charts-api';

const ALL = 'All charts';
const FEATURED = 'Featured';

function matches(type: ChartType, text: string): boolean {
  const needle = text.trim().toLowerCase();
  return !needle || type.name.toLowerCase().includes(needle) || type.description.toLowerCase().includes(needle);
}

function TypeCard({
  type,
  selected,
  onPick,
  onConfirm
}: {
  type: ChartType;
  selected: boolean;
  onPick: () => void;
  onConfirm: () => void;
}): ReactElement {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onPick}
      onDoubleClick={onConfirm}
      className={clsx(
        'relative flex min-w-0 flex-col overflow-hidden rounded-xl border bg-white text-left transition-colors',
        selected ? 'border-blue-600 ring-1 ring-blue-600' : 'border-gray-200 hover:border-blue-300'
      )}
    >
      <span className="relative block h-[6.25rem] bg-gray-50 px-6 py-3">
        <ChartIllustration type={type.key} />
        {type.featured && (
          <span className="absolute top-2 left-2 rounded bg-blue-600 px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wide text-white">
            FEATURED
          </span>
        )}
        {selected && <CheckCircle2 className="absolute top-2 right-2 h-5 w-5 fill-blue-600 text-white" aria-hidden />}
      </span>
      <span className="block px-3.5 pt-2.5 pb-3">
        <span className="block text-sm font-bold text-gray-900">{type.name}</span>
        <span className="mt-0.5 line-clamp-2 block text-xs leading-snug text-gray-500">{type.description}</span>
      </span>
    </button>
  );
}

export default function ChartPicker({
  open,
  types,
  initial = 'table',
  onClose,
  onSelect
}: {
  open: boolean;
  types: ChartType[];
  initial?: string;
  onClose: () => void;
  onSelect: (key: string) => void;
}): ReactElement {
  const [category, setCategory] = useState(ALL);
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState(initial);

  // Each opening starts fresh, with the given type picked.
  useEffect(() => {
    if (open) {
      setCategory(ALL);
      setSearch('');
      setSelected(initial);
    }
  }, [open, initial]);

  const categories = useMemo(() => {
    const names: string[] = [];
    for (const type of types) if (!names.includes(type.category)) names.push(type.category);
    return names;
  }, [types]);

  const rows = [
    { name: ALL, count: types.length },
    { name: FEATURED, count: types.filter((type) => type.featured).length },
    ...categories.map((name) => ({ name, count: types.filter((type) => type.category === name).length }))
  ];

  const chosen = types.find((type) => type.key === selected);
  const confirm = (key: string): void => {
    onSelect(key);
    onClose();
  };
  const card = (type: ChartType): ReactElement => (
    <TypeCard
      key={type.key}
      type={type}
      selected={type.key === selected}
      onPick={() => setSelected(type.key)}
      onConfirm={() => confirm(type.key)}
    />
  );

  let body: ReactElement;
  if (search.trim()) {
    const found = types.filter((type) => matches(type, search));
    body =
      found.length === 0 ? (
        <p className="py-16 text-center text-sm text-gray-500">No chart types match &quot;{search.trim()}&quot;.</p>
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">{found.map(card)}</div>
      );
  } else if (category === ALL) {
    body = (
      <div className="space-y-6">
        {categories.map((name) => (
          <section key={name} aria-label={name}>
            <div className="mb-2.5 flex items-center justify-between">
              <h3 className="text-sm font-bold text-gray-900">{name}</h3>
              <button
                type="button"
                onClick={() => setCategory(name)}
                className="text-xs font-semibold text-blue-600 hover:text-blue-700"
              >
                View all
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
              {types.filter((type) => type.category === name).map(card)}
            </div>
          </section>
        ))}
      </div>
    );
  } else {
    const shown = types.filter((type) => (category === FEATURED ? type.featured : type.category === category));
    body = (
      <section aria-label={category}>
        <h3 className="mb-2.5 text-sm font-bold text-gray-900">{category}</h3>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">{shown.map(card)}</div>
      </section>
    );
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title="Choose Visualization"
        bare
        width="max-w-[60rem]"
        className="h-[min(46rem,calc(100dvh-2rem))]"
      >
        <header className="flex flex-none flex-wrap items-center gap-4 border-b border-gray-200 px-6 py-4 pr-14">
          <div className="min-w-0 flex-1">
            <DialogTitle className="text-lg font-bold text-gray-900">Choose Visualization</DialogTitle>
            <DialogDescription className="mt-0.5 text-sm text-gray-500">
              Pick the kind of chart you want to build.
            </DialogDescription>
          </div>
          <div className="relative w-full sm:w-[16rem]">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search visualization types"
              placeholder="Search visualization types..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-9 w-full !pl-9 text-sm"
            />
          </div>
        </header>

        <div className="flex min-h-0 flex-1">
          <nav aria-label="Categories" className="w-[12.5rem] flex-none overflow-y-auto border-r border-gray-200 p-3">
            {rows.map((row) => {
              const active = !search.trim() && category === row.name;
              return (
                <button
                  key={row.name}
                  type="button"
                  aria-current={active || undefined}
                  onClick={() => {
                    setSearch('');
                    setCategory(row.name);
                  }}
                  className={clsx(
                    'flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm transition-colors',
                    active ? 'bg-blue-50 font-semibold text-blue-700' : 'text-gray-700 hover:bg-gray-50'
                  )}
                >
                  <span className="truncate">{row.name}</span>
                  <span className={clsx('text-xs', active ? 'text-blue-700' : 'text-gray-500')}>{row.count}</span>
                </button>
              );
            })}
          </nav>
          <div role="radiogroup" aria-label="Chart types" className="min-w-0 flex-1 overflow-y-auto p-5">
            {body}
          </div>
        </div>

        <footer className="flex flex-none flex-wrap items-center gap-4 border-t border-gray-200 px-6 py-3.5">
          <p className="min-w-0 flex-1 truncate text-sm text-gray-600">
            {chosen ? (
              <>
                <span className="mr-2 text-gray-500">1 Selected</span>
                <span className="font-bold text-gray-900">{chosen.name}</span>
                <span className="ml-2 text-gray-500">{chosen.description}</span>
              </>
            ) : (
              'Nothing selected'
            )}
          </p>
          <div className="flex gap-2">
            <Button variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button disabled={!chosen} onClick={() => chosen && confirm(chosen.key)}>
              Select
            </Button>
          </div>
        </footer>
      </DialogContent>
    </Dialog>
  );
}
