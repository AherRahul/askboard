/**
 * What the three point maps in geo-points.ts (Bubble map, Density map and Flow map) share: placing a row by
 * its latitude and longitude, the view fitted to the points' extent, the world map drawn under them, and the
 * note or message for rows that can't be placed.
 */
import { formatNumber, toNumber } from '../format';
import { clamp, message, rowsText } from './drawing-kit';
import { WORLD_MAP } from './geo';
import { pxOf, readBool, type IBuilt, type IRenderContext, type Row } from './option-kit';

/** The geo component's id, for the zoom buttons. */
export const POINTS_GEO = 'points-geo';

/** A latitude and longitude that can be placed on the map, as [longitude, latitude]. */
export function placeOf(lat: unknown, lon: unknown): [number, number] | null {
  const y = toNumber(lat);
  const x = toNumber(lon);
  if (x === null || y === null || Math.abs(y) > 90 || Math.abs(x) > 180) return null;
  return [x, y];
}

/**
 * The part of the world to show: the points' extent with a margin of a sixth of its span (at least two
 * degrees), never narrower than ten degrees, kept on the map. As ECharts' boundingCoords: [[west, north],
 * [east, south]].
 */
export function viewOf(places: [number, number][]): [[number, number], [number, number]] {
  const lons = places.map((place) => place[0]);
  const lats = places.map((place) => place[1]);
  let west = Math.min(...lons);
  let east = Math.max(...lons);
  let south = Math.min(...lats);
  let north = Math.max(...lats);
  const widen = (low: number, high: number, least: number): [number, number] => {
    const span = Math.max(high - low, least);
    const middle = (low + high) / 2;
    const margin = Math.max(span / 6, 2);
    return [middle - span / 2 - margin, middle + span / 2 + margin];
  };
  [west, east] = widen(west, east, 10);
  [south, north] = widen(south, north, 8);
  return [
    [clamp(west, -180, 180), clamp(north, -85, 85)],
    [clamp(east, -180, 180), clamp(south, -85, 85)]
  ];
}

/** "3 rows aren't on the map: no usable latitude and longitude." with a hint when the two look swapped. */
export function missingNote(missing: number, swapped: boolean): string | null {
  if (!missing) return null;
  const head = `${rowsText(missing)} ${missing === 1 ? "isn't" : "aren't"} on the map: no latitude between -90 and 90 with a longitude between -180 and 180.`;
  return swapped ? `${head} Latitude and longitude may be the wrong way round.` : head;
}

export function nothingPlaced(total: number, swapped: boolean): IBuilt {
  return message(
    total === 1
      ? "The one row can't be placed on the map."
      : `None of the ${total.toLocaleString('en-US')} rows can be placed on the map.`,
    [
      'Latitude must be a number between -90 and 90, and longitude between -180 and 180.',
      swapped ? 'The two columns may be the wrong way round: swap them in the DATA tab.' : ''
    ].filter(Boolean)
  );
}

/** Whether rows that fail would fit with latitude and longitude swapped (a common mix-up). */
export function looksSwapped(rows: Row[], latColumn: string, lonColumn: string): boolean {
  let fails = 0;
  let fitSwapped = 0;
  for (const row of rows) {
    if (placeOf(row[latColumn], row[lonColumn])) continue;
    fails += 1;
    if (placeOf(row[lonColumn], row[latColumn])) fitSwapped += 1;
  }
  return fails > 0 && fitSwapped / fails > 0.8;
}

/** The world map under the points: land in the empty colour, borders in the surface colour, view fitted. */
export function geoPiece(ctx: IRenderContext, places: [number, number][]): Record<string, unknown> {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const view = viewOf(places);
  const middle = (view[0][1] + view[1][1]) / 2;
  return {
    id: POINTS_GEO,
    map: WORLD_MAP,
    roam: readBool(config, 'geoZoomControls', true),
    scaleLimit: { min: 0.5, max: 24 },
    boundingCoords: view,
    // Degrees of longitude shrink away from the equator: squash the map by the view's middle latitude.
    aspectScale: clamp(Math.cos((middle * Math.PI) / 180), 0.55, 1),
    left: px(8),
    right: px(8),
    top: px(8),
    bottom: px(8),
    silent: true,
    itemStyle: {
      areaColor: theme.empty,
      borderColor: theme.surface,
      borderWidth: readBool(config, 'geoShowBorders', true) ? 0.6 : 0
    },
    emphasis: { disabled: true },
    select: { disabled: true },
    label: { show: false }
  };
}

export function coordinateText(place: [number, number]): string {
  return `${formatNumber(place[1], { decimals: 3 })}, ${formatNumber(place[0], { decimals: 3 })}`;
}
