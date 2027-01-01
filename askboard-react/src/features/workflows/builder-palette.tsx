/**
 * The component palette (plan 10, 3.21): "Search components..." and the INPUT, PROCESSING and OUTPUT groups from the
 * catalogue. Click an item to add it under the last step of its layer, or drag it onto the canvas to drop it where
 * you let go. The item added last keeps a brand border.
 */
import clsx from 'clsx';
import { Search } from 'lucide-react';
import { ReactElement, useMemo, useState } from 'react';
import { STEP_MIME } from './builder-canvas';
import { iconFor, TILE } from './step-icons';
import { LAYER_LABELS, paletteMatches } from './workflow-forms';
import type { ICatalogStep, Layer } from './workflow-types';

const LAYERS: Layer[] = ['input', 'processing', 'output'];

interface IPaletteProps {
  steps: ICatalogStep[];
  lastAdded: string | null;
  onAdd: (type: string) => void;
}

export default function BuilderPalette({ steps, lastAdded, onAdd }: IPaletteProps): ReactElement {
  const [q, setQ] = useState('');
  const groups = useMemo(
    () =>
      LAYERS.map((layer) => ({
        layer,
        items: steps.filter((step) => step.layer === layer && paletteMatches(step, q))
      })).filter((group) => group.items.length > 0),
    [steps, q]
  );

  return (
    // On a phone the builder stacks its panes (see workflow-builder-page): full width, natural height, last.
    <aside
      aria-label="Components"
      className="order-last flex w-full flex-none flex-col border-t border-gray-200 bg-white md:order-none md:h-full md:min-h-0 md:w-[16.25rem] md:border-t-0 md:border-r"
    >
      <div className="flex-none border-b border-gray-100 p-4">
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            value={q}
            onChange={(event) => setQ(event.target.value)}
            placeholder="Search components..."
            aria-label="Search components"
            className="h-10 w-full pl-9 text-sm"
          />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-2 pb-6">
        {groups.length === 0 && <p className="px-1 py-4 text-sm text-gray-600">No components match.</p>}
        {groups.map((group) => (
          <section key={group.layer} aria-label={LAYER_LABELS[group.layer]} className="mt-3">
            <h3 className="mb-2 text-xs font-bold tracking-widest text-gray-600">{LAYER_LABELS[group.layer]}</h3>
            <ul className="space-y-2">
              {group.items.map((step) => {
                const Icon = iconFor(step.icon);
                return (
                  <li key={step.type}>
                    <button
                      type="button"
                      draggable
                      onDragStart={(event) => {
                        event.dataTransfer.setData(STEP_MIME, step.type);
                        event.dataTransfer.effectAllowed = 'copy';
                      }}
                      onClick={() => onAdd(step.type)}
                      className={clsx(
                        'flex w-full min-w-0 items-start gap-3 rounded-xl border bg-white p-3 text-left transition-colors hover:border-blue-300 hover:bg-gray-50',
                        lastAdded === step.type ? 'border-blue-600' : 'border-gray-200'
                      )}
                    >
                      <span className={clsx('grid h-9 w-9 flex-none place-items-center rounded-lg', TILE[step.layer])}>
                        <Icon className="h-4 w-4" aria-hidden />
                      </span>
                      <span className="min-w-0">
                        <span className="block text-[0.9375rem] font-bold text-gray-900">{step.name}</span>
                        <span className="mt-0.5 block text-[0.8125rem] leading-snug text-gray-600">
                          {step.description}
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
    </aside>
  );
}
