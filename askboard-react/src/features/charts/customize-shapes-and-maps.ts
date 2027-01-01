/**
 * The CUSTOMIZE sections of eleven types drawn after Batch A: Beeswarm, Hexbin, Parallel coordinates, Chord,
 * Circle packing, Pie (3D), Bar (3D), Pivot cube and the three point maps (Bubble map, Density map and Flow
 * map). customize-schema.ts lists them with the other drawn types; every key here is read by the matching
 * builder in renderers/ (options-distribution.ts, options-hexbin.ts, options-flow.ts, options-3d.ts,
 * options-bar3d.ts, pivot-cube-view.tsx with pivot.ts, and geo-points.ts), and each default is the one the builder falls back to, so a chart looks the
 * same before and after its settings are opened.
 *
 * Like customize-time-and-ranking.ts, the small control makers repeat customize-schema.ts's on purpose: this
 * file only imports its types, so the two modules never import each other.
 */
import type { ChartConfig, IControl, IOption, ISection } from './customize-schema';
import { RAMPS } from './renderers/geo';

const options = (...pairs: [string, string][]): IOption[] => pairs.map(([label, value]) => ({ label, value }));

const text = (key: string, label: string, placeholder = label): IControl => ({ key, label, kind: 'text', placeholder });
const number = (key: string, label: string, extra: Partial<IControl> = {}): IControl => ({
  key,
  label,
  kind: 'number',
  ...extra
});
const toggle = (key: string, label: string, defaultValue: boolean, extra: Partial<IControl> = {}): IControl => ({
  key,
  label,
  kind: 'toggle',
  defaultValue,
  ...extra
});
const select = (
  key: string,
  label: string,
  choices: IOption[],
  defaultValue: string,
  extra: Partial<IControl> = {}
): IControl => ({ key, label, kind: 'select', options: choices, defaultValue, ...extra });
const color = (key: string, label: string, defaultValue: string, extra: Partial<IControl> = {}): IControl => ({
  key,
  label,
  kind: 'color',
  defaultValue,
  ...extra
});
/** A list setting typed as "A, B, C". */
const list = (key: string, label: string, placeholder: string, extra: Partial<IControl> = {}): IControl => ({
  key,
  label,
  kind: 'list',
  placeholder,
  read: (config) => (Array.isArray(config[key]) ? (config[key] as unknown[]).join(', ') : String(config[key] ?? '')),
  write: (value) => {
    const items = String(value ?? '')
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean);
    return { [key]: items.length ? items : null };
  },
  ...extra
});

/**
 * A number the builder keeps as a fraction (0.6) or in radians, shown in the unit people think in (60 %,
 * 1.7 degrees). `factor` turns the stored value into the shown one; an empty box clears the key.
 */
function scaled(key: string, label: string, stored: number, factor: number, extra: Partial<IControl> = {}): IControl {
  const round = (value: number) => Math.round(value * 10) / 10;
  return number(key, label, {
    defaultValue: round(stored * factor),
    read: (config) => {
      const value = Number(config[key]);
      return config[key] === undefined || config[key] === null || !Number.isFinite(value)
        ? round(stored * factor)
        : round(value * factor);
    },
    write: (value) => {
      const shown = value === '' || value === null || value === undefined ? NaN : Number(value);
      return { [key]: Number.isFinite(shown) ? shown / factor : null };
    },
    ...extra
  });
}

const general = (placeholder = 'Chart title'): ISection => ({
  title: 'GENERAL SETTINGS',
  controls: [text('title', placeholder), text('subtitle', 'Subtitle')]
});
const format = (title = 'VALUE FORMAT'): ISection => ({
  title,
  controls: [{ key: 'yFormat', label: 'Number format', kind: 'editor', editor: 'format' }]
});
const formatEditor = (): IControl => ({ key: 'yFormat', label: 'Number format', kind: 'editor', editor: 'format' });
const tooltip = (): IControl => toggle('tooltipEnabled', 'Show tooltip', true);
const gridlines = (label = 'Show gridlines'): IControl => toggle('showGrid', label, true);
const legend = (choices: IOption[], defaultValue = 'bottom'): IControl =>
  select('legendPosition', 'Legend', choices, defaultValue);
const LEGEND_FULL = options(
  ['Top', 'top'],
  ['Bottom', 'bottom'],
  ['Left', 'left'],
  ['Right', 'right'],
  ['None', 'none']
);
const LEGEND_LINE = options(['Top', 'top'], ['Bottom', 'bottom'], ['None', 'none']);
const DIRECTION = options(['Descending', 'desc'], ['Ascending', 'asc']);
const CAMERA = options(['Front', 'front'], ['Isometric', 'isometric'], ['From above', 'top']);
const FINISH = options(['Glossy', 'glossy'], ['Matte', 'matte']);

/** True when a field slot holds a column (a list of one, or a name). */
const filled = (value: unknown): boolean => (Array.isArray(value) ? value.length > 0 : Boolean(value));

// ── Distribution and correlation ────────────────────────────────────────────────────────────────

function beeswarm(): ISection[] {
  return [
    general(),
    {
      title: 'SWARM',
      controls: [
        number('beeswarmPointSize', 'Dot size (px)', { defaultValue: 6, min: 2, max: 24 }),
        number('beeswarmSpacing', 'Space between dots (px)', {
          defaultValue: 6,
          min: 1,
          max: 40,
          help: 'From one dot centre to the next. Less than the dot size lets dots overlap a little.'
        }),
        select(
          'beeswarmSort',
          'Order of groups',
          options(['Name', 'name'], ['Median, highest first', 'median']),
          'name'
        ),
        list('seriesOrder', 'Manual order', 'Manual order: A, B, C'),
        toggle('beeswarmShowMedian', 'Show the median of each group', true)
      ]
    },
    { title: 'DISPLAY', controls: [gridlines(), tooltip(), text('xAxisTitle', 'Value axis title')] },
    format()
  ];
}

function hexbin(): ISection[] {
  return [
    general(),
    {
      title: 'HEXAGONS',
      controls: [
        number('hexbinRadius', 'Hexagon size (px)', { defaultValue: 12, min: 4, max: 60 }),
        number('hexbinMinCount', 'Hide hexagons with fewer points than', { defaultValue: 1, min: 1 }),
        select(
          'hexbinShadeBy',
          'Shade by',
          options(['Total point size', 'total'], ['Average point size', 'average']),
          'total',
          { when: (config: ChartConfig) => filled(config.size) }
        ),
        select(
          'hexbinScale',
          'Colour spacing',
          options(['Linear', 'linear'], ['Square root', 'sqrt'], ['Logarithmic', 'log']),
          'sqrt',
          { help: 'Square root or logarithmic spacing keeps a few crowded hexagons from washing out the rest.' }
        ),
        toggle('hexbinShowLegend', 'Show the key', true)
      ]
    },
    {
      title: 'DISPLAY',
      controls: [gridlines(), tooltip(), text('xAxisTitle', 'X axis title'), text('yAxisTitle', 'Y axis title')]
    },
    format()
  ];
}

function parallel(): ISection[] {
  return [
    general(),
    {
      title: 'LINES',
      controls: [
        toggle('parallelSmooth', 'Smooth lines', false),
        number('parallelOpacity', 'Line opacity (%)', {
          placeholder: 'Auto',
          min: 5,
          max: 100,
          help: 'Leave empty to fade the lines as there are more of them.'
        }),
        list('seriesOrder', 'Manual order', 'Manual order: A, B, C')
      ]
    },
    { title: 'DISPLAY', controls: [legend(LEGEND_LINE), tooltip()] },
    format()
  ];
}

// ── Flow and part of a whole ────────────────────────────────────────────────────────────────────

function chord(): ISection[] {
  return [
    general(),
    {
      title: 'CHORD',
      controls: [
        select(
          'chordSort',
          'Order around the circle',
          options(['Most traffic first', 'traffic'], ['Name', 'name'], ['As in the data', 'none']),
          'traffic'
        ),
        scaled('chordPadAngle', 'Gap between places (degrees)', 0.03, 180 / Math.PI, { min: 0, max: 17, step: 0.5 }),
        scaled('chordInnerRadius', 'Inner edge of the ring (%)', 0.9, 100, {
          min: 50,
          max: 98,
          help: 'Lower makes the outer ring thicker.'
        }),
        scaled('chordRibbonOpacity', 'Ribbon opacity (%)', 0.6, 100, { min: 5, max: 100 }),
        toggle('chordShowLabels', 'Show names', true),
        tooltip()
      ]
    },
    format()
  ];
}

function circlePack(): ISection[] {
  return [
    general(),
    {
      title: 'CIRCLES',
      controls: [
        number('circlePackPadding', 'Space between circles (px)', { defaultValue: 4, min: 0, max: 24 }),
        toggle('circlePackShowLabels', 'Show names', true),
        number('circlePackLabelThreshold', 'Name circles from this radius (px)', {
          defaultValue: 14,
          min: 4,
          max: 80,
          help: 'Smaller circles keep their name for the tooltip.'
        }),
        list('seriesOrder', 'Manual order of parents', 'Manual order: A, B, C'),
        tooltip()
      ]
    },
    format()
  ];
}

/** The Pie's own slice, label and sort settings, which the 3D pie reads the same way (options-parts.ts). */
function pieSettings(): ISection[] {
  return [
    {
      title: 'SLICE HANDLING',
      controls: [
        select('pieBlankMode', 'Blank slices', options(['Group as Blank', 'blank'], ['Hide', 'hide']), 'blank'),
        select(
          'pieNegativeMode',
          'Negative values',
          options(['Hide', 'hide'], ['Absolute', 'absolute'], ['Show error', 'error']),
          'hide'
        ),
        list('seriesOrder', 'Manual order', 'Manual order: A, B, C')
      ]
    },
    {
      title: 'LABELS AND TOOLTIP',
      controls: [
        select(
          'pieLabelMode',
          'Labels',
          options(
            ['None', 'none'],
            ['Name', 'name'],
            ['Value', 'value'],
            ['Percent', 'percent'],
            ['Name + value', 'name_value'],
            ['Name + percent', 'name_percent']
          ),
          'name_percent'
        ),
        number('pieMinLabelPercent', 'Hide labels under %', { placeholder: 'Hide labels under %', min: 0, max: 100 }),
        number('pieMaxLabelChars', 'Max label chars', { defaultValue: 18, min: 2 }),
        tooltip(),
        toggle('pieShowTooltipPercent', 'Tooltip percent', true),
        legend(LEGEND_FULL)
      ]
    },
    {
      title: 'SORT AND GROUP',
      controls: [
        select('pieSortBy', 'Sort by', options(['Value', 'value'], ['Name', 'name'], ['None', 'none']), 'value'),
        select('pieSortDir', 'Direction', DIRECTION, 'desc'),
        number('pieTopN', 'Top N', { placeholder: 'All', min: 1, help: 'The rest go to the Other slice.' }),
        number('pieOtherPercent', 'Other under %', { placeholder: 'Off', min: 0, max: 100 }),
        text('pieOtherLabel', 'Other slice label', 'Other')
      ]
    }
  ];
}

function pie3d(): ISection[] {
  return [
    general(),
    {
      title: '3D DISPLAY',
      controls: [
        select('pie3dCameraPreset', 'Camera', CAMERA, 'isometric'),
        number('pie3dDepth', 'Thickness', { defaultValue: 1, min: 0, max: 3, step: 0.25 }),
        select('pie3dMaterial', 'Finish', FINISH, 'glossy'),
        number('pie3dExplode', 'Pull slices apart (px)', { defaultValue: 0, min: 0, max: 40 }),
        number('pieInnerRadius', 'Donut hole (%)', { defaultValue: 0, min: 0, max: 85 }),
        number('pieStartAngle', 'Start angle', { defaultValue: 90 }),
        toggle('pie3dShowFloorGrid', 'Floor rings', false)
      ]
    },
    ...pieSettings(),
    format()
  ];
}

function bar3d(): ISection[] {
  const depth = (config: ChartConfig) => (config.bar3dSeriesLayout ?? 'depth') === 'depth';
  return [
    general(),
    {
      title: '3D DISPLAY',
      controls: [
        select(
          'bar3dSeriesLayout',
          'Series',
          options(['One row each, front to back', 'depth'], ['Side by side', 'grouped'], ['Stacked', 'stacked']),
          'depth'
        ),
        select('bar3dCameraPreset', 'Camera', CAMERA, 'isometric'),
        select('bar3dMaterial', 'Finish', FINISH, 'matte'),
        number('bar3dGap', 'Gap between bars', {
          defaultValue: 0.25,
          min: 0,
          max: 0.8,
          step: 0.05,
          help: 'The share of each slot left empty.'
        }),
        toggle('bar3dShowFloorGrid', 'Floor and wall grid', true),
        toggle('bar3dShowCategoryLabels', 'Category names', true),
        toggle('bar3dShowSeriesLabels', 'Series names at the end of each row', true, { when: depth }),
        list('seriesOrder', 'Manual series order', 'Manual order: A, B, C'),
        tooltip(),
        legend(LEGEND_FULL)
      ]
    },
    {
      title: 'SORT AND LIMIT',
      controls: [
        { key: 'sort', label: 'Sort', kind: 'editor', editor: 'sort' },
        number('topN', 'Top N', { placeholder: 'All', min: 1 })
      ]
    },
    {
      title: 'AXES',
      controls: [
        text('xAxisTitle', 'Category axis title'),
        text('yAxisTitle', 'Value axis title'),
        number('labelRotation', 'Label rotation', { placeholder: '0', min: -90, max: 90 }),
        formatEditor()
      ]
    }
  ];
}

function pivotCube(): ISection[] {
  return [
    general('Pivot title'),
    {
      title: 'CUBE',
      controls: [
        select('pivot3dCubeAngle', 'View', options(['Tilted cube', 'tilted'], ['Flat table', 'flat']), 'tilted', {
          help: 'The tilted cube shows the next value on its right face: click or drag it to turn the cube.'
        }),
        toggle('pivotHeatmap', 'Heatmap cells', true),
        gridlines('Show grid')
      ]
    },
    {
      title: 'TOTALS',
      controls: [
        toggle('pivotShowRowTotals', 'Row totals (Total column)', true),
        toggle('pivotShowColumnTotals', 'Column totals (Total row)', true),
        toggle('pivotShowSubtotals', 'Subtotals', true),
        toggle('pivotShowGrandTotal', 'Grand total', true)
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        select(
          'pivotValueDisplay',
          'Values as',
          options(
            ['Raw value', 'raw'],
            ['% of row', 'row_pct'],
            ['% of column', 'col_pct'],
            ['% of total', 'total_pct']
          ),
          'raw'
        ),
        formatEditor()
      ]
    },
    {
      title: 'SORT AND LIMIT',
      controls: [
        select('pivotSortBy', 'Sort rows by', options(['Name', 'name'], ['Total', 'total'], ['None', 'none']), 'name'),
        select('pivotSortDir', 'Row direction', options(['Ascending', 'asc'], ['Descending', 'desc']), 'asc'),
        select('pivotColumnSortBy', 'Sort columns by', options(['Name', 'name'], ['Total', 'total']), 'name'),
        select('pivotColumnSortDir', 'Column direction', options(['Ascending', 'asc'], ['Descending', 'desc']), 'asc'),
        number('pivotTopRows', 'Top rows', { placeholder: 'All', min: 1 })
      ]
    }
  ];
}

// ── Point maps ──────────────────────────────────────────────────────────────────────────────────

/** The map itself: every point map is drawn on the world map, zoomed to its points. */
function mapSection(key: string | null): ISection {
  const controls = [
    toggle('geoShowBorders', 'Draw borders', true),
    toggle('geoZoomControls', 'Show zoom buttons', true)
  ];
  if (key) controls.push(toggle('geoShowLegend', key, true));
  controls.push(tooltip());
  return { title: 'MAP', controls };
}

function geoBubble(): ISection[] {
  return [
    general(),
    mapSection('Show the size key'),
    {
      title: 'BUBBLES',
      controls: [
        number('geoBubbleMinRadius', 'Smallest bubble (px)', { defaultValue: 4, min: 1, max: 40 }),
        number('geoBubbleMaxRadius', 'Largest bubble (px)', { defaultValue: 26, min: 2, max: 80 }),
        scaled('geoBubbleOpacity', 'Bubble opacity (%)', 0.55, 100, { min: 10, max: 100 }),
        select(
          'geoBubbleLabels',
          'Names on bubbles',
          options(['None', 'none'], ['The 8 largest', 'largest'], ['All', 'all']),
          'largest',
          { when: (config: ChartConfig) => filled(config.geoBubbleLabelColumn) }
        )
      ]
    },
    format('NUMBER FORMAT')
  ];
}

function geoDensity(): ISection[] {
  const custom = (config: ChartConfig) => config.geoColorScheme === 'custom';
  return [
    general(),
    mapSection('Show the key'),
    {
      title: 'HEAT',
      controls: [
        number('geoDensityRadius', 'Spot size (px)', { defaultValue: 24, min: 4, max: 80 }),
        toggle('geoDensityBlur', 'Soft edges', true),
        scaled('geoDensityOpacity', 'Opacity (%)', 0.85, 100, { min: 10, max: 100 }),
        select(
          'geoColorScheme',
          'Colours',
          options(
            ['Yellow to red', 'warm'],
            ['Blue', 'blue'],
            ['Orange', 'orange'],
            ['Red', 'red'],
            ['Purple', 'purple'],
            ['Your two colours', 'custom']
          ),
          'warm'
        ),
        color('geoColorLow', 'Light end', RAMPS.blue[0], { when: custom }),
        color('geoColorHigh', 'Dark end', RAMPS.blue[4], { when: custom }),
        toggle('geoReverse', 'Reverse the colours', false)
      ]
    },
    format('NUMBER FORMAT')
  ];
}

function geoFlow(): ISection[] {
  const curved = (config: ChartConfig) => (config.geoFlowCurve ?? 'curved') !== 'straight';
  return [
    general(),
    mapSection(null),
    {
      title: 'FLOWS',
      controls: [
        select('geoFlowCurve', 'Line shape', options(['Curved', 'curved'], ['Straight', 'straight']), 'curved'),
        number('geoFlowCurvature', 'Curve', { defaultValue: 0.2, min: 0, max: 1, step: 0.05, when: curved }),
        number('geoFlowMinWidth', 'Thinnest line (px)', { defaultValue: 1, min: 0.5, max: 20, step: 0.5 }),
        number('geoFlowMaxWidth', 'Thickest line (px)', { defaultValue: 7, min: 1, max: 30 }),
        scaled('geoFlowOpacity', 'Line opacity (%)', 0.6, 100, { min: 5, max: 100 }),
        number('geoFlowMax', 'Most flows drawn', {
          defaultValue: 150,
          min: 1,
          max: 2000,
          help: 'The largest flows are drawn; a note under the map counts the rest.'
        }),
        toggle('geoFlowShowEndpoints', 'Mark where flows start and end', true)
      ]
    },
    format('NUMBER FORMAT')
  ];
}

export const SHAPES_AND_MAPS_SECTIONS: Record<string, () => ISection[]> = {
  beeswarm,
  hexbin,
  parallel,
  chord,
  circle_pack: circlePack,
  pie_3d: pie3d,
  bar_3d: bar3d,
  pivot_3d: pivotCube,
  geo_bubble: geoBubble,
  geo_density: geoDensity,
  geo_flow: geoFlow
};
