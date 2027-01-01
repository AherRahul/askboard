/**
 * One dashboard tile (plan 05, 3.13 and 3.27): a chart or a KPI card drawn from the batch data reply, or a
 * layout block (Header, Text, Section, Divider, Spacer). The same frame serves view mode, edit mode and the
 * public page; the caller passes the menu and the edit-mode chrome.
 *
 * Chrome: title (hidden by "Show the title" off), a "Filtered" badge while a filter narrows it, an info icon
 * for the description, the kebab menu, the chart, and a footer "Updated just now". States: a skeleton while
 * loading, "This chart couldn't load." with Try again, "No data for these filters.", no access, a deleted
 * chart, and "Showing the first 500 rows" when the reply was cut.
 */
import clsx from 'clsx';
import { Coins, Info, Lock, MoreVertical, RotateCw, TriangleAlert, X } from 'lucide-react';
import { Fragment, lazy, ReactElement, ReactNode, Suspense, useMemo, type CSSProperties } from 'react';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import type { IChartPick } from '../charts/renderers/echart-box';
import { fxSentence, fxText, readFx, type IFxNote } from '../charts/renderers/reply-currency';
import type { TileData } from './dashboards-api';
import { updatedAgo } from './dashboards-logic';

// ECharts and the maps load with the first chart tile, not with the app.
const ChartView = lazy(() => import('../charts/renderers/chart-view'));

export interface ITileModel {
  key: string;
  kind: string;
  title: string | null;
  description: string | null;
  chartType: string | null;
  config: Record<string, unknown>;
  /** the tile's own settings (Selected panel) and a block's content */
  meta: Record<string, unknown>;
  chartId: number | null;
  datasetId: number | null;
  missing: boolean;
  forbidden: boolean;
}

export interface ITileState {
  data?: TileData;
  loading: boolean;
  refreshing: boolean;
}

export const DATA_KINDS = new Set(['chart', 'kpi']);

const PADDING: Record<string, string> = { none: 'p-0', small: 'p-3', medium: 'p-5' };

/** A tile's own settings, with their defaults (title on, border on, padding Small, theme fill). */
export function frameOf(meta: Record<string, unknown>): {
  showTitle: boolean;
  border: boolean;
  padding: 'none' | 'small' | 'medium';
  background: string | null;
} {
  const padding = meta.padding === 'none' || meta.padding === 'medium' ? meta.padding : 'small';
  return {
    showTitle: meta.show_title !== false,
    border: meta.border !== false,
    padding,
    background: typeof meta.background === 'string' && meta.background ? meta.background : null
  };
}

// ── Markdown subset (Text blocks) ───────────────────────────────────────────────────────────────

const SAFE_LINK = /^(https?:\/\/|mailto:)/i;

/** Bold, italic and links inside one line; everything else stays plain text (no HTML, no scripts). */
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  const pattern = /(\*\*([^*]+)\*\*|\*([^*]+)\*|_([^_]+)_|\[([^\]]+)\]\(([^)\s]+)\))/g;
  let last = 0;
  let match: RegExpExecArray | null;
  let n = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) out.push(text.slice(last, match.index));
    const key = `${keyBase}-${n++}`;
    if (match[2] !== undefined) out.push(<strong key={key}>{match[2]}</strong>);
    else if (match[3] !== undefined || match[4] !== undefined) out.push(<em key={key}>{match[3] ?? match[4]}</em>);
    else if (match[5] !== undefined && match[6] !== undefined) {
      out.push(
        SAFE_LINK.test(match[6]) ? (
          <a key={key} href={match[6]} target="_blank" rel="noreferrer noopener" className="underline">
            {match[5]}
          </a>
        ) : (
          match[5]
        )
      );
    }
    last = pattern.lastIndex;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Headings 3 and 4, bullet and numbered lists, paragraphs (plan 05, 3.13). */
export function Markdown({ text }: { text: string }): ReactElement {
  const blocks: ReactNode[] = [];
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  let list: { ordered: boolean; items: string[] } | null = null;
  let paragraph: string[] = [];
  const flushParagraph = (): void => {
    if (paragraph.length === 0) return;
    const key = `p${blocks.length}`;
    blocks.push(
      <p key={key} className="my-1.5">
        {paragraph.map((line, index) => (
          <Fragment key={index}>
            {index > 0 && <br />}
            {inline(line, `${key}-${index}`)}
          </Fragment>
        ))}
      </p>
    );
    paragraph = [];
  };
  const flushList = (): void => {
    if (!list) return;
    const key = `l${blocks.length}`;
    const items = list.items.map((item, index) => <li key={index}>{inline(item, `${key}-${index}`)}</li>);
    blocks.push(
      list.ordered ? (
        <ol key={key} className="my-1.5 list-decimal pl-5">
          {items}
        </ol>
      ) : (
        <ul key={key} className="my-1.5 list-disc pl-5">
          {items}
        </ul>
      )
    );
    list = null;
  };
  for (const line of lines) {
    const heading = /^(#{3,4})\s+(.*)$/.exec(line);
    const bullet = /^\s*[-*]\s+(.*)$/.exec(line);
    const numbered = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (heading) {
      flushParagraph();
      flushList();
      const key = `h${blocks.length}`;
      blocks.push(
        heading[1].length === 3 ? (
          <h3 key={key} className="mt-2 mb-1 text-base font-bold">
            {inline(heading[2], key)}
          </h3>
        ) : (
          <h4 key={key} className="mt-2 mb-1 text-sm font-bold">
            {inline(heading[2], key)}
          </h4>
        )
      );
    } else if (bullet || numbered) {
      flushParagraph();
      const ordered = !!numbered;
      if (list && list.ordered !== ordered) flushList();
      list ??= { ordered, items: [] };
      list.items.push((bullet ?? numbered)![1]);
    } else if (line.trim() === '') {
      flushParagraph();
      flushList();
    } else {
      flushList();
      paragraph.push(line);
    }
  }
  flushParagraph();
  flushList();
  return <div className="text-sm leading-relaxed text-[var(--dash-ink)]">{blocks}</div>;
}

// ── Blocks ──────────────────────────────────────────────────────────────────────────────────────

function text(meta: Record<string, unknown>, key: string, fallback = ''): string {
  const value = meta[key];
  return typeof value === 'string' ? value : fallback;
}

export function BlockBody({
  kind,
  meta,
  editing
}: {
  kind: string;
  meta: Record<string, unknown>;
  editing: boolean;
}): ReactElement {
  if (kind === 'header') {
    const large = meta.size !== 'medium';
    const center = meta.align === 'center';
    const subtitle = text(meta, 'subtitle');
    return (
      <div className={clsx('flex h-full flex-col justify-center', center && 'items-center text-center')}>
        <h2 className={clsx('font-extrabold text-[var(--dash-ink)]', large ? 'text-2xl' : 'text-lg')}>
          {text(meta, 'title', 'Header')}
        </h2>
        {subtitle && <p className="mt-0.5 text-sm text-[var(--dash-muted)]">{subtitle}</p>}
      </div>
    );
  }
  if (kind === 'section') {
    const accent = meta.color !== 'neutral';
    const description = text(meta, 'description');
    return (
      <div className="flex h-full flex-col justify-end pb-1">
        <h2 className="text-base font-bold text-[var(--dash-ink)]">{text(meta, 'title', 'Section')}</h2>
        {description && <p className="text-xs text-[var(--dash-muted)]">{description}</p>}
        <div
          className="mt-2 h-0.5 w-full rounded"
          style={{ background: accent ? 'var(--dash-accent)' : 'var(--dash-border)' }}
        />
      </div>
    );
  }
  if (kind === 'divider') {
    const label = text(meta, 'label');
    const line = clsx('h-0 flex-1 border-t', meta.style === 'dashed' && 'border-dashed');
    return (
      <div className="flex h-full items-center gap-3" role="separator">
        <span className={line} style={{ borderColor: 'var(--dash-border)' }} />
        {label && <span className="text-xs font-semibold text-[var(--dash-muted)]">{label}</span>}
        {label && <span className={line} style={{ borderColor: 'var(--dash-border)' }} />}
      </div>
    );
  }
  if (kind === 'spacer') {
    return editing ? (
      <div className="grid h-full place-items-center rounded border border-dashed border-gray-300 text-xs text-gray-400">
        Spacer
      </div>
    ) : (
      <div className="h-full" />
    );
  }
  // Text
  const markdown = text(meta, 'markdown');
  if (!markdown.trim())
    return <p className="text-sm text-[var(--dash-muted)] italic">{editing ? 'Write in the Selected panel.' : ''}</p>;
  return (
    <div className="h-full overflow-auto">
      <Markdown text={markdown} />
    </div>
  );
}

// ── The frame ───────────────────────────────────────────────────────────────────────────────────

function TileMessage({
  icon,
  title,
  lines = [],
  action
}: {
  icon?: ReactNode;
  title: string;
  lines?: string[];
  action?: ReactNode;
}): ReactElement {
  return (
    <div className="grid h-full place-items-center px-3 text-center">
      <div>
        {icon}
        <p className="text-sm font-semibold text-[var(--dash-ink)]">{title}</p>
        {lines.map((line) => (
          <p key={line} className="mt-0.5 text-xs text-[var(--dash-muted)]">
            {line}
          </p>
        ))}
        {action}
      </div>
    </div>
  );
}

export interface ITileFrameProps {
  tile: ITileModel;
  state?: ITileState;
  palette: string[];
  locale?: string;
  currency?: string;
  now: number;
  /** view: the kebab menu; edit: hover brackets, ×, selection */
  menu?: ReactNode;
  editing?: boolean;
  selected?: boolean;
  onRemove?: () => void;
  onRetry?: () => void;
  onPick?: (pick: IChartPick) => void;
  /** Expand and full screen draw the chart without the frame's height limits */
  className?: string;
  style?: CSSProperties;
}

export function TileFrame({
  tile,
  state,
  palette,
  locale,
  currency,
  now,
  menu,
  editing = false,
  selected = false,
  onRemove,
  onRetry,
  onPick,
  className,
  style
}: ITileFrameProps): ReactElement {
  const frame = frameOf(tile.meta);
  const isData = DATA_KINDS.has(tile.kind);
  const data = state?.data;
  const filtered = !!data?.filtered;
  const showHead = isData && frame.showTitle;
  // A Big Number's own label repeats the tile's title (or shows a bare column name): drop it when the
  // title is shown, unless the chart names its metric differently on purpose.
  const ownLabel = typeof tile.config.bigNumberLabel === 'string' ? tile.config.bigNumberLabel.trim() : '';
  const hideOwnLabel = tile.chartType === 'big_number' && showHead && (!ownLabel || ownLabel === tile.title);
  const chartConfig = useMemo(
    () => (hideOwnLabel ? { ...tile.config, bigNumberShowLabel: false } : tile.config),
    [hideOwnLabel, tile.config]
  );
  const tileStyle: CSSProperties = {
    background: frame.background ?? (isData || tile.kind === 'text' ? 'var(--dash-tile)' : 'transparent'),
    borderColor: frame.border && (isData || tile.kind === 'text') ? 'var(--dash-border)' : 'transparent',
    borderRadius: 'var(--dash-radius)',
    ...style
  };

  let body: ReactNode;
  if (!isData) {
    body = <BlockBody kind={tile.kind} meta={tile.meta} editing={editing} />;
  } else if (tile.forbidden) {
    body = (
      <TileMessage
        icon={<Lock className="mx-auto mb-1.5 h-5 w-5 text-[var(--dash-muted)]" aria-hidden />}
        title="You don't have access to this chart."
      />
    );
  } else if (tile.missing) {
    body = (
      <TileMessage title="This chart was deleted." lines={editing ? ['Remove the tile, or pick another chart.'] : []} />
    );
  } else if (tile.kind === 'kpi' && !tile.datasetId) {
    body = <TileMessage title="Choose a dataset and a metric" lines={['in the Selected panel.']} />;
  } else if (!data && (state?.loading ?? true)) {
    body = <Skeleton className="h-full w-full" />;
  } else if (data?.status === 'error') {
    body = (
      <TileMessage
        icon={<TriangleAlert className="mx-auto mb-1.5 h-5 w-5 text-red-500" aria-hidden />}
        title="This chart couldn't load."
        lines={data.error ? [data.error.message] : []}
        action={
          onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-[var(--dash-accent)] hover:underline"
            >
              <RotateCw className="h-3 w-3" aria-hidden />
              Try again
            </button>
          )
        }
      />
    );
  } else if (data?.status === 'no_viewer_column') {
    // An embed that limits rows by viewer (plan 06, 4.4): this chart's dataset lacks the column, so it
    // shows nothing rather than rows that aren't the viewer's.
    body = (
      <TileMessage
        icon={<Lock className="mx-auto mb-1.5 h-5 w-5 text-[var(--dash-muted)]" aria-hidden />}
        title="Not shown in this embed."
        lines={data.error ? [data.error.message] : []}
      />
    );
  } else if (data && (data.rows ?? []).length === 0) {
    body = <TileMessage title="No data for these filters." />;
  } else if (data && tile.chartType) {
    body = (
      <Suspense fallback={<Skeleton className="h-full w-full" />}>
        <ChartView
          chartType={tile.chartType}
          reply={{
            rows: data.rows ?? [],
            columns: data.columns ?? [],
            metricFormats: data.metricFormats,
            notAdditive: data.notAdditive,
            labels: data.labels,
            periodToDate: data.periodToDate,
            currency: data.currency,
            fx: data.fx
          }}
          config={chartConfig}
          palette={palette}
          locale={locale}
          currency={currency}
          onPick={onPick}
          fxNote={false}
        />
      </Suspense>
    );
  } else {
    body = <Skeleton className="h-full w-full" />;
  }

  // A converted tile says so in its footer (ChartView's own note is turned off above to save the room).
  const fx = isData && data?.status === 'ok' ? readFx(data.fx) : null;
  // The public link has no "Updated" time, so the tag can be the footer's first word (no dot before it then).
  const ago = updatedAgo(data?.summary?.computed_at ?? null, now);
  const fxFirst = !ago && !state?.refreshing && !data?.truncated;
  const footer = isData && data?.status === 'ok' && (
    <p className="mt-1.5 flex flex-none items-center gap-1.5 truncate text-[0.6875rem] text-[var(--dash-muted)]">
      <span className="truncate">
        {ago}
        {state?.refreshing ? ' · refreshing' : ''}
      </span>
      {data.truncated && (
        <span className="truncate">· Showing the first {data.row_count.toLocaleString(locale)} rows</span>
      )}
      {fx && <FxTag fx={fx} first={fxFirst} />}
    </p>
  );

  return (
    <div
      className={clsx(
        'group/tile relative flex h-full w-full min-w-0 flex-col overflow-hidden border',
        PADDING[frame.padding],
        selected && 'ring-2 ring-[var(--dash-accent)]',
        className
      )}
      style={tileStyle}
      data-tile={tile.key}
    >
      {editing && (
        <>
          {/* Corner brackets on hover and while selected, so the tile's edges show while editing. */}
          {(
            [
              'top-0 left-0 border-t-2 border-l-2',
              'top-0 right-0 border-t-2 border-r-2',
              'bottom-0 left-0 border-b-2 border-l-2',
              'right-0 bottom-0 border-r-2 border-b-2'
            ] as const
          ).map((corner) => (
            <span
              key={corner}
              aria-hidden
              className={clsx(
                'pointer-events-none absolute z-10 h-3 w-3 border-[var(--dash-accent)] transition-opacity',
                corner,
                selected ? 'opacity-100' : 'opacity-0 group-hover/tile:opacity-100'
              )}
            />
          ))}
          {onRemove && (
            <button
              type="button"
              aria-label={`Remove ${tile.title ?? 'tile'}`}
              onMouseDown={(event) => event.stopPropagation()}
              onClick={(event) => {
                event.stopPropagation();
                onRemove();
              }}
              className={clsx(
                'dash-no-drag absolute top-1.5 right-1.5 z-20 grid h-6 w-6 place-items-center rounded-full border border-gray-200 bg-white text-gray-600 shadow-sm transition-opacity hover:text-red-600',
                selected ? 'opacity-100' : 'opacity-0 group-hover/tile:opacity-100 focus:opacity-100'
              )}
            >
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          )}
        </>
      )}
      {(showHead || (isData && menu)) && (
        <div
          className={clsx(
            'dash-drag-handle mb-1.5 flex min-w-0 flex-none items-center gap-1.5',
            editing && 'cursor-move'
          )}
        >
          {showHead && (
            <h3
              className="min-w-0 truncate text-[0.9375rem] font-semibold text-[var(--dash-ink)]"
              title={tile.title ?? undefined}
            >
              {tile.title ?? 'Untitled'}
            </h3>
          )}
          {showHead && tile.description && (
            <Tooltip label={tile.description} side="top">
              <span className="flex-none text-[var(--dash-muted)]" tabIndex={0} aria-label={tile.description}>
                <Info className="h-3.5 w-3.5" aria-hidden />
              </span>
            </Tooltip>
          )}
          {filtered && (
            <span className="flex-none rounded-full bg-emerald-50 px-2 py-0.5 text-[0.625rem] font-bold text-emerald-700">
              Filtered
            </span>
          )}
          <span className="flex-1" />
          {menu}
        </div>
      )}
      {!showHead && editing && isData && (
        <div className="dash-drag-handle absolute inset-x-0 top-0 z-[5] h-5 cursor-move" />
      )}
      <div className="relative min-h-0 flex-1">{body}</div>
      {footer}
    </div>
  );
}

/**
 * A converted tile's footer tag: "· In EUR", and "No rate for GBP" when a currency had no rate (its amounts
 * are empty). The whole note (how the amounts were converted) is the tag's tooltip, and its text for screen
 * readers; the print page shows the tag as it is.
 */
function FxTag({ fx, first = false }: { fx: IFxNote; first?: boolean }): ReactElement {
  const text = fxText(fx);
  const sentence = fxSentence(fx);
  return (
    <Tooltip label={<span className="block max-w-[18rem] whitespace-normal">{sentence}</span>} side="top">
      <span
        tabIndex={0}
        aria-label={sentence}
        className="inline-flex min-w-0 flex-none items-center gap-1 rounded outline-none focus-visible:ring-2 focus-visible:ring-[var(--dash-accent)]"
      >
        {!first && <span aria-hidden>·</span>}
        {fx.missing.length > 0 || text.missing ? (
          <TriangleAlert className="h-3 w-3 flex-none text-amber-600" aria-hidden />
        ) : (
          <Coins className="h-3 w-3 flex-none" aria-hidden />
        )}
        <span className="truncate">
          {text.short}
          {fx.missing.length > 0 && `, no rate for ${fx.missing.join(', ')}`}
        </span>
      </span>
    </Tooltip>
  );
}

/** The kebab button that opens a tile's menu (accessible name: "Options for {title}"). */
export function KebabButton({ title }: { title: string }): ReactElement {
  return (
    <span className="grid h-7 w-7 place-items-center rounded-md text-[var(--dash-muted)] opacity-0 transition-opacity group-hover/tile:opacity-100 group-focus-within/tile:opacity-100 hover:bg-black/5">
      <MoreVertical className="h-4 w-4" aria-hidden />
      <span className="sr-only">Options for {title}</span>
    </span>
  );
}
