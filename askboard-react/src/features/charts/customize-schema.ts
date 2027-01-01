/**
 * The CUSTOMIZE tab's settings per chart type (plan 04, sections 3.12 and 3.13), as data: sections of
 * controls, each writing one or more config keys that the renderers read (renderers/*). customize-tab.tsx
 * draws them.
 *
 * Only settings the renderers draw are listed; every type gets the common sections too (GENERAL SETTINGS,
 * its tooltip, legend and gridlines where 3.12 lists them, and the value format). Left out, as the
 * renderers don't draw them: dual axis, brush zoom, small multiples, combo line, bar visual modes, moving
 * average, forecast, confidence band, conditional colours, map projection, table tooltips and
 * drillthrough, pivot sparklines and table calculations.
 */
import { SERIES_COLORS } from '../../shared/utils/chart-theme';
import { SHAPES_AND_MAPS_SECTIONS } from './customize-shapes-and-maps';
import { TIME_AND_RANKING_SECTIONS } from './customize-time-and-ranking';

export type ChartConfig = Record<string, unknown>;

export interface IOption {
  value: string;
  label: string;
}

export type EditorKind =
  'format' | 'sort' | 'colors' | 'referenceLines' | 'tableColumns' | 'tableTotals' | 'gaugeBands';

export interface IControl {
  /** the config key (or, for an editor, the main key it writes) */
  key: string;
  label: string;
  kind: 'text' | 'number' | 'select' | 'toggle' | 'color' | 'list' | 'editor';
  defaultValue?: string | number | boolean | null;
  options?: IOption[];
  placeholder?: string;
  help?: string;
  min?: number;
  max?: number;
  step?: number;
  editor?: EditorKind;
  /** shown only when this holds */
  when?: (config: ChartConfig) => boolean;
  /** the value the control shows (default: the key's value, else the default) */
  read?: (config: ChartConfig) => unknown;
  /** the patch a new value makes (default: the key set to the value) */
  write?: (value: unknown, config: ChartConfig) => Record<string, unknown>;
}

export interface ISection {
  title: string;
  help?: string;
  controls: IControl[];
}

const options = (...pairs: [string, string][]): IOption[] => pairs.map(([label, value]) => ({ label, value }));

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

const text = (key: string, label: string, placeholder = '', extra: Partial<IControl> = {}): IControl => ({
  key,
  label,
  kind: 'text',
  placeholder,
  ...extra
});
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
): IControl => ({
  key,
  label,
  kind: 'select',
  options: choices,
  defaultValue,
  ...extra
});
const color = (key: string, label: string, defaultValue: string): IControl => ({
  key,
  label,
  kind: 'color',
  defaultValue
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
const editor = (editorKind: EditorKind, key: string, label: string, extra: Partial<IControl> = {}): IControl => ({
  key,
  label,
  kind: 'editor',
  editor: editorKind,
  ...extra
});

/** C1: title and subtitle (Table and Pivot call it "Table title" and "Pivot title"). */
function general(placeholder = 'Chart title'): ISection {
  return {
    title: 'GENERAL SETTINGS',
    controls: [text('title', placeholder, placeholder), text('subtitle', 'Subtitle', 'Subtitle')]
  };
}

/** C2: the Format select, with Currency and Decimals under it. */
function format(title = 'VALUE FORMAT', help?: string): ISection {
  return { title, help, controls: [editor('format', 'yFormat', 'Number format')] };
}

const tooltip = (label = 'Show tooltip'): IControl => toggle('tooltipEnabled', label, true);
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

function sortAndLimit(): ISection {
  return {
    title: 'SORT AND LIMIT',
    controls: [editor('sort', 'sort', 'Sort'), number('topN', 'Top N', { placeholder: 'All', min: 1 })]
  };
}

function axes(categoryLabel: string, valueLabel: string, extra: IControl[] = []): ISection {
  return {
    title: 'AXES',
    controls: [
      text('xAxisTitle', categoryLabel, categoryLabel),
      text('yAxisTitle', valueLabel, valueLabel),
      toggle('logScale', 'Log scale', false),
      number('labelRotation', 'Label rotation', { placeholder: '0', min: -90, max: 90 }),
      number('yMin', 'Min', { placeholder: 'Min' }),
      number('yMax', 'Max', { placeholder: 'Max' }),
      editor('format', 'yFormat', 'Number format'),
      ...extra
    ]
  };
}

const referenceLines = (): IControl => editor('referenceLines', 'referenceLines', 'Reference lines');

// ── The drawn types ─────────────────────────────────────────────────────────────────────────────

function bar(): ISection[] {
  return [
    general(),
    {
      title: 'BAR DISPLAY',
      controls: [
        gridlines('Show grid'),
        toggle('horizontal', 'Horizontal bars', false),
        toggle('showDataLabels', 'Show data labels', false),
        select(
          'stackMode',
          'Stack mode',
          options(['Grouped', 'grouped'], ['Stacked', 'stacked'], ['100% stacked', 'percent']),
          'grouped',
          {
            read: (config) => config.stackMode ?? (config.stacked === true ? 'stacked' : 'grouped'),
            write: (value) => ({ stackMode: value, stacked: value !== 'grouped' })
          }
        ),
        number('barWidth', 'Bar width', {
          defaultValue: 0.7,
          min: 0.1,
          max: 1,
          step: 0.05,
          help: 'The share of each band the bars fill.'
        }),
        number('barRadius', 'Corner radius', { defaultValue: 4, min: 0, max: 20 }),
        tooltip('Tooltip'),
        legend(LEGEND_FULL)
      ]
    },
    sortAndLimit(),
    { title: 'COLORS & FORMATTING', controls: [editor('colors', 'colors', 'Colours')] },
    axes('Category axis title', 'Value axis title', [referenceLines()])
  ];
}

function line(): ISection[] {
  return [
    general(),
    {
      title: 'LINE DISPLAY',
      controls: [
        gridlines('Show grid'),
        select(
          'lineInterpolation',
          'Interpolation',
          options(['Linear', 'linear'], ['Smooth', 'monotone'], ['Step', 'step'], ['Basis', 'basis']),
          'monotone'
        ),
        toggle('showMarkers', 'Show markers', false),
        toggle('showDataLabels', 'Show data labels', false),
        toggle('areaFill', 'Area fill', false),
        tooltip('Tooltip'),
        legend(LEGEND_LINE)
      ]
    },
    sortAndLimit(),
    {
      title: 'ANALYSIS',
      controls: [
        toggle('averageLine', 'Average line', false),
        toggle('trendLineEnabled', 'Trend line', false),
        toggle('highlightLatest', 'Highlight latest point', false),
        toggle('highlightMinMax', 'Highlight min/max points', false),
        referenceLines(),
        text('annotationX', 'Annotation X value', 'Annotation X value', { help: 'A dashed marker at this X value.' })
      ]
    },
    { title: 'COLORS & FORMATTING', controls: [editor('colors', 'colors', 'Colours')] },
    axes('X axis title', 'Y axis title', [
      select(
        'nullValueMode',
        'Missing values',
        options(['Show zero', 'zero'], ['Break line', 'gap'], ['Connect gaps', 'connect'], ['Ignore', 'ignore']),
        'gap'
      )
    ])
  ];
}

function pie(): ISection[] {
  return [
    general(),
    {
      title: 'PIE DISPLAY',
      controls: [
        toggle('pieSemi', 'Semi donut', false),
        toggle('pieRose', 'Rose chart', false),
        toggle('pieCenterTotal', 'Center total', false, { help: 'Shown in the donut hole.' }),
        number('pieInnerRadius', 'Donut hole (%)', { defaultValue: 0, min: 0, max: 90 }),
        number('pieOuterRadius', 'Outer radius (%)', { defaultValue: 75, min: 10, max: 100 }),
        number('pieSliceGap', 'Slice gap (px)', { defaultValue: 0, min: 0, max: 12 }),
        number('pieCornerRadius', 'Corner radius (px)', { defaultValue: 0, min: 0, max: 20 }),
        number('pieStartAngle', 'Start angle', { defaultValue: 90 }),
        number('pieEndAngle', 'End angle', { defaultValue: -270 })
      ]
    },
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
        select('pieLabelPosition', 'Position', options(['Outside', 'outside'], ['Inside', 'inside']), 'outside'),
        number('pieMinLabelPercent', 'Hide labels under %', { placeholder: 'Hide labels under %', min: 0, max: 100 }),
        number('pieMaxLabelChars', 'Max label chars', { placeholder: 'Max label chars', min: 2 }),
        tooltip('Tooltip'),
        toggle('pieShowTooltipPercent', 'Tooltip percent', true),
        legend(LEGEND_FULL)
      ]
    },
    {
      title: 'SORT AND GROUP',
      controls: [
        select('pieSortBy', 'Sort by', options(['Value', 'value'], ['Name', 'name'], ['None', 'none']), 'value'),
        select('pieSortDir', 'Direction', options(['Descending', 'desc'], ['Ascending', 'asc']), 'desc'),
        number('pieTopN', 'Top N', { placeholder: 'All', min: 1, help: 'The rest go to the Other slice.' }),
        number('pieOtherPercent', 'Other under %', { placeholder: 'Off', min: 0, max: 100 }),
        text('pieOtherLabel', 'Other slice label', 'Other')
      ]
    },
    format()
  ];
}

function scatter(): ISection[] {
  const fixed = (config: ChartConfig) => config.quadrantMode === 'fixed';
  return [
    general(),
    {
      title: 'QUADRANTS',
      help: 'Give each corner a name that explains it, for example Stars, Question marks or Cut back.',
      controls: [
        select(
          'quadrantMode',
          'Split at',
          options(
            ['The averages', 'average'],
            ['The medians', 'median'],
            ['Values I type', 'fixed'],
            ['No quadrants', 'none']
          ),
          'average'
        ),
        number('quadrantX', 'X value', { when: fixed }),
        number('quadrantY', 'Y value', { when: fixed }),
        text('quadrantTopLeft', 'Top left', 'Top left'),
        text('quadrantTopRight', 'Top right', 'Top right'),
        text('quadrantBottomLeft', 'Bottom left', 'Bottom left'),
        text('quadrantBottomRight', 'Bottom right', 'Bottom right')
      ]
    },
    {
      title: 'POINTS',
      controls: [
        select(
          'scatterColorMode',
          'Colour',
          options(['By group', 'group'], ['By quadrant', 'quadrant'], ['One colour', 'single']),
          'single',
          {
            read: (config) => config.scatterColorMode ?? (config.series ? 'group' : 'single')
          }
        ),
        select(
          'scatterLabels',
          'Names on the chart',
          options(['Standouts', 'auto'], ['All that fit', 'all'], ['None', 'none']),
          'auto'
        )
      ]
    },
    {
      title: 'AXES',
      controls: [
        text('xAxisTitle', 'X axis title', 'X axis title'),
        text('yAxisTitle', 'Y axis title', 'Y axis title'),
        gridlines(),
        tooltip()
      ]
    },
    format('VALUE FORMAT', 'Formats the Y measure. The X measure has its own format further down.'),
    {
      title: 'X FORMAT',
      controls: [
        select(
          'scatterXFormat',
          'X axis numbers',
          options(
            ['From the dataset', 'dataset'],
            ['Number', 'number'],
            ['Currency', 'currency'],
            ['Percent', 'percent'],
            ['Compact (1.2K)', 'compact']
          ),
          'dataset'
        )
      ]
    }
  ];
}

function funnel(): ISection[] {
  return [
    general(),
    { title: 'STAGES', controls: [toggle('funnelSortByValue', 'Sort stages, biggest first', true)] },
    {
      title: 'DISPLAY',
      controls: [
        select('funnelAlign', 'Bars', options(['Centred, funnel shape', 'center'], ['Left-aligned', 'left']), 'center'),
        toggle('funnelShowConversion', 'Show share carried on', true),
        tooltip()
      ]
    },
    format()
  ];
}

function bigNumber(): ISection[] {
  const manual = (config: ChartConfig) => config.bigNumberComparisonMode === 'manual';
  return [
    {
      title: 'GENERAL SETTINGS',
      controls: [
        text('bigNumberLabel', 'Metric label override', 'Metric label override', {
          help: 'Replaces the metric name shown above the value.'
        }),
        text('bigNumberSubText', 'Sub value text', 'Sub value text'),
        text('bigNumberFooter', 'Footer note', 'Footer note')
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        select(
          'bigNumberLayout',
          'Layout',
          options(['Compact', 'compact'], ['Standard', 'standard'], ['Hero', 'hero'], ['Split', 'split']),
          'standard'
        ),
        select(
          'bigNumberAlignment',
          'Alignment',
          options(['Left', 'left'], ['Center', 'center'], ['Right', 'right']),
          'left'
        )
      ]
    },
    {
      title: 'NUMBER FORMAT',
      controls: [
        text('bigNumberPrefix', 'Prefix', 'Prefix'),
        text('bigNumberSuffix', 'Suffix', 'Suffix'),
        number('bigNumberDecimals', 'Decimals', { placeholder: 'Automatic', min: 0, max: 6 }),
        number('bigNumberScale', 'Scale', { placeholder: 'None', help: 'Divides the value, for example by 1000.' }),
        editor('format', 'yFormat', 'Number format')
      ]
    },
    {
      title: 'COMPARISON',
      controls: [
        toggle('bigNumberShowDelta', 'Show delta', true),
        toggle('bigNumberPositiveIsGood', 'Positive is good', true, { help: 'Off makes a rise red.' }),
        select(
          'bigNumberComparisonMode',
          'Compare',
          options(
            ['None', 'none'],
            ['Previous period', 'previous_period'],
            ['First value', 'first'],
            ['Target', 'target'],
            ['Manual', 'manual']
          ),
          'previous_period'
        ),
        number('bigNumberComparisonValue', 'Comparison value', { when: manual }),
        select(
          'bigNumberDeltaFormat',
          'Delta format',
          options(['Percent', 'percent'], ['Absolute', 'absolute'], ['Both', 'both']),
          'percent'
        ),
        text('bigNumberComparisonLabel', 'Comparison label', 'Automatic ("vs <previous>")'),
        text('bigNumberSecondaryLabel', 'Secondary comparison label', 'Secondary comparison label')
      ]
    },
    {
      title: 'TARGET AND PROGRESS',
      controls: [
        toggle('bigNumberShowProgress', 'Show progress', false),
        number('bigNumberTarget', 'Target number', { placeholder: 'None' }),
        number('bigNumberProgressMax', 'Progress max', { placeholder: 'The target' })
      ]
    },
    {
      title: 'SPARKLINE',
      controls: [
        toggle('bigNumberShowSparkline', 'Show sparkline', true),
        select(
          'bigNumberSparklineType',
          'Sparkline type',
          options(['Line', 'line'], ['Area', 'area'], ['Bar', 'bar']),
          'area'
        ),
        toggle('bigNumberShowSparklineTooltip', 'Sparkline tooltip', true),
        toggle('bigNumberSparklineSmooth', 'Smooth sparkline', true)
      ]
    },
    {
      title: 'WHEN EMPTY',
      controls: [text('bigNumberEmptyText', 'Empty state text', 'Shown when the metric is empty')]
    }
  ];
}

function gauge(): ISection[] {
  return [
    general(),
    {
      title: 'TARGET AND SCALE',
      controls: [
        number('gaugeTarget', 'Target', { placeholder: 'None' }),
        number('gaugeMin', 'Scale start', { placeholder: 'Start: 0' }),
        number('gaugeMax', 'Scale end', { placeholder: 'End: automatic' }),
        toggle('gaugeShowTarget', 'Show target mark', true)
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        select(
          'gaugeLabelMode',
          'Under the value',
          options(['Share of target', 'both'], ['Target', 'target'], ['Share as the headline', 'share']),
          'both'
        ),
        text('gaugeCaption', 'Caption under the gauge', 'Caption under the gauge'),
        toggle('gaugeNeedleEnabled', 'Needle', false, { help: 'Draws a needle instead of a filled arc.' }),
        tooltip()
      ]
    },
    {
      title: 'BANDS',
      help: 'Shade ranges of the scale, for example under, close to and over target. A band covers everything up to its value, and the value is drawn in the colour of whichever band it lands in.',
      controls: [editor('gaugeBands', 'gaugeBands', 'Bands')]
    },
    format()
  ];
}

function geo(): ISection[] {
  const custom = (config: ChartConfig) => config.geoColorScheme === 'custom';
  return [
    general(),
    {
      title: 'MAP',
      controls: [
        select(
          'geoMap',
          'Boundaries',
          options(['World (countries)', 'world'], ['India (states and union territories)', 'india_states']),
          'world',
          {
            help: "Which map your places are on. Any name or code this map doesn't know is listed below the chart, so nothing goes missing without notice."
          }
        ),
        color('geoLandColor', 'Land', '#e9eef6'),
        color('geoBorderColor', 'Border', '#ffffff'),
        toggle('geoShowBorders', 'Draw borders', true),
        toggle('geoZoomControls', 'Show zoom buttons', true),
        toggle('geoShowLegend', 'Show the key', true),
        tooltip()
      ]
    },
    {
      title: 'COLOUR SCALE',
      controls: [
        select(
          'geoColorScheme',
          'Colours',
          options(
            ['Blue', 'blue'],
            ['Green', 'green'],
            ['Orange', 'orange'],
            ['Red', 'red'],
            ['Purple', 'purple'],
            ['Teal and blue', 'teal'],
            ['Yellow to red', 'warm'],
            ['Viridis', 'viridis'],
            ['Your two colours', 'custom']
          ),
          'blue'
        ),
        { ...color('geoColorLow', 'Light end', '#dbe5fd'), when: custom },
        { ...color('geoColorHigh', 'Dark end', '#0b2f9e'), when: custom },
        select(
          'geoColorMode',
          'Shading',
          options(['Smooth', 'continuous'], ['Equal steps', 'stepped'], ['Steps with equal regions', 'quantile']),
          'continuous'
        ),
        number('geoSteps', 'Steps', {
          defaultValue: 5,
          min: 2,
          max: 9,
          when: (config) => (config.geoColorMode ?? 'continuous') !== 'continuous'
        }),
        select(
          'geoScale',
          'Spacing',
          options(['Linear', 'linear'], ['Square root', 'sqrt'], ['Logarithmic', 'log']),
          'linear',
          {
            help: 'With square root or logarithmic spacing, one huge value no longer leaves every other region in the same pale colour.'
          }
        ),
        number('geoMin', 'Lightest at', { placeholder: '(auto)' }),
        number('geoMax', 'Darkest at', { placeholder: '(auto)' }),
        toggle('geoReverse', 'Reverse the colours', false),
        select(
          'geoLabels',
          'Text on regions',
          options(['None', 'none'], ['Names', 'names'], ['Values', 'values'], ['Names and values', 'both']),
          'none',
          { help: 'Labels show on regions with room for them. Zoom in and smaller regions get theirs too.' }
        )
      ]
    },
    format('NUMBER FORMAT')
  ];
}

function waterfall(): ISection[] {
  return [
    general(),
    {
      title: 'TOTALS',
      help: 'Every row adds to or takes from the running total. Flag the rows that already hold a total, like an opening balance or a subtotal.',
      controls: [
        toggle('waterfallFirstIsTotal', 'Use the first row as the opening total', false),
        list('waterfallTotals', 'Total rows', 'e.g. Gross profit, Operating profit'),
        toggle('waterfallShowTotal', 'Add an end total', true),
        text('waterfallTotalLabel', 'End total label', 'Total')
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        toggle('showDataLabels', 'Show values', true),
        toggle('waterfallConnectors', 'Connector lines', true),
        gridlines(),
        tooltip()
      ]
    },
    {
      title: 'COLOURS',
      controls: [
        color('waterfallRiseColor', 'Rise', '#003edd'),
        color('waterfallFallColor', 'Fall', '#e02424'),
        color('waterfallTotalColor', 'Totals', '#56627c')
      ]
    },
    format()
  ];
}

function table(): ISection[] {
  return [
    general('Table title'),
    {
      title: 'TABLE DISPLAY',
      controls: [
        select('tableRowStyle', 'Row style', options(['Standard', 'standard'], ['Ranked list', 'ranked']), 'standard', {
          help: 'A ranked list numbers the rows and shows the first metric as a bar.'
        }),
        gridlines('Show grid')
      ]
    },
    {
      title: 'SEARCH & PAGINATION',
      controls: [
        toggle('tableSearchEnabled', 'Enable search', true, { help: 'Shows "Search rows..." above the table.' }),
        select(
          'tablePageSize',
          'Rows per page',
          options(['25', '25'], ['50', '50'], ['100', '100'], ['250', '250']),
          '25',
          {
            read: (config) => String(config.tablePageSize ?? 25),
            write: (value) => ({ tablePageSize: Number(value) })
          }
        ),
        select(
          'tableDensity',
          'Row density',
          options(['Comfortable', 'comfortable'], ['Compact', 'compact']),
          'comfortable'
        )
      ]
    },
    { title: 'CELL VISUALS', controls: [toggle('tableDataBars', 'Data bars on metrics', false)] },
    { title: 'COLUMNS', controls: [editor('tableColumns', 'tableColumnFormats', 'Columns')] },
    {
      title: 'TOTALS',
      help: "A column's total uses the column's own aggregation unless you choose another here - for example, a column of averages whose total should be a sum.",
      controls: [toggle('showSummaryRow', 'Show totals row', true), editor('tableTotals', 'tableTotals', 'Totals')]
    }
  ];
}

function pivot(): ISection[] {
  return [
    general('Pivot title'),
    {
      title: 'PIVOT LAYOUT',
      controls: [
        gridlines('Show grid'),
        toggle('pivotFreezeHeaders', 'Freeze column headers', true),
        toggle('pivotFreezeRowLabels', 'Freeze row labels', true),
        toggle('pivotTranspose', 'Transpose rows/columns', false),
        toggle('pivotExpandableRows', 'Expandable hierarchy', true, { help: 'Nested rows collapse and expand.' }),
        toggle('pivotEmptyAsZero', 'Show empty as zero', false)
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
        editor('format', 'yFormat', 'Number format'),
        toggle('pivotHeatmap', 'Heatmap cells', false)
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

// ── The types still to be drawn ─────────────────────────────────────────────────────────────────

const LEGENDS: Record<string, IOption[]> = {
  stream: options(['Bottom', 'bottom'], ['Right', 'right'], ['Hidden', 'none']),
  dot_plot: options(['Bottom', 'bottom'], ['Top', 'top'], ['Left', 'left'], ['Right', 'right'], ['Hidden', 'none']),
  waffle: options(['Shown', 'bottom'], ['Hidden', 'none']),
  marimekko: options(['Shown', 'bottom'], ['Hidden', 'none'])
};

const GRIDDED = new Set([
  'slope',
  'bump',
  'stream',
  'control',
  'ridgeline',
  'beeswarm',
  'hexbin',
  'bullet',
  'dot_plot',
  'tornado',
  'marimekko'
]);

/** GENERAL SETTINGS, a DISPLAY section (tooltip, and the legend and gridlines where 3.12 lists them), the value format. */
function common(chartType: string): ISection[] {
  const display: IControl[] = [tooltip()];
  if (LEGENDS[chartType]) display.push(legend(LEGENDS[chartType]));
  if (GRIDDED.has(chartType)) display.push(gridlines());
  if (chartType === 'pivot_3d') {
    return [
      general('Pivot title'),
      { title: 'DISPLAY', controls: [gridlines('Show grid'), editor('format', 'yFormat', 'Number format')] }
    ];
  }
  return [general(), { title: 'DISPLAY', controls: display }, format()];
}

const DRAWN: Record<string, () => ISection[]> = {
  bar,
  line,
  pie,
  scatter,
  bubble: scatter,
  funnel,
  big_number: bigNumber,
  gauge,
  geo,
  waterfall,
  table,
  pivot,
  ...TIME_AND_RANKING_SECTIONS,
  ...SHAPES_AND_MAPS_SECTIONS
};

/** The sections of a type's CUSTOMIZE tab, in order; GENERAL SETTINGS is always first. */
export function sectionsFor(chartType: string): ISection[] {
  return (DRAWN[chartType] ?? (() => common(chartType)))();
}

/** The value a control shows for a config. */
export function controlValue(control: IControl, config: ChartConfig): unknown {
  if (control.read) return control.read(config);
  const value = config[control.key];
  return value === undefined || value === null ? control.defaultValue : value;
}

/** The patch a control's new value makes. */
export function controlPatch(control: IControl, value: unknown, config: ChartConfig): Record<string, unknown> {
  return control.write ? control.write(value, config) : { [control.key]: value };
}

/** The sections whose title, or whose controls' labels or help, contain the search text (with only those controls). */
export function searchSections(sections: ISection[], query: string): ISection[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return sections;
  const out: ISection[] = [];
  for (const section of sections) {
    if (section.title.toLowerCase().includes(needle)) {
      out.push(section);
      continue;
    }
    const controls = section.controls.filter((control) =>
      [control.label, control.help ?? '', control.placeholder ?? ''].some((part) => part.toLowerCase().includes(needle))
    );
    if (controls.length) out.push({ ...section, controls });
  }
  return out;
}

/** The default colour of the metric in slot `index` (the palette, in order). */
export function defaultColor(index: number): string {
  return SERIES_COLORS[index % SERIES_COLORS.length];
}

export const FORMAT_OPTIONS = options(
  ['Number', 'number'],
  ['Compact', 'compact'],
  ['Currency', 'currency'],
  ['Percent', 'percent']
);
export const TOTAL_OPTIONS = options(
  ['Same as column', 'same'],
  ['SUM', 'sum'],
  ['AVG', 'avg'],
  ['COUNT', 'count'],
  ['COUNT DISTINCT', 'count_distinct'],
  ['MIN', 'min'],
  ['MAX', 'max'],
  ['FIRST', 'first'],
  ['LAST', 'last']
);
export const COLUMN_FORMATS = options(
  ['Auto', 'auto'],
  ['Number', 'number'],
  ['Currency', 'currency'],
  ['Percent', 'percent'],
  ['Compact', 'compact'],
  ['Scientific', 'scientific'],
  ['Date', 'date'],
  ['Text', 'text']
);
