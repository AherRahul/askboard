/**
 * Automations (plan 10, 3.15 and 3.16): /app/workflows.
 *
 * Top to bottom: the title, the grid/list toggle and "+ Create automation"; four stat cards counted from the list
 * (AUTOMATIONS, PRODUCTION READY, SCHEDULED, LAST RUN FAILED), each tied to a pill; the toolbar (search over names,
 * descriptions and step names, the sort, the pills All / Draft / Ready / Scheduled / Failed kept in `?filter=`);
 * then the empty state, or the list (AUTOMATION, STATE, READS → SENDS, SCHEDULE, LAST RUN, actions) or the grid of
 * cards, with the paging card under it.
 *
 * The list is read once (`GET /workflows?page_size=100&page=1`); search, pills and sort work on it in the
 * browser. A row opens the builder; its play button runs it and its "..." menu has the rest.
 *
 * Needs `workflows.read`; `workflows.manage` shows Create and the changing actions.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowUpDown,
  CalendarClock,
  CircleCheck,
  CirclePause,
  CirclePlay,
  Copy,
  Download,
  Ellipsis,
  FlaskConical,
  History,
  LayoutGrid,
  Layers,
  List,
  LucideIcon,
  Play,
  Plus,
  Search,
  SquareArrowOutUpRight,
  Trash2,
  Workflow
} from 'lucide-react';
import { ReactElement, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import {
  Dialog,
  DialogContent,
  Menu,
  MenuContent,
  MenuItem,
  MenuSeparator,
  MenuTrigger,
  Tooltip
} from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useSession } from '../session/session';
import CreateWorkflowDialog from './create-workflow-dialog';
import type { IWorkflowListItem, IWorkflowStats } from './workflow-types';
import {
  deleteWorkflow,
  downloadExport,
  duplicateWorkflow,
  lifecycle,
  startRun,
  useWorkflowList,
  useWorkflowStats,
  WORKFLOWS_KEY
} from './workflows-api';
import {
  DELETE_TEXT,
  deleteTitle,
  FILTERS,
  filterFrom,
  isSort,
  lastRunText,
  matchesFilter,
  matchesSearch,
  metaLine,
  namesText,
  NO_MATCH,
  PAGE_SIZE,
  scheduleText,
  searchWith,
  showingText,
  sortWorkflows,
  SORTS,
  STAT_CARDS,
  StateTone,
  stateOf,
  statsFrom,
  viewFrom,
  WorkflowFilter,
  WorkflowSort
} from './workflows-logic';

const SUBTITLE =
  "Move data from an API, a file upload, a database or a dataset, reshape it with transforms or Python, and deliver it where it's needed.";
const LABEL = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-600 uppercase';

const CARD_ICONS: Record<keyof IWorkflowStats, LucideIcon> = {
  total: Workflow,
  production_ready: CircleCheck,
  scheduled: CalendarClock,
  last_run_failed: Layers
};

const STATE_TONES: Record<StateTone, string> = {
  draft: 'bg-gray-100 text-gray-700',
  ready: 'bg-highlight/45 text-blue-900',
  paused: 'bg-amber-100 text-amber-800',
  running: 'bg-blue-50 text-blue-700'
};

const COLUMNS = ['Automation', 'State', 'Reads → Sends', 'Schedule', 'Last run', ''];

// ── Stat cards ──────────────────────────────────────────────────────────────────────────────────

function StatCards({
  stats,
  filter,
  onFilter
}: {
  stats: IWorkflowStats | undefined;
  filter: WorkflowFilter;
  onFilter: (filter: WorkflowFilter) => void;
}): ReactElement {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      {STAT_CARDS.map((card) => {
        const Icon = CARD_ICONS[card.key];
        const selected = card.filter === filter;
        return (
          <button
            key={card.key}
            type="button"
            aria-pressed={selected}
            onClick={() => onFilter(card.filter)}
            className={clsx(
              'flex min-w-0 items-center justify-between gap-3 rounded-2xl border bg-white p-4 text-left transition-colors sm:p-5',
              selected ? 'border-blue-600' : 'border-gray-200 hover:border-gray-300'
            )}
          >
            <span className="min-w-0">
              <span className={clsx(LABEL, 'block truncate')}>{card.label}</span>
              <span className="mt-1 block text-2xl font-extrabold text-gray-900">
                {stats === undefined ? '-' : stats[card.key].toLocaleString()}
              </span>
            </span>
            <span className="hidden h-11 w-11 flex-none place-items-center rounded-xl bg-highlight/45 text-blue-800 sm:grid">
              <Icon className="h-5 w-5" aria-hidden />
            </span>
          </button>
        );
      })}
    </div>
  );
}

// ── Row actions ─────────────────────────────────────────────────────────────────────────────────

interface IActions {
  canManage: boolean;
  busyId: number | null;
  onOpen: (workflow: IWorkflowListItem, runs?: boolean) => void;
  onRun: (workflow: IWorkflowListItem, dryRun: boolean) => void;
  onDuplicate: (workflow: IWorkflowListItem) => void;
  onExport: (workflow: IWorkflowListItem) => void;
  onToggle: (workflow: IWorkflowListItem) => void;
  onDelete: (workflow: IWorkflowListItem) => void;
}

function RowMenu({ workflow, actions }: { workflow: IWorkflowListItem; actions: IActions }): ReactElement {
  const paused = workflow.status === 'paused';
  return (
    <Menu>
      <MenuTrigger asChild>
        <button
          type="button"
          aria-label={`More actions for ${workflow.name}`}
          onClick={(event) => event.stopPropagation()}
          className="grid h-8 w-8 place-items-center rounded-full text-gray-600 hover:bg-blue-50 hover:text-blue-700"
        >
          <Ellipsis className="h-4 w-4" aria-hidden />
        </button>
      </MenuTrigger>
      <MenuContent className="!min-w-[12rem]">
        <MenuItem onSelect={() => actions.onOpen(workflow)}>
          <SquareArrowOutUpRight className="h-4 w-4 text-gray-600" aria-hidden />
          Open
        </MenuItem>
        {actions.canManage && (
          <MenuItem onSelect={() => actions.onRun(workflow, false)}>
            <Play className="h-4 w-4 text-gray-600" aria-hidden />
            Run now
          </MenuItem>
        )}
        <MenuItem onSelect={() => actions.onRun(workflow, true)}>
          <FlaskConical className="h-4 w-4 text-gray-600" aria-hidden />
          Dry run
        </MenuItem>
        <MenuItem onSelect={() => actions.onOpen(workflow, true)}>
          <History className="h-4 w-4 text-gray-600" aria-hidden />
          Run history
        </MenuItem>
        {actions.canManage && (
          <MenuItem onSelect={() => actions.onDuplicate(workflow)}>
            <Copy className="h-4 w-4 text-gray-600" aria-hidden />
            Duplicate
          </MenuItem>
        )}
        <MenuItem onSelect={() => actions.onExport(workflow)}>
          <Download className="h-4 w-4 text-gray-600" aria-hidden />
          Export as JSON
        </MenuItem>
        {actions.canManage && workflow.is_published && (
          <MenuItem onSelect={() => actions.onToggle(workflow)}>
            {paused ? (
              <CirclePlay className="h-4 w-4 text-gray-600" aria-hidden />
            ) : (
              <CirclePause className="h-4 w-4 text-gray-600" aria-hidden />
            )}
            {paused ? 'Resume' : 'Pause'}
          </MenuItem>
        )}
        {actions.canManage && (
          <>
            <MenuSeparator />
            <MenuItem danger onSelect={() => actions.onDelete(workflow)}>
              <Trash2 className="h-4 w-4" aria-hidden />
              Delete
            </MenuItem>
          </>
        )}
      </MenuContent>
    </Menu>
  );
}

function RunButton({ workflow, actions }: { workflow: IWorkflowListItem; actions: IActions }): ReactElement | null {
  if (!actions.canManage) return null;
  const busy = actions.busyId === workflow.id;
  return (
    <Tooltip label="Run now" side="top">
      <button
        type="button"
        aria-label={`Run ${workflow.name} now`}
        disabled={busy}
        onClick={(event) => {
          event.stopPropagation();
          actions.onRun(workflow, false);
        }}
        className="grid h-8 w-8 place-items-center rounded-full text-gray-600 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-50"
      >
        {busy ? <Spinner className="h-4 w-4" /> : <Play className="h-4 w-4" aria-hidden />}
      </button>
    </Tooltip>
  );
}

function StatePill({ workflow }: { workflow: IWorkflowListItem }): ReactElement {
  const state = stateOf(workflow);
  const pill = (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[0.6875rem] font-bold tracking-wide',
        STATE_TONES[state.tone]
      )}
    >
      {state.tone === 'running' && <Spinner className="h-3 w-3" />}
      {state.label}
    </span>
  );
  return state.tone === 'paused' && workflow.paused_reason ? (
    <Tooltip label={workflow.paused_reason} side="top">
      {pill}
    </Tooltip>
  ) : (
    pill
  );
}

function WorkflowRow({
  workflow,
  actions,
  now
}: {
  workflow: IWorkflowListItem;
  actions: IActions;
  now: number;
}): ReactElement {
  return (
    <tr
      onClick={() => actions.onOpen(workflow)}
      className="cursor-pointer border-b border-gray-100 align-middle last:border-0 hover:bg-gray-50"
    >
      <td className="px-6 py-4">
        <div className="flex min-w-0 items-center gap-3">
          <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-highlight/45 text-blue-800">
            <Workflow className="h-5 w-5" aria-hidden />
          </span>
          <div className="min-w-0">
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                actions.onOpen(workflow);
              }}
              className="block max-w-full truncate text-left text-[0.9375rem] font-bold text-gray-900 hover:text-blue-700"
            >
              {workflow.name}
            </button>
            <p className="mt-0.5 truncate text-[0.8125rem] text-gray-600">{metaLine(workflow)}</p>
          </div>
        </div>
      </td>
      <td className="px-4 py-4">
        <StatePill workflow={workflow} />
      </td>
      <td className="min-w-0 px-4 py-4 text-sm text-gray-800">
        <p className="truncate">
          {namesText(workflow.inputs)} <span className="text-gray-500">→</span> {namesText(workflow.outputs)}
        </p>
      </td>
      <td className="px-4 py-4 text-[0.9375rem] text-gray-900">
        <p className="truncate">{scheduleText(workflow)}</p>
      </td>
      <td className="px-4 py-4 text-sm text-gray-700">{lastRunText(workflow, now)}</td>
      <td className="px-4 py-4">
        <div className="flex justify-end gap-1">
          <RunButton workflow={workflow} actions={actions} />
          <RowMenu workflow={workflow} actions={actions} />
        </div>
      </td>
    </tr>
  );
}

function Strip({ count, className }: { count: number; className: string }): ReactElement | null {
  if (!count) return null;
  return (
    <>
      {Array.from({ length: Math.min(count, 6) }, (_, index) => (
        <span key={index} className={clsx('h-3 w-5 rounded-sm', className)} />
      ))}
    </>
  );
}

function WorkflowCard({
  workflow,
  actions,
  now
}: {
  workflow: IWorkflowListItem;
  actions: IActions;
  now: number;
}): ReactElement {
  return (
    <div
      role="link"
      tabIndex={0}
      aria-label={workflow.name}
      onClick={() => actions.onOpen(workflow)}
      onKeyDown={(event) => event.key === 'Enter' && actions.onOpen(workflow)}
      className="flex min-w-0 cursor-pointer flex-col rounded-2xl border border-gray-200 bg-white p-5 transition-colors hover:border-gray-300"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-highlight/45 text-blue-800">
            <Workflow className="h-5 w-5" aria-hidden />
          </span>
          <p className="min-w-0 truncate text-[0.9375rem] font-bold text-gray-900">{workflow.name}</p>
        </div>
        <StatePill workflow={workflow} />
      </div>
      <div className="mt-4 flex min-h-3 flex-wrap items-center gap-1" aria-label={metaLine(workflow)}>
        <Strip count={workflow.inputs.length} className="bg-blue-400" />
        <Strip count={workflow.step_count} className="bg-blue-200" />
        <Strip count={workflow.outputs.length} className="bg-rose-300" />
      </div>
      <p className="mt-3 truncate text-[0.8125rem] text-gray-600">{metaLine(workflow)}</p>
      <div className="mt-4 flex items-end justify-between gap-3 border-t border-gray-100 pt-3">
        <div className="min-w-0 text-sm">
          <p className="truncate text-gray-900">{scheduleText(workflow)}</p>
          <p className="truncate text-gray-600">{lastRunText(workflow, now)}</p>
        </div>
        <div className="flex flex-none gap-1">
          <RunButton workflow={workflow} actions={actions} />
          <RowMenu workflow={workflow} actions={actions} />
        </div>
      </div>
    </div>
  );
}

// ── Empty state ─────────────────────────────────────────────────────────────────────────────────

function EmptyState({
  noMatch,
  canManage,
  onCreate
}: {
  noMatch: boolean;
  canManage: boolean;
  onCreate: () => void;
}): ReactElement {
  if (noMatch) {
    return (
      <div className="rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-10 text-center text-[0.9375rem] text-gray-600">
        {NO_MATCH}
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-14 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-blue-50 text-blue-600">
        <Workflow className="h-6 w-6" aria-hidden />
      </span>
      <h2 className="mt-4 text-lg font-bold text-gray-900">No automations yet</h2>
      <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
        Create one by joining inputs, processing steps and outputs.
      </p>
      {canManage && (
        <Button className="mt-5" onClick={onCreate}>
          <Plus className="h-4 w-4" aria-hidden />
          Create automation
        </Button>
      )}
    </div>
  );
}

// ── Delete ──────────────────────────────────────────────────────────────────────────────────────

function DeleteDialog({
  workflow,
  onClose,
  onDeleted
}: {
  workflow: IWorkflowListItem | null;
  onClose: () => void;
  onDeleted: () => void;
}): ReactElement {
  const remove = useMutation({
    mutationFn: (target: IWorkflowListItem) => deleteWorkflow(target.id),
    onSuccess: onDeleted,
    onError: (error) => toast.error(error)
  });
  return (
    <Dialog open={workflow !== null} onOpenChange={(open) => !open && !remove.isPending && onClose()}>
      {workflow && (
        <DialogContent title={deleteTitle(workflow.name)} description={DELETE_TEXT} width="max-w-[28rem]">
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <Button variant="outline" onClick={onClose} disabled={remove.isPending}>
              Cancel
            </Button>
            <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(workflow)}>
              Delete
            </Button>
          </div>
        </DialogContent>
      )}
    </Dialog>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function WorkflowsPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('workflows.manage');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useSearchParams();
  const filter = filterFrom(search);
  const view = viewFrom(search);
  const [typed, setTyped] = useState('');
  const q = useDebounced(typed, 300);
  const [sort, setSort] = useState<WorkflowSort>('-updated_at');
  const listKey = `${filter}|${q.trim()}|${sort}`;
  const [paging, setPaging] = useState({ key: listKey, page: 1 });
  const page = paging.key === listKey ? paging.page : 1;
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<IWorkflowListItem | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  // The relative "3 h ago" texts are worked out against the time the list was read.
  const [now] = useState(() => Date.now());

  const list = useWorkflowList();
  const all = useMemo(() => list.data?.data ?? [], [list.data]);
  const total = list.data?.meta.total ?? 0;
  // The cards count the loaded list; a workspace with more than one page asks the server (3.15).
  const serverStats = useWorkflowStats(total > all.length);
  const stats = list.data ? (total > all.length ? serverStats.data : statsFrom(all)) : undefined;

  const shown = useMemo(
    () =>
      sortWorkflows(
        all.filter((w) => matchesFilter(w, filter) && matchesSearch(w, q)),
        sort
      ),
    [all, filter, q, sort]
  );
  const pages = pageCount(PAGE_SIZE, shown.length);
  const rows = shown.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: WORKFLOWS_KEY });
  const setFilter = (next: WorkflowFilter): void =>
    setSearch(searchWith(search, 'filter', next === 'all' ? null : next));
  const setView = (next: 'list' | 'grid'): void => setSearch(searchWith(search, 'view', next === 'list' ? null : next));

  const busy = <T,>(workflow: IWorkflowListItem, work: () => Promise<T>): Promise<T | undefined> => {
    setBusyId(workflow.id);
    return work()
      .catch((error: unknown) => {
        toast.error(error);
        return undefined;
      })
      .finally(() => {
        setBusyId(null);
        void refresh();
      });
  };

  const actions: IActions = {
    canManage,
    busyId,
    onOpen: (workflow, runs = false) => navigate(`/app/workflows/${workflow.id}${runs ? '?runs=1' : ''}`),
    onRun: (workflow, dryRun) =>
      void busy(workflow, async () => {
        const run = await startRun(workflow.id, dryRun);
        toast.success(dryRun ? `Dry run started: run #${run.number}` : `Run started: run #${run.number}`);
      }),
    onDuplicate: (workflow) =>
      void busy(workflow, async () => {
        const copy = await duplicateWorkflow(workflow.id);
        toast.success(`Duplicated as ${copy.name}`);
      }),
    onExport: (workflow) => void downloadExport(workflow.id).catch((error: unknown) => toast.error(error)),
    onToggle: (workflow) =>
      void busy(workflow, async () => {
        const paused = workflow.status === 'paused';
        await lifecycle(workflow.id, paused ? 'resume' : 'pause');
        toast.success(paused ? 'Automation resumed' : 'Automation paused');
      }),
    onDelete: setDeleting
  };

  let body: ReactElement;
  if (list.isError && !list.data) {
    const requestId = list.error instanceof ApiError ? list.error.requestId : null;
    body = (
      <div role="alert" className="rounded-2xl border border-red-200 bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-red-200 bg-red-100/60 px-4 py-3">
          <p className="text-sm text-red-700">Automations couldn&apos;t load. Try again.</p>
          <Button variant="outline" size="sm" onClick={() => void list.refetch()}>
            Retry
          </Button>
        </div>
        {requestId && <p className="mt-2 font-mono text-xs text-gray-500">Request ID: {requestId}</p>}
      </div>
    );
  } else if (!list.isPending && rows.length === 0) {
    body = <EmptyState noMatch={all.length > 0} canManage={canManage} onCreate={() => setCreating(true)} />;
  } else if (view === 'grid' && !list.isPending) {
    body = (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {rows.map((workflow) => (
          <WorkflowCard key={workflow.id} workflow={workflow} actions={actions} now={now} />
        ))}
      </div>
    );
  } else {
    body = (
      <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
        {/* relative: the sr-only "Actions" heading is absolutely placed; without a positioned scroll box it
            escapes the clip and the whole page scrolls sideways on a phone. min-w leaves the name column
            ~19rem next to the fixed 53rem of the other columns (at 60rem it was cut to one letter). */}
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[72rem] table-fixed text-left">
            <colgroup>
              <col />
              <col className="w-[9rem]" />
              <col className="w-[15rem]" />
              <col className="w-[11.5rem]" />
              <col className="w-[11rem]" />
              <col className="w-[6.5rem]" />
            </colgroup>
            <thead className="border-b border-gray-200 bg-gray-50/60 text-xs font-bold tracking-wide text-gray-600 uppercase">
              <tr>
                {COLUMNS.map((heading, index) => (
                  <th key={index} scope="col" className={clsx('py-4', index === 0 ? 'px-6' : 'px-4')}>
                    {heading || <span className="sr-only">Actions</span>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.isPending
                ? Array.from({ length: 4 }, (_, index) => (
                    <tr key={index} className="border-b border-gray-100 last:border-0">
                      <td colSpan={COLUMNS.length} className="px-6 py-4">
                        <Skeleton className="h-10 w-full" />
                      </td>
                    </tr>
                  ))
                : rows.map((workflow) => (
                    <WorkflowRow key={workflow.id} workflow={workflow} actions={actions} now={now} />
                  ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  return (
    <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Automations</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">{SUBTITLE}</p>
        </div>
        <div className="flex items-center gap-3">
          <div role="group" aria-label="View" className="flex rounded-xl border border-gray-200 bg-white p-1">
            {(
              [
                ['grid', 'Grid view', LayoutGrid],
                ['list', 'List view', List]
              ] as const
            ).map(([value, label, Icon]) => (
              <button
                key={value}
                type="button"
                aria-label={label}
                aria-pressed={view === value}
                onClick={() => setView(value)}
                className={clsx(
                  'grid h-8 w-9 place-items-center rounded-lg transition-colors',
                  view === value ? 'bg-blue-50 text-blue-700' : 'text-gray-600 hover:bg-gray-100'
                )}
              >
                <Icon className="h-4 w-4" aria-hidden />
              </button>
            ))}
          </div>
          {canManage && (
            <Button size="lg" onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              Create automation
            </Button>
          )}
        </div>
      </header>

      <div className={`mt-6 space-y-4 ${LIST_FILL}`}>
        <StatCards stats={stats} filter={filter} onFilter={setFilter} />

        <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-4 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Search automations"
              placeholder="Search automations, sources, outputs..."
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              className="h-10 w-full !border-gray-100 !bg-gray-100 !pl-10 text-sm focus:!border-blue-600 focus:!bg-white"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full sm:w-[11.5rem]">
              <ArrowUpDown
                className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-gray-600"
                aria-hidden
              />
              <Select
                value={sort}
                options={SORTS}
                onChange={(value) => isSort(value) && setSort(value)}
                aria-label="Sort"
                className="!h-10 !pl-9 !text-sm"
              />
            </div>
            <span className="hidden h-6 w-px bg-gray-200 sm:block" aria-hidden />
            <div role="group" aria-label="Show" className="flex flex-wrap gap-1.5">
              {FILTERS.map((pill) => {
                const active = pill.value === filter;
                return (
                  <button
                    key={pill.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setFilter(pill.value)}
                    className={clsx(
                      'h-8 rounded-full px-3.5 text-[0.8125rem] transition-colors',
                      active
                        ? 'bg-blue-600 font-bold text-white'
                        : 'bg-gray-100 font-semibold text-gray-800 hover:bg-gray-200'
                    )}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div>{body}</div>

        {!list.isPending && shown.length > 0 && (
          <ListFooter className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white px-6 py-4">
            <p className="text-[0.9375rem] text-gray-700">{showingText(page, PAGE_SIZE, shown.length)}</p>
            <Pager page={page} pages={pages} onPage={(next) => setPaging({ key: listKey, page: next })} />
          </ListFooter>
        )}
      </div>

      <CreateWorkflowDialog open={creating} onClose={() => setCreating(false)} />
      <DeleteDialog
        workflow={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={() => {
          setDeleting(null);
          toast.success('Automation deleted');
          void refresh();
        }}
      />
    </div>
  );
}
