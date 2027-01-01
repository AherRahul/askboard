/**
 * Pieces of the dashboard pages (plan 05, 3.8, 3.9, 3.18, 3.22): the tab bar, the cover page, the Saved
 * Views ribbon and its "Save Current View" popover, the "Data lineage" dialog and presentation mode.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowRight,
  Bookmark,
  ChartColumn,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Database,
  GitBranch,
  LayoutGrid,
  MoreHorizontal,
  Plus,
  Star,
  Table2,
  X
} from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import {
  Dialog,
  DialogContent,
  Menu,
  MenuContent,
  MenuItem,
  MenuSeparator,
  MenuTrigger,
  Popover,
  PopoverContent,
  PopoverTrigger
} from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import {
  createSavedView,
  dashboardKeys,
  deleteSavedView,
  SavedView,
  updateSavedView,
  useDependencies
} from './dashboards-api';
import { ICover } from './dashboards-logic';

// ── Tabs ────────────────────────────────────────────────────────────────────────────────────────

export const FIRST_TAB = 'Board';
/** The cover page's place in the tab list (a virtual first page in view mode). */
export const COVER = '__cover__';

export interface ITabLike {
  key: string;
  name: string;
}

/** The tab bar in view mode (only with 2+ tabs or a cover page): "Board" and each extra tab. */
export function TabBar({
  tabs,
  current,
  onPick,
  cover
}: {
  tabs: ITabLike[];
  current: string | null;
  onPick: (key: string | null) => void;
  cover: boolean;
}): ReactElement {
  const all: { key: string | null; name: string }[] = [
    ...(cover ? [{ key: COVER, name: 'Cover' }] : []),
    { key: null, name: FIRST_TAB },
    ...tabs
  ];
  return (
    <div
      role="tablist"
      aria-label="Board tabs"
      className="no-scrollbar flex gap-1 overflow-x-auto border-b border-[var(--dash-border)] px-3 sm:px-4"
    >
      {all.map((tab) => {
        const on = tab.key === current;
        return (
          <button
            key={tab.key ?? '__first__'}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onPick(tab.key)}
            className={clsx(
              '-mb-px flex-none border-b-2 px-3 pt-2 pb-2.5 text-sm font-semibold whitespace-nowrap',
              on
                ? 'border-[var(--dash-accent)] text-[var(--dash-accent-ink)]'
                : 'border-transparent text-[var(--dash-muted)] hover:text-[var(--dash-ink)]'
            )}
          >
            {tab.name}
          </button>
        );
      })}
    </div>
  );
}

/** The cover page (3.18): title, subtitle and a list of the tabs, each linking to its tab. */
export function CoverPage({
  name,
  cover,
  description,
  tabs,
  onPick
}: {
  name: string;
  cover: ICover;
  description: string | null;
  tabs: ITabLike[];
  onPick: (key: string | null) => void;
}): ReactElement {
  const subtitle = cover.subtitle || description || '';
  const agenda: { key: string | null; name: string }[] = [{ key: null, name: FIRST_TAB }, ...tabs];
  return (
    <section className="mx-auto flex min-h-[60dvh] max-w-3xl flex-col justify-center px-6 py-12">
      <p className="text-xs font-bold tracking-[0.12em] text-[var(--dash-accent)] uppercase">Overview</p>
      <h2 className="mt-2 text-4xl font-extrabold text-[var(--dash-ink)]">{name}</h2>
      {subtitle && <p className="mt-3 text-lg text-[var(--dash-muted)]">{subtitle}</p>}
      {cover.showAgenda && (
        <ol className="mt-8 space-y-2">
          {agenda.map((tab, index) => (
            <li key={tab.key ?? '__first__'}>
              <button
                type="button"
                onClick={() => onPick(tab.key)}
                className="flex w-full items-center gap-3 rounded-lg border border-[var(--dash-border)] bg-[var(--dash-tile)] px-4 py-3 text-left hover:border-[var(--dash-accent)]"
              >
                <span className="grid h-7 w-7 flex-none place-items-center rounded-full bg-[var(--dash-accent-soft)] text-sm font-bold text-[var(--dash-accent-ink)]">
                  {index + 1}
                </span>
                <span className="font-semibold text-[var(--dash-ink)]">{tab.name}</span>
                <ChevronRight className="ml-auto h-4 w-4 text-[var(--dash-muted)]" aria-hidden />
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

// ── Saved views (3.9) ───────────────────────────────────────────────────────────────────────────

const EMPTY_VIEWS =
  'Nothing saved yet. "+ Save View" on the right keeps the current filters and parameters to return to.';

function SaveViewPopover({
  dashboardId,
  state,
  initialName = '',
  label,
  onSaved,
  trigger
}: {
  dashboardId: number;
  state: () => Record<string, unknown>;
  initialName?: string;
  label: string;
  onSaved?: (view: SavedView) => void;
  trigger: ReactElement;
}): ReactElement {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(initialName);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (): Promise<void> => {
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const view = await createSavedView(dashboardId, { name: name.trim(), state: state(), is_default: false });
      await queryClient.invalidateQueries({ queryKey: dashboardKeys.views(dashboardId) });
      toast.success('View saved');
      setOpen(false);
      setName('');
      onSaved?.(view);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Couldn’t save the view.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{trigger}</PopoverTrigger>
      <PopoverContent className="w-[20rem] p-4">
        <p className="text-sm font-bold text-gray-900">{label}</p>
        <p className="mt-1 text-xs text-gray-500">
          Remembers the tab you&apos;re on, the filters you&apos;ve picked and your what-if parameter values.
        </p>
        <form
          className="mt-3"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <input
            value={name}
            maxLength={80}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Q4 Management Review"
            aria-label="View name"
            className="h-9 w-full text-sm"
            autoFocus
          />
          {error && <p className="mt-1.5 text-xs text-red-600">{error}</p>}
          <Button type="submit" size="sm" block className="mt-3" disabled={!name.trim()} loading={busy}>
            Save View
          </Button>
        </form>
      </PopoverContent>
    </Popover>
  );
}

function RenameViewDialog({
  view,
  dashboardId,
  onClose
}: {
  view: SavedView;
  dashboardId: number;
  onClose: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [name, setName] = useState(view.name);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Rename view">
        <form
          className="px-6 pb-6"
          onSubmit={async (event) => {
            event.preventDefault();
            if (!name.trim()) return;
            setBusy(true);
            try {
              await updateSavedView(dashboardId, view.id, { name: name.trim() });
              await queryClient.invalidateQueries({ queryKey: dashboardKeys.views(dashboardId) });
              onClose();
            } catch (caught) {
              setError(caught instanceof ApiError ? caught.message : 'Couldn’t rename the view.');
            } finally {
              setBusy(false);
            }
          }}
        >
          <input
            value={name}
            maxLength={80}
            onChange={(event) => setName(event.target.value)}
            aria-label="View name"
            className="h-10 w-full"
            autoFocus
          />
          {error && <p className="mt-1.5 text-xs text-red-600">{error}</p>}
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim()} loading={busy}>
              Save
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/**
 * The ribbon's Saved Views row: the "Saved Views" toggle, the views as chips (a star on the default), and
 * "+ Save View". Anyone who can open the dashboard applies a view; editors save, rename, delete and set the
 * default.
 */
export function SavedViewsRibbon({
  dashboardId,
  views,
  loading,
  canManage,
  currentState,
  activeId,
  onApply,
  storyDeck,
  actions
}: {
  dashboardId: number;
  views: SavedView[];
  loading: boolean;
  canManage: boolean;
  currentState: () => Record<string, unknown>;
  activeId: number | null;
  onApply: (view: SavedView) => void;
  /** the Story Deck toggle and its row (the editor always; view mode when there are slides) */
  storyDeck?: { open: boolean; onToggle: () => void; row: ReactNode };
  /** more buttons before "+ Save View" (the editor's "Parameters", plan 13 3.17) */
  actions?: ReactNode;
}): ReactElement {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(true);
  const [showViews, setShowViews] = useState(true);
  const [renaming, setRenaming] = useState<SavedView | null>(null);
  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: dashboardKeys.views(dashboardId) });

  const act = async (work: () => Promise<unknown>, done: string): Promise<void> => {
    try {
      await work();
      await refresh();
      toast.success(done);
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.message : 'Something went wrong. Try again.');
    }
  };

  const viewsOpen = showViews && !storyDeck?.open;
  const toggle = (on: boolean, label: string, icon: ReactNode, onClick: () => void): ReactElement => (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={clsx(
        'inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-[0.8125rem] font-semibold transition-colors',
        on
          ? 'bg-[var(--dash-accent)] text-white'
          : 'text-[var(--dash-muted)] hover:bg-black/5 hover:text-[var(--dash-ink)]'
      )}
    >
      {icon}
      {label}
    </button>
  );

  return (
    <div className="border-b border-[var(--dash-border)] bg-[var(--dash-tile)]">
      <div className="flex items-center gap-1 px-3 py-1.5 sm:px-4">
        {toggle(viewsOpen, 'Saved Views', <Bookmark className="h-4 w-4" aria-hidden />, () => {
          if (storyDeck?.open) storyDeck.onToggle();
          setShowViews(true);
          setOpen(true);
        })}
        {storyDeck &&
          toggle(storyDeck.open, 'Story Deck', <ChartColumn className="h-4 w-4" aria-hidden />, () => {
            if (!storyDeck.open) storyDeck.onToggle();
            setShowViews(false);
            setOpen(true);
          })}
        <span className="flex-1" />
        {actions}
        {canManage && (
          <SaveViewPopover
            dashboardId={dashboardId}
            state={currentState}
            label="Save Current View"
            trigger={
              <Button variant="ghost" size="sm">
                <Plus className="h-4 w-4" aria-hidden />
                Save View
              </Button>
            }
          />
        )}
        <button
          type="button"
          aria-label={open ? 'Collapse the ribbon' : 'Expand the ribbon'}
          aria-expanded={open}
          onClick={() => setOpen((current) => !current)}
          className="grid h-8 w-8 place-items-center rounded-md text-[var(--dash-muted)] hover:bg-black/5"
        >
          {open ? <ChevronUp className="h-4 w-4" aria-hidden /> : <ChevronDown className="h-4 w-4" aria-hidden />}
        </button>
      </div>
      {open && storyDeck?.open && <div className="px-3 pb-2.5 sm:px-4">{storyDeck.row}</div>}
      {open && viewsOpen && (
        <div className="flex min-h-10 flex-wrap items-center gap-2 px-3 pb-2.5 sm:px-4">
          {loading ? (
            <Skeleton className="h-7 w-40" />
          ) : views.length === 0 ? (
            <p className="text-[0.8125rem] text-[var(--dash-muted)] italic">{EMPTY_VIEWS}</p>
          ) : (
            views.map((view) => (
              <span
                key={view.id}
                className={clsx(
                  'inline-flex h-8 items-center rounded-full border text-[0.8125rem]',
                  activeId === view.id
                    ? 'border-[var(--dash-accent)] bg-[var(--dash-accent-soft)] text-[var(--dash-accent-ink)]'
                    : 'border-[var(--dash-border)] bg-white text-[var(--dash-ink)]'
                )}
              >
                <button
                  type="button"
                  onClick={() => onApply(view)}
                  className="flex h-full items-center gap-1.5 pr-1 pl-3 font-semibold"
                >
                  {view.is_default && <Star className="h-3.5 w-3.5 fill-current" aria-label="Default view" />}
                  <span className="max-w-[14rem] truncate">{view.name}</span>
                </button>
                {canManage ? (
                  <Menu>
                    <MenuTrigger asChild>
                      <button
                        type="button"
                        aria-label={`Options for the view ${view.name}`}
                        className="grid h-full w-7 place-items-center rounded-r-full hover:bg-black/5"
                      >
                        <MoreHorizontal className="h-3.5 w-3.5" aria-hidden />
                      </button>
                    </MenuTrigger>
                    <MenuContent align="start">
                      <MenuItem
                        onSelect={() =>
                          void act(
                            () => updateSavedView(dashboardId, view.id, { is_default: !view.is_default }),
                            view.is_default ? 'Default view removed' : 'Default view set'
                          )
                        }
                      >
                        {view.is_default ? 'Remove as default' : 'Set as default'}
                      </MenuItem>
                      <MenuItem
                        onSelect={() =>
                          void act(
                            () => updateSavedView(dashboardId, view.id, { state: currentState() }),
                            'View updated'
                          )
                        }
                      >
                        Update with current filters
                      </MenuItem>
                      <MenuItem onSelect={() => setRenaming(view)}>Rename</MenuItem>
                      <MenuSeparator />
                      <MenuItem
                        danger
                        onSelect={() => void act(() => deleteSavedView(dashboardId, view.id), 'View deleted')}
                      >
                        Delete
                      </MenuItem>
                    </MenuContent>
                  </Menu>
                ) : (
                  <span className="w-2" />
                )}
              </span>
            ))
          )}
        </div>
      )}
      {renaming && <RenameViewDialog view={renaming} dashboardId={dashboardId} onClose={() => setRenaming(null)} />}
    </div>
  );
}

// ── Data lineage (3.22) ─────────────────────────────────────────────────────────────────────────

function LineageColumn({
  icon,
  heading,
  children,
  last = false
}: {
  icon: ReactNode;
  heading: string;
  children: ReactNode;
  last?: boolean;
}): ReactElement {
  return (
    <section className="flex min-w-[11rem] flex-1 flex-col">
      <h3 className="flex items-center gap-1.5 text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">
        {icon}
        {heading}
      </h3>
      <div className="mt-2 flex flex-col gap-1">{children}</div>
      {!last && <span className="sr-only">feeds</span>}
    </section>
  );
}

function LineageCard({
  title,
  sub,
  to,
  last = false
}: {
  title: string;
  sub?: string;
  to?: string;
  last?: boolean;
}): ReactElement {
  const body = (
    <>
      <span className="block truncate text-sm font-semibold text-gray-900">{title}</span>
      {sub && <span className="block truncate text-xs text-gray-500">{sub}</span>}
    </>
  );
  return (
    <div className="flex flex-col items-center">
      {to ? (
        <Link
          to={to}
          className="block w-full rounded-lg border border-gray-200 bg-white px-3 py-2 hover:border-blue-600"
        >
          {body}
        </Link>
      ) : (
        <div className="w-full rounded-lg border border-gray-200 bg-white px-3 py-2">{body}</div>
      )}
      {!last && <ArrowRight className="mt-1 mb-1 h-3.5 w-3.5 text-gray-400" aria-hidden />}
    </div>
  );
}

export function LineageDialog({
  dashboardId,
  name,
  onClose
}: {
  dashboardId: number;
  name: string;
  onClose: () => void;
}): ReactElement {
  const deps = useDependencies(dashboardId);
  const data = deps.data;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        width="max-w-[min(60rem,calc(100vw-2rem))]"
        title={
          <span className="flex items-center gap-2 text-blue-700">
            <GitBranch className="h-5 w-5" aria-hidden />
            End-to-End Data Lineage &amp; Provenance
          </span>
        }
        description={`Everything "${name}" depends on, from source databases and ETL pipelines through to its charts.`}
      >
        <div className="max-h-[65dvh] overflow-auto px-6 pb-6">
          {deps.isLoading || !data ? (
            <Skeleton className="h-40 w-full" />
          ) : (
            <>
              <div className="flex gap-4">
                <LineageColumn icon={<Database className="h-3.5 w-3.5" aria-hidden />} heading="Data source">
                  {data.connections.length === 0 ? (
                    <p className="text-xs text-gray-500">No connections.</p>
                  ) : (
                    data.connections.map((c) => (
                      <LineageCard key={c.id} title={c.name} sub={c.db_type} to="/app/databases" />
                    ))
                  )}
                </LineageColumn>
                <LineageColumn icon={<Table2 className="h-3.5 w-3.5" aria-hidden />} heading="Governed dataset">
                  {data.datasets.length === 0 ? (
                    <p className="text-xs text-gray-500">No datasets.</p>
                  ) : (
                    data.datasets.map((d) => <LineageCard key={d.id} title={d.name} to={`/app/datasets/${d.id}`} />)
                  )}
                </LineageColumn>
                <LineageColumn icon={<ChartColumn className="h-3.5 w-3.5" aria-hidden />} heading="Visualization">
                  {data.charts.length === 0 ? (
                    <p className="text-xs text-gray-500">No charts.</p>
                  ) : (
                    data.charts.map((c) => (
                      <LineageCard key={c.id} title={c.name} sub={c.chart_type} to={`/app/charts/${c.id}/edit`} />
                    ))
                  )}
                </LineageColumn>
                <LineageColumn icon={<LayoutGrid className="h-3.5 w-3.5" aria-hidden />} heading="Board" last>
                  <LineageCard title={name} last />
                </LineageColumn>
              </div>
              {data.restricted_charts > 0 && (
                <p className="mt-4 text-xs text-gray-500">
                  {data.restricted_charts} chart{data.restricted_charts === 1 ? '' : 's'} you can&apos;t open{' '}
                  {data.restricted_charts === 1 ? 'is' : 'are'} not shown.
                </p>
              )}
            </>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── Presentation mode (3.22) ────────────────────────────────────────────────────────────────────

export interface IPresentPage {
  key: string | null;
  name: string;
  /** a story slide's id (plan 05 3.10) */
  id?: string;
  /** a story slide's narrative, shown in a caption box under the page */
  caption?: string;
}

/**
 * Full screen, one page at a time: the cover page (if any), then each tab in order, with the current
 * filters. Left / Right / Space move between pages, Esc leaves; a small bar shows "2 / 4" and the tab name.
 * The Story Deck presents its slides the same way, each with its narrative as a caption.
 */
export function Presentation({
  pages,
  render,
  onClose,
  style,
  label = 'Presentation',
  start = 0
}: {
  pages: IPresentPage[];
  render: (page: IPresentPage) => ReactNode;
  onClose: () => void;
  style?: React.CSSProperties;
  label?: string;
  start?: number;
}): ReactElement {
  const [index, setIndex] = useState(Math.max(0, Math.min(start, pages.length - 1)));
  const page = pages[Math.min(index, pages.length - 1)];

  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      // Arrows and Space inside a what-if slider, input or dropdown belong to that control.
      const field = event.target instanceof HTMLElement && event.target.closest('input, select, textarea');
      if (event.key === 'Escape') onClose();
      else if (field) return;
      else if (event.key === 'ArrowRight' || event.key === ' ') {
        event.preventDefault();
        setIndex((current) => Math.min(current + 1, pages.length - 1));
      } else if (event.key === 'ArrowLeft') setIndex((current) => Math.max(current - 1, 0));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, pages.length]);

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-[var(--dash-canvas)]"
      style={style}
      role="dialog"
      aria-modal
      aria-label={label}
    >
      <div className="min-h-0 flex-1 overflow-auto">{render(page)}</div>
      {page.caption && (
        <div className="max-h-[30dvh] flex-none overflow-y-auto border-t border-[var(--dash-border)] bg-[var(--dash-tile)] px-6 py-3">
          <p className="mx-auto max-w-[60rem] text-[0.9375rem] leading-relaxed whitespace-pre-wrap text-[var(--dash-ink)]">
            {page.caption}
          </p>
        </div>
      )}
      <div className="relative flex flex-none items-center justify-center gap-3 border-t border-[var(--dash-border)] bg-[var(--dash-tile)] px-4 py-2">
        <button
          type="button"
          aria-label="Previous page"
          disabled={index === 0}
          onClick={() => setIndex(index - 1)}
          className="grid h-8 w-8 place-items-center rounded-md hover:bg-black/5 disabled:opacity-40"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden />
        </button>
        <span className="text-sm text-[var(--dash-ink)] tabular-nums">
          {index + 1} / {pages.length} · <strong>{page.name}</strong>
        </span>
        <button
          type="button"
          aria-label="Next page"
          disabled={index >= pages.length - 1}
          onClick={() => setIndex(index + 1)}
          className="grid h-8 w-8 place-items-center rounded-md hover:bg-black/5 disabled:opacity-40"
        >
          <ChevronRight className="h-4 w-4" aria-hidden />
        </button>
        <button
          type="button"
          aria-label="Leave presentation"
          onClick={onClose}
          className="absolute right-4 grid h-8 w-8 place-items-center rounded-md hover:bg-black/5"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>
    </div>
  );
}
