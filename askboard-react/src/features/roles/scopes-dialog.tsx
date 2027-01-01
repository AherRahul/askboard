/**
 * Limit what it reaches (plan 07, 3.9): narrow a custom role to chosen sources, datasets, charts or
 * boards. Access passes down, so a ticked source also reaches its datasets and their charts; those
 * show a greyed tick with "via {parent}". Boards reached through their charts are worked out by the
 * server, which returns them after a save (`reached_through`).
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, Search } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';
import { api, unwrapPage } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { refreshRoles, saveScopes, useScopes } from './roles-api';
import {
  emptySelection,
  IScopeOption,
  reachedThrough,
  RoleDetail,
  SCOPE_KINDS,
  ScopeKind,
  ScopeSelection,
  searchOptions,
  selectionItems,
  selectionOf,
  selectionSummary
} from './roles-logic';

// ── The four lists ──────────────────────────────────────────────────────────────────────────────

const PAGE_SIZE = 100;
const MAX_PAGES = 20;

async function everyPage<T>(load: (page: number) => Promise<{ data: T[]; meta: { total: number } }>): Promise<T[]> {
  const all: T[] = [];
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const body = await load(page);
    all.push(...body.data);
    if (all.length >= body.meta.total || body.data.length < PAGE_SIZE) break;
  }
  return all;
}

async function loadOptions(): Promise<Record<ScopeKind, IScopeOption[]>> {
  const query = (page: number) => ({ params: { query: { page, page_size: PAGE_SIZE } } });
  const [connections, datasets, charts, dashboards] = await Promise.all([
    everyPage((page) => unwrapPage(api.GET('/api/v2/connections', query(page)))),
    everyPage((page) => unwrapPage(api.GET('/api/v2/datasets', query(page)))),
    everyPage((page) => unwrapPage(api.GET('/api/v2/charts', query(page)))),
    everyPage((page) => unwrapPage(api.GET('/api/v2/dashboards', query(page))))
  ]);
  const byName = (a: IScopeOption, b: IScopeOption): number => a.name.localeCompare(b.name);
  return {
    database: connections
      .map((item): IScopeOption => ({ id: item.id, name: item.name, detail: item.db_type, parent: null }))
      .sort(byName),
    dataset: datasets
      .map((item): IScopeOption => ({
        id: item.id,
        name: item.name,
        detail: item.connection_name ?? 'Uploaded file',
        parent: item.connection_id ? { kind: 'database', id: item.connection_id } : null
      }))
      .sort(byName),
    chart: charts
      .map((item): IScopeOption => ({
        id: item.id,
        name: item.name,
        detail: item.dataset_name ?? '',
        parent: { kind: 'dataset', id: item.dataset_id }
      }))
      .sort(byName),
    dashboard: dashboards
      .map((item): IScopeOption => ({
        id: item.id,
        name: item.name,
        detail: item.created_by_user ? `by ${item.created_by_user.name}` : '',
        parent: null
      }))
      .sort(byName)
  };
}

// ── The dialog ──────────────────────────────────────────────────────────────────────────────────

export default function ScopesDialog({ role, onClose }: { role: RoleDetail; onClose: () => void }): ReactElement {
  const queryClient = useQueryClient();
  const scopes = useScopes(role.id);
  const options = useQuery({ queryKey: ['roles', 'scope-options'], queryFn: loadOptions });

  const [mode, setMode] = useState<'all' | 'only'>('all');
  const [selection, setSelection] = useState<ScopeSelection>(emptySelection);
  const [tab, setTab] = useState<ScopeKind>('database');
  const [search, setSearch] = useState('');
  const [saving, setSaving] = useState(false);
  // Whether the saved scopes have been copied into the form. Copied once only: a later refetch (window
  // focus, a role refresh) must not wipe what the admin has picked since.
  const [seeded, setSeeded] = useState(false);

  // Start from what's saved, once it arrives.
  useEffect(() => {
    if (!scopes.data || seeded) return;
    setMode(scopes.data.mode === 'only' ? 'only' : 'all');
    // Items deleted since stay out: the server keeps them only as a warning.
    setSelection(selectionOf(scopes.data.items.filter((item) => !item.missing)));
    setSeeded(true);
  }, [scopes.data, seeded]);

  // Items reached through a ticked parent: worked out here for databases and datasets, and from the server
  // (the saved state) for dashboards reached through their charts.
  const via = useMemo(() => {
    const map = options.data ? reachedThrough(selection, options.data) : new Map<string, string>();
    (scopes.data?.reached_through ?? []).forEach((item) => {
      const key = `${item.resource_type}:${item.resource_id}`;
      if (map.has(key) || item.resource_type !== 'dashboard') return;
      const [kind, id] = item.via.split(':');
      const parent = options.data?.[kind as ScopeKind]?.find((option) => option.id === Number(id));
      map.set(key, parent?.name ?? item.via);
    });
    return map;
  }, [selection, options.data, scopes.data]);

  const toggle = (kind: ScopeKind, id: number): void => {
    setSelection((current) => {
      const next = { ...current, [kind]: new Set(current[kind]) };
      if (next[kind].has(id)) next[kind].delete(id);
      else next[kind].add(id);
      return next;
    });
  };

  const save = async (): Promise<void> => {
    setSaving(true);
    try {
      await saveScopes(role.id, { mode, items: mode === 'only' ? selectionItems(selection) : [] });
      toast.success('Scopes saved.');
      await refreshRoles(queryClient);
      onClose();
    } catch (error) {
      toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  const shown = options.data ? searchOptions(options.data[tab], search) : [];
  const nothingPicked = mode === 'only' && selectionItems(selection).length === 0;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={`Resource scopes for ${role.name}`}
        description="By default a role's rights cover everything of that kind. Narrow them to chosen items here. Access passes down: a source brings its datasets, the charts on them and the boards that show those charts."
        width="max-w-[45rem]"
      >
        <div className="flex min-h-0 flex-1 flex-col px-6 pt-4">
          <div role="radiogroup" aria-label="Reach" className="flex flex-wrap gap-2">
            {(
              [
                { value: 'all', label: 'Everything' },
                { value: 'only', label: 'Only these' }
              ] as const
            ).map((item) => (
              <button
                key={item.value}
                type="button"
                role="radio"
                aria-checked={mode === item.value}
                // Not before the saved choice is in: it would overwrite the admin's pick on arrival.
                disabled={!seeded}
                onClick={() => setMode(item.value)}
                className={clsx(
                  'flex h-9 items-center gap-2 rounded-lg border px-3.5 text-sm font-semibold transition-colors disabled:opacity-50',
                  mode === item.value
                    ? 'border-blue-600 bg-blue-50 text-blue-700'
                    : 'border-gray-200 text-gray-700 hover:border-gray-300'
                )}
              >
                <span
                  aria-hidden
                  className={clsx(
                    'h-3.5 w-3.5 rounded-full border-2',
                    mode === item.value ? 'border-blue-600 bg-blue-600 ring-2 ring-white ring-inset' : 'border-gray-400'
                  )}
                />
                {item.label}
              </button>
            ))}
          </div>

          {mode === 'only' && (
            <div className="mt-4 flex min-h-0 flex-1 flex-col">
              <div role="tablist" aria-label="Kinds" className="flex gap-5 border-b border-gray-200">
                {SCOPE_KINDS.map((kind) => (
                  <button
                    key={kind.kind}
                    type="button"
                    role="tab"
                    aria-selected={tab === kind.kind}
                    onClick={() => {
                      setTab(kind.kind);
                      setSearch('');
                    }}
                    className={clsx(
                      '-mb-px border-b-2 pb-2 text-sm font-semibold',
                      tab === kind.kind
                        ? 'border-blue-600 text-blue-700'
                        : 'border-transparent text-gray-500 hover:text-gray-800'
                    )}
                  >
                    {kind.tab}
                    {selection[kind.kind].size > 0 && (
                      <span className="ml-1.5 rounded-full bg-blue-50 px-1.5 text-xs text-blue-700">
                        {selection[kind.kind].size}
                      </span>
                    )}
                  </button>
                ))}
              </div>
              <div className="relative mt-3">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
                  aria-hidden
                />
                <input
                  type="search"
                  aria-label={`Search ${tab}s`}
                  placeholder="Search..."
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  className="h-9 w-full !pl-9 text-sm"
                />
              </div>
              <div className="mt-2 min-h-[12rem] flex-1 overflow-y-auto rounded-lg border border-gray-200">
                {options.isError ? (
                  <p role="alert" className="p-4 text-sm text-red-700">
                    Couldn&apos;t load the list.{' '}
                    <button type="button" className="font-semibold underline" onClick={() => void options.refetch()}>
                      Try again
                    </button>
                  </p>
                ) : !options.data ? (
                  <div className="space-y-2 p-3" aria-busy>
                    <Skeleton className="h-8 w-full" />
                    <Skeleton className="h-8 w-full" />
                    <Skeleton className="h-8 w-full" />
                  </div>
                ) : shown.length === 0 ? (
                  <p className="p-4 text-center text-sm text-gray-500">Nothing here.</p>
                ) : (
                  <ul className="divide-y divide-gray-100">
                    {shown.map((option) => {
                      const ticked = selection[tab].has(option.id);
                      const through = via.get(`${tab}:${option.id}`);
                      const greyed = !ticked && Boolean(through);
                      return (
                        <li key={option.id}>
                          <button
                            type="button"
                            role="checkbox"
                            aria-checked={ticked}
                            onClick={() => toggle(tab, option.id)}
                            className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-gray-50"
                          >
                            <span
                              aria-hidden
                              className={clsx(
                                'grid h-4 w-4 flex-none place-items-center rounded-[0.3125rem] border',
                                ticked
                                  ? 'border-blue-600 bg-blue-600 text-white'
                                  : greyed
                                    ? 'border-gray-300 bg-gray-200 text-gray-500'
                                    : 'border-gray-400 bg-white'
                              )}
                            >
                              {(ticked || greyed) && <Check className="h-3 w-3" strokeWidth={3} />}
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate text-sm font-semibold text-gray-900">{option.name}</span>
                              <span className="block truncate text-xs text-gray-500">
                                {option.detail}
                                {greyed && <span className="ml-1 text-gray-400">via {through}</span>}
                              </span>
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
              <p className="mt-2 text-[0.8125rem] text-gray-600">{selectionSummary(selection)}</p>
              {nothingPicked && (
                <p className="text-[0.8125rem] text-amber-700">Pick at least one item, or choose Everything.</p>
              )}
            </div>
          )}
        </div>
        <div className="flex flex-none justify-end gap-2 px-6 pt-4 pb-6">
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button loading={saving} disabled={!seeded || nothingPicked} onClick={() => void save()}>
            Save scopes
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
