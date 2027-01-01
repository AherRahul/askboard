/**
 * The maps on screen: loads the world map once, registers it with ECharts, draws the option (geo.ts for
 * the Filled map, geo-points.ts for the Bubble, Density and Flow maps), and adds the zoom buttons ("Zoom
 * in", "Zoom out", "Reset the view") when geoZoomControls is on. Scrolling and dragging also zoom and pan.
 * Regions or rows that are not on the map are listed under it.
 */
import { Minus, Plus, RotateCcw } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type ReactElement } from 'react';
import { Spinner } from '../../../shared/ui/spinner';
import type { IChartTheme } from '../../../shared/utils/chart-theme';
import { scaled } from '../../../shared/utils/ui-scale';
import type { ChartConfig, IChartReply } from './chart-view';
import { typeName } from './chart-types';
import { ScreenReaderTable } from './data-table';
import { EChartBox, type EChart, type IChartPick } from './echart-box';
import { echarts } from './echarts-setup';
import { geoOption, loadWorldMap, WORLD_MAP, worldMatcher, type IWorldMap } from './geo';
import { pointMapOption, POINT_MAPS } from './geo-points';
import { POINTS_GEO } from './geo-points-kit';
import { readBool, readString } from './option-kit';
import { useBoxSize, type IBoxSize } from './use-box-size';
import { ChartMessage } from './chart-message';

interface IGeoViewProps {
  /** geo (the Filled map) or one of the point maps */
  chartType?: string;
  reply: IChartReply;
  config: ChartConfig;
  theme: IChartTheme;
  locale?: string;
  currency?: string;
  onPick?: (pick: IChartPick) => void;
}

let registered = false;

/**
 * The map in a box that is always measured: the point maps size their bubbles, heat spots and keys to it,
 * so a small dashboard tile doesn't get bubbles meant for the full editor.
 */
export function GeoView(props: IGeoViewProps): ReactElement {
  const [box, size] = useBoxSize<HTMLDivElement>();
  return (
    <div ref={box} className="h-full w-full min-w-0">
      <GeoMap {...props} size={size} />
    </div>
  );
}

function GeoMap({
  chartType = 'geo',
  reply,
  config,
  theme,
  locale,
  currency,
  onPick,
  size
}: IGeoViewProps & { size: IBoxSize | null }): ReactElement {
  const points = POINT_MAPS.has(chartType);
  // Only the point maps lay out in pixels; the Filled map isn't rebuilt when its box changes.
  const pointSize = points ? size : null;
  // The point maps only have the world map: their coordinates place them on it whatever MAP says.
  const world = points || readString(config, 'geoMap', 'world') === 'world';
  const [map, setMap] = useState<IWorldMap | null>(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState(0);
  const chart = useRef<EChart | null>(null);

  useEffect(() => {
    if (!world) return;
    let live = true;
    loadWorldMap()
      .then((loaded) => {
        if (!registered) {
          echarts.registerMap(WORLD_MAP, loaded.geoJson as unknown as Parameters<typeof echarts.registerMap>[1]);
          registered = true;
        }
        if (live) setMap(loaded);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [world]);

  const built = useMemo(() => {
    if (world && !map) return null;
    if (points && !pointSize) return null;
    const match = map ? worldMatcher(map) : () => null;
    const ctx = {
      chartType,
      rows: reply.rows,
      columns: reply.columns,
      config,
      metricFormats: reply.metricFormats,
      labels: reply.labels,
      theme,
      locale,
      currency,
      px: scaled,
      size: pointSize ?? undefined
    };
    return points ? pointMapOption(ctx) : geoOption(ctx, match);
  }, [chartType, points, world, map, reply, config, theme, locale, currency, pointSize]);

  if (failed)
    return (
      <ChartMessage title="The map could not be loaded." lines={['Check the connection and refresh the preview.']} />
    );
  if (!built) {
    return (
      <div className="grid h-full place-items-center">
        <Spinner className="h-5 w-5 text-blue-600" />
      </div>
    );
  }
  if (!built.option) return <ChartMessage title={built.message?.title ?? ''} lines={built.message?.lines} />;

  const zoom = (factor: number) => {
    const instance = chart.current;
    if (!instance) return;
    // The Filled map zooms its map series; the point maps zoom the geo component under their points.
    const current = instance.getOption() as { series?: { zoom?: number }[]; geo?: { zoom?: number }[] };
    const now = (points ? current.geo?.[0]?.zoom : current.series?.[0]?.zoom) ?? 1;
    const next = Math.min(points ? 24 : 16, Math.max(points ? 0.5 : 1, now * factor));
    instance.setOption(
      points ? { geo: [{ id: POINTS_GEO, zoom: next }] } : { series: [{ id: 'filled-map', zoom: next }] }
    );
  };
  // A click means a region, or a named bubble; heat and flow marks are no category to filter by.
  const named = chartType === 'geo_bubble' && Boolean(config.geoBubbleLabelColumn);
  const pick = chartType === 'geo' || named ? onPick : undefined;

  return (
    <div className="flex h-full w-full min-w-0 flex-col">
      <div className="relative min-h-0 flex-1">
        {/* A new box on "Reset the view" draws the map afresh at its first zoom. */}
        <EChartBox
          key={view}
          option={built.option}
          label={typeName(chartType)}
          onChart={(instance) => (chart.current = instance)}
          onPick={pick}
        />
        {readBool(config, 'geoZoomControls', true) && (
          <div className="absolute top-1 right-1 flex flex-col overflow-hidden rounded-md border border-gray-200 bg-white shadow-sm">
            <button
              type="button"
              aria-label="Zoom in"
              title="Zoom in"
              onClick={() => zoom(1.5)}
              className="grid h-7 w-7 place-items-center text-gray-600 hover:bg-gray-50"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden />
            </button>
            <button
              type="button"
              aria-label="Zoom out"
              title="Zoom out"
              onClick={() => zoom(1 / 1.5)}
              className="grid h-7 w-7 place-items-center border-t border-gray-200 text-gray-600 hover:bg-gray-50"
            >
              <Minus className="h-3.5 w-3.5" aria-hidden />
            </button>
            <button
              type="button"
              aria-label="Reset the view"
              title="Reset the view"
              onClick={() => setView((count) => count + 1)}
              className="grid h-7 w-7 place-items-center border-t border-gray-200 text-gray-600 hover:bg-gray-50"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        )}
      </div>
      {built.note && <p className="mt-2 flex-none text-xs text-gray-500">{built.note}</p>}
      <ScreenReaderTable
        reply={reply}
        config={config}
        caption={`${typeName(chartType)} data`}
        locale={locale}
        currency={currency}
      />
    </div>
  );
}
