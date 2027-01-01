/**
 * The dashboard canvas (plan 05, 3.11, 3.27 and 3.35) on react-grid-layout: 12 columns, rows 46 px, 12 px
 * between tiles and around the edge (all scaled with the UI).
 *
 * - View mode: the saved layout as it is. Between 768 and 1,024 px tiles narrower than 4 columns widen to 6;
 *   under 768 px the tiles stack in one column in reading order and keep their height.
 * - Edit mode: drag by the title bar (`.dash-drag-handle`), resize by the corners and edges, drop new tiles
 *   from the Add panel. "Auto-arrange tiles" on: tiles float up to fill gaps (vertical compaction). Off (the
 *   default): a tile only goes where there's room and the others don't move.
 * - Every tile's element is registered with the tile-data hook, which loads it when it scrolls into view.
 */
import 'react-grid-layout/css/styles.css';
import clsx from 'clsx';
import { ReactElement, ReactNode, RefObject, useMemo } from 'react';
import GridLayout, { Layout, LayoutItem, noCompactor, useContainerWidth, verticalCompactor } from 'react-grid-layout';
import { scaled } from '../../shared/utils/ui-scale';
import { COLUMNS, GAP, IBox, MAX_H, minSize, readingOrder, ROW_HEIGHT, tileHeight } from './dashboards-logic';

export interface IGridTile extends IBox {
  key: string;
  kind: string;
}

/** What the Add panel is dragging onto the canvas, so the drop shadow has its size. */
export interface IDropPayload {
  kind: string;
  chartId?: number | null;
  w: number;
  h: number;
}

export interface IDashboardGridProps {
  tiles: IGridTile[];
  renderTile: (key: string) => ReactNode;
  register?: (key: string) => (element: HTMLElement | null) => void;
  editing?: boolean;
  autoArrange?: boolean;
  /** edit mode: every move or resize that ends, with the new boxes by key */
  onLayout?: (boxes: Record<string, IBox>) => void;
  /** edit mode: something from the Add panel was dropped at this cell */
  dropping?: IDropPayload | null;
  onDrop?: (payload: IDropPayload, at: { x: number; y: number }) => void;
  /** edit mode: a click on empty canvas */
  onBackground?: () => void;
  empty?: ReactNode;
  className?: string;
}

const DROP_KEY = '__dropping__';

/** 768 to 1,024 px: a tile narrower than 4 columns widens to 6 (3.35); the compactor then settles overlaps. */
function widened(tiles: IGridTile[]): IGridTile[] {
  return tiles.map((tile) =>
    tile.w < 4
      ? { ...tile, w: Math.min(6, COLUMNS - Math.min(tile.x, COLUMNS - 6)), x: Math.min(tile.x, COLUMNS - 6) }
      : tile
  );
}

function boxesOf(layout: Layout): Record<string, IBox> {
  const out: Record<string, IBox> = {};
  for (const item of layout) {
    if (item.i === DROP_KEY) continue;
    out[item.i] = { x: item.x, y: item.y, w: item.w, h: item.h };
  }
  return out;
}

export function DashboardGrid({
  tiles,
  renderTile,
  register,
  editing = false,
  autoArrange = false,
  onLayout,
  dropping = null,
  onDrop,
  onBackground,
  empty,
  className
}: IDashboardGridProps): ReactElement {
  const { width, containerRef, mounted } = useContainerWidth({ initialWidth: 1200 });
  const phone = !editing && width > 0 && width < 768;
  const medium = !editing && width >= 768 && width < 1024;
  const shown = medium ? widened(tiles) : tiles;

  const layout = useMemo<LayoutItem[]>(
    () =>
      shown.map((tile) => {
        const min = minSize(tile.kind);
        return {
          i: tile.key,
          x: tile.x,
          y: tile.y,
          w: tile.w,
          h: tile.h,
          minW: min.w,
          minH: min.h,
          maxW: COLUMNS,
          maxH: MAX_H,
          static: !editing
        };
      }),
    [shown, editing]
  );

  // A move or resize that ends: compare with where tiles were, so a plain click never marks the document dirty.
  const commit = (next: Layout): void => {
    if (!onLayout) return;
    const boxes = boxesOf(next);
    const moved = tiles.some((tile) => {
      const box = boxes[tile.key];
      return box && (box.x !== tile.x || box.y !== tile.y || box.w !== tile.w || box.h !== tile.h);
    });
    if (moved) onLayout(boxes);
  };

  if (tiles.length === 0 && !dropping) {
    return (
      <div
        ref={containerRef as RefObject<HTMLDivElement>}
        className={clsx('min-h-[18rem]', className)}
        onClick={onBackground}
      >
        {empty}
      </div>
    );
  }

  if (phone) {
    return (
      <div
        ref={containerRef as RefObject<HTMLDivElement>}
        className={clsx('flex flex-col', className)}
        style={{ gap: scaled(GAP), padding: scaled(GAP) }}
      >
        {readingOrder(tiles).map((tile) => (
          <div
            key={tile.key}
            ref={register?.(tile.key)}
            style={{ height: scaled(tileHeight(Math.min(tile.h, tile.kind === 'kpi' ? tile.h : 8))) }}
            className="min-w-0"
          >
            {renderTile(tile.key)}
          </div>
        ))}
      </div>
    );
  }

  const margin = scaled(GAP);
  return (
    <div
      ref={containerRef as RefObject<HTMLDivElement>}
      className={clsx('dash-grid relative', editing && 'dash-grid-editing', className)}
      onClick={(event) => {
        // Only clicks on the canvas itself, not on a tile.
        if (onBackground && !(event.target as HTMLElement).closest('.react-grid-item')) onBackground();
      }}
    >
      {mounted && (
        <GridLayout
          width={width}
          layout={layout}
          className={clsx(editing && 'min-h-[24rem]')}
          gridConfig={{
            cols: COLUMNS,
            rowHeight: scaled(ROW_HEIGHT),
            margin: [margin, margin],
            containerPadding: [margin, margin],
            maxRows: Infinity
          }}
          dragConfig={{
            enabled: editing,
            handle: '.dash-drag-handle',
            cancel: '.dash-no-drag',
            bounded: false,
            threshold: 3
          }}
          resizeConfig={{ enabled: editing, handles: ['s', 'e', 'w', 'n', 'se', 'sw', 'ne', 'nw'] }}
          dropConfig={{
            enabled: editing && !!dropping,
            defaultItem: { i: DROP_KEY, w: dropping?.w ?? 6, h: dropping?.h ?? 6 },
            onDragOver: () => (dropping ? { w: dropping.w, h: dropping.h } : false)
          }}
          compactor={
            editing
              ? autoArrange
                ? verticalCompactor
                : { ...noCompactor, preventCollision: true }
              : medium
                ? verticalCompactor
                : noCompactor
          }
          onDragStop={(next) => commit(next)}
          onResizeStop={(next) => commit(next)}
          onDrop={(_next, item) => {
            if (dropping && item && onDrop) onDrop(dropping, { x: item.x, y: item.y });
          }}
        >
          {shown.map((tile) => (
            <div key={tile.key} className="min-w-0">
              <div ref={register?.(tile.key)} className="h-full w-full">
                {renderTile(tile.key)}
              </div>
            </div>
          ))}
        </GridLayout>
      )}
    </div>
  );
}
