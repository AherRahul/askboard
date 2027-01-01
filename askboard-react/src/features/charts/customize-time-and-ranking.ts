/**
 * The CUSTOMIZE sections of twelve types drawn after Batch A: Slope, Bump, Stream, Control chart, Calendar
 * heatmap, Cohort retention, Ridgeline, Waffle, Tornado, Dot plot, Bullet and Marimekko. customize-schema.ts
 * lists them with the other drawn types; every key here is read by the matching builder in renderers/
 * (options-evolution.ts, options-control.ts, options-heat.ts, options-ridgeline.ts, options-shares.ts and
 * options-ranking.ts), and the defaults are the ones those builders fall back to, so a chart looks right
 * untouched.
 *
 * The small control makers repeat customize-schema.ts's on purpose: this file only imports its types, so
 * the two modules never import each other.
 */
import type { ChartConfig, IControl, IOption, ISection } from './customize-schema';

const options = (...pairs: [string, string][]): IOption[] => pairs.map(([label, value]) => ({ label, value }));

const text = (key: string, label: string): IControl => ({ key, label, kind: 'text', placeholder: label });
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

const general = (): ISection => ({
  title: 'GENERAL SETTINGS',
  controls: [text('title', 'Chart title'), text('subtitle', 'Subtitle')]
});
const format = (help?: string): ISection => ({
  title: 'VALUE FORMAT',
  help,
  controls: [{ key: 'yFormat', label: 'Number format', kind: 'editor', editor: 'format' }]
});
const tooltip = (): IControl => toggle('tooltipEnabled', 'Show tooltip', true);
const gridlines = (defaultValue = true): IControl => toggle('showGrid', 'Show gridlines', defaultValue);
const legend = (choices: IOption[], defaultValue: string): IControl =>
  select('legendPosition', 'Legend', choices, defaultValue);
const LEGEND_LINE = options(['Top', 'top'], ['Bottom', 'bottom'], ['None', 'none']);
const LEGEND_SHOWN = options(['Shown', 'bottom'], ['Hidden', 'none']);
const DIRECTION = options(['Descending', 'desc'], ['Ascending', 'asc']);

/** One numbered item of a list setting as a switch (a Control chart rule, say). */
function member(key: string, item: number, label: string, all: number[], help?: string): IControl {
  const items = (config: ChartConfig): number[] => {
    const value = config[key];
    if (value === undefined || value === null) return all;
    const raw = Array.isArray(value) ? value : String(value).split(',');
    return raw.map(Number).filter((entry) => Number.isFinite(entry));
  };
  return toggle(key, label, true, {
    help,
    read: (config) => items(config).includes(item),
    write: (value, config) => {
      const rest = items(config).filter((entry) => entry !== item);
      return { [key]: (value ? [...rest, item] : rest).sort((a, b) => a - b) };
    }
  });
}

// ── Evolution ───────────────────────────────────────────────────────────────────────────────────

function slope(): ISection[] {
  return [
    general(),
    {
      title: 'SLOPE DISPLAY',
      help: 'Each line joins the first period on the X axis to the last one.',
      controls: [
        select(
          'slopeScale',
          'Values',
          options(['As they are', 'raw'], ["Share of each period's total", 'share'], ['Log scale', 'log']),
          'raw'
        ),
        select(
          'slopeLabelMode',
          'Labels at the ends',
          options(
            ['Values, and names on the right', 'auto'],
            ['Names and values', 'both'],
            ['Values only', 'values'],
            ['Names only', 'names'],
            ['None', 'none']
          ),
          'auto'
        ),
        select(
          'slopeEmphasis',
          'Highlight',
          options(
            ['Nothing', 'none'],
            ['The ones that rose', 'up'],
            ['The ones that fell', 'down'],
            ['The three biggest moves', 'biggest']
          ),
          'none',
          { help: 'The other lines turn grey.' }
        ),
        number('slopeLabelWidth', 'Label width (px)', { defaultValue: 150, min: 60, max: 320 }),
        tooltip(),
        legend(LEGEND_LINE, 'none')
      ]
    },
    format()
  ];
}

function bump(): ISection[] {
  return [
    general(),
    {
      title: 'RANKING',
      controls: [
        select(
          'bumpRankBy',
          'Rank 1 is',
          options(['The highest value', 'highest'], ['The lowest value', 'lowest']),
          'highest'
        ),
        number('bumpTopN', 'Lines shown', {
          defaultValue: 8,
          min: 2,
          max: 20,
          help: 'The best ranked at the latest time. Ranks still count every series.'
        })
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        toggle('bumpShowEndLabels', 'Names at the line ends', true),
        number('bumpPointSize', 'Point size (px)', { defaultValue: 8, min: 4, max: 20 }),
        gridlines(),
        tooltip(),
        legend(LEGEND_LINE, 'none')
      ]
    },
    format('Formats the values in the tooltip.')
  ];
}

function stream(): ISection[] {
  return [
    general(),
    {
      title: 'STREAM DISPLAY',
      controls: [
        select(
          'streamOffset',
          'Shape',
          options(
            ['Wiggle (streamgraph)', 'wiggle'],
            ['Centred', 'silhouette'],
            ['Stacked from zero', 'zero'],
            ['100% stacked', 'expand']
          ),
          'wiggle'
        ),
        select(
          'streamOrder',
          'Layer order',
          options(
            ['Largest in the middle', 'inside-out'],
            ['Largest at the bottom', 'descending'],
            ['Smallest at the bottom', 'ascending'],
            ['As listed', 'none']
          ),
          'inside-out'
        ),
        select('streamCurve', 'Curve', options(['Smooth', 'basis'], ['Straight', 'linear']), 'basis'),
        number('streamFillOpacity', 'Fill opacity', { defaultValue: 0.85, min: 0.1, max: 1, step: 0.05 }),
        number('streamBorderWidth', 'Gap between layers (px)', { defaultValue: 2, min: 0, max: 8 }),
        gridlines(),
        tooltip(),
        legend(options(['Bottom', 'bottom'], ['Right', 'right'], ['Hidden', 'none']), 'bottom')
      ]
    },
    format()
  ];
}

function control(): ISection[] {
  const rules = [1, 2, 3, 4];
  return [
    general(),
    {
      title: 'CONTROL LIMITS',
      controls: [
        number('controlSigma', 'Limits at ± sigma', {
          defaultValue: 3,
          min: 1,
          max: 6,
          step: 0.5,
          help: 'The upper and lower limits sit this many sigmas from the mean.'
        }),
        select(
          'controlSigmaMethod',
          'Sigma from',
          options(['The moving range (XmR)', 'moving-range'], ['The standard deviation', 'standard-deviation']),
          'moving-range',
          { help: 'The moving range suits one value per period; the standard deviation reacts more to a shift.' }
        ),
        member('controlBands', 1, 'Zone lines at 1 sigma', [1, 2, 3]),
        member('controlBands', 2, 'Zone lines at 2 sigma', [1, 2, 3])
      ]
    },
    {
      title: 'RULES',
      help: 'A point that breaks a rule turned on here is drawn in the warning colour, with a shape of its own.',
      controls: [
        member('controlRules', 1, 'Rule 1: a point beyond the limits', rules),
        member('controlRules', 2, 'Rule 2: 2 of 3 points past 2 sigma on one side', rules),
        member('controlRules', 3, 'Rule 3: 4 of 5 points past 1 sigma on one side', rules),
        member('controlRules', 4, 'Rule 4: 8 points in a row on one side of the mean', rules)
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        number('controlPointSize', 'Point size (px)', { defaultValue: 8, min: 4, max: 16 }),
        gridlines(),
        tooltip()
      ]
    },
    format()
  ];
}

function calendarHeatmap(): ISection[] {
  return [
    general(),
    {
      title: 'CALENDAR',
      controls: [
        select('calendarWeekStart', 'Weeks start on', options(['Monday', 'monday'], ['Sunday', 'sunday']), 'monday'),
        number('calendarCellGap', 'Gap between days (px)', { defaultValue: 3, min: 0, max: 8 }),
        toggle('calendarShowMonths', 'Month names', true),
        toggle('calendarShowWeekdays', 'Weekday names', true),
        toggle('calendarShowLegend', 'Colour key', true),
        tooltip()
      ]
    },
    format()
  ];
}

function cohort(): ISection[] {
  return [
    general(),
    {
      title: 'CELLS',
      controls: [
        select(
          'cohortMode',
          'Cells show',
          options(["Share of the cohort's first period", 'rate'], ['Values', 'count']),
          'rate',
          { help: "With shares, the first column shows each cohort's size." }
        ),
        select(
          'cohortScale',
          'Shading',
          options(['One scale for the table', 'absolute'], ['Each period on its own scale', 'column']),
          'absolute'
        ),
        toggle('cohortTriangle', 'Leave periods not reached yet blank', true, { help: 'Off counts them as zero.' }),
        toggle('cohortShowAverages', 'Average row', true),
        number('cohortLabelWidth', 'Cohort label width (px)', { defaultValue: 110, min: 48, max: 260 }),
        tooltip()
      ]
    },
    format()
  ];
}

// ── Distribution, KPI and Part of a Whole ───────────────────────────────────────────────────────

function ridgeline(): ISection[] {
  return [
    general(),
    {
      title: 'RIDGES',
      controls: [
        number('ridgelineOverlap', 'Overlap', {
          defaultValue: 1.6,
          min: 0.3,
          max: 4,
          step: 0.1,
          help: 'How high the tallest ridge rises, in rows: at 1 it just reaches the row above.'
        }),
        select(
          'ridgelineSort',
          'Order',
          options(['By median', 'median'], ['By mean', 'mean'], ['By name', 'name'], ['As listed', 'none']),
          'median'
        ),
        select('ridgelineSortDir', 'Direction', DIRECTION, 'desc'),
        number('ridgelineFillOpacity', 'Fill strength', { defaultValue: 0.85, min: 0.1, max: 1, step: 0.05 }),
        number('ridgelineLabelWidth', 'Label width (px)', { defaultValue: 120, min: 48, max: 260 }),
        text('xAxisTitle', 'Value axis title'),
        gridlines(),
        tooltip()
      ]
    },
    format()
  ];
}

function bullet(): ISection[] {
  return [
    general(),
    {
      title: 'TARGET AND RANGES',
      controls: [
        number('bulletTarget', 'Fixed target', {
          placeholder: 'None',
          help: 'Used for every row without a value in the TARGET column.'
        }),
        list('bulletRanges', 'Ranges (% of target)', '60, 90', {
          help: 'Grey bands behind each bar. 60, 90 makes three: under 60%, 60% to 90%, and 90% or more of the target.'
        })
      ]
    },
    {
      title: 'DISPLAY',
      controls: [toggle('bulletShowLabels', 'Show values', true), gridlines(false), tooltip()]
    },
    format()
  ];
}

function waffle(): ISection[] {
  return [
    general(),
    {
      title: 'GRID',
      controls: [
        number('waffleRows', 'Rows', { defaultValue: 10, min: 2, max: 30 }),
        number('waffleColumns', 'Columns', { defaultValue: 10, min: 2, max: 30 }),
        select('waffleDirection', 'Fill', options(['Down each column', 'column'], ['Along each row', 'row']), 'column'),
        select('waffleShape', 'Shape', options(['Squares', 'square'], ['Dots', 'circle']), 'square'),
        number('waffleGap', 'Gap (px)', { defaultValue: 2, min: 0, max: 12 }),
        number('waffleRadius', 'Corner radius (px)', {
          defaultValue: 2,
          min: 0,
          max: 20,
          when: (config) => config.waffleShape !== 'circle'
        }),
        toggle('waffleShowCaption', 'Say what one square is worth', true)
      ]
    },
    {
      title: 'DISPLAY',
      controls: [
        tooltip(),
        legend(LEGEND_SHOWN, 'bottom'),
        list('seriesOrder', 'Manual order', 'Manual order: A, B, C')
      ]
    },
    format()
  ];
}

function marimekko(): ISection[] {
  return [
    general(),
    {
      title: 'DISPLAY',
      controls: [
        number('marimekkoGap', 'Gap (px)', { defaultValue: 2, min: 0, max: 12 }),
        toggle('marimekkoShowPercentAxis', 'Percent axis', true),
        number('marimekkoLabelMinWidth', 'Label columns and segments wider than (px)', {
          defaultValue: 48,
          min: 0,
          max: 400
        }),
        tooltip(),
        legend(LEGEND_SHOWN, 'bottom'),
        list('seriesOrder', 'Manual order of the rows', 'Manual order: A, B, C')
      ]
    },
    format()
  ];
}

// ── Ranking ─────────────────────────────────────────────────────────────────────────────────────

function tornado(): ISection[] {
  return [
    general(),
    {
      title: 'BARS',
      help: 'With two values, the first runs left and the second right, back to back.',
      controls: [
        select(
          'tornadoBaseline',
          'Baseline (one value)',
          options(['Zero', 'zero'], ['The average', 'average']),
          'zero'
        ),
        select(
          'tornadoSort',
          'Order',
          options(['Biggest first', 'descending'], ['Smallest first', 'ascending'], ['As listed', 'none']),
          'descending'
        ),
        toggle('tornadoSymmetric', 'Same reach on both sides', true),
        number('tornadoBarSize', 'Bar thickness (px)', { defaultValue: 18, min: 4, max: 48 }),
        number('barRadius', 'Corner radius (px)', { defaultValue: 4, min: 0, max: 20 }),
        toggle('showDataLabels', 'Show values', true),
        gridlines(),
        tooltip()
      ]
    },
    format()
  ];
}

function dotPlot(): ISection[] {
  return [
    general(),
    {
      title: 'DOTS',
      controls: [
        select(
          'dotPlotSort',
          'Order',
          options(['By value', 'value'], ['By name', 'name'], ['As listed', 'none']),
          'value'
        ),
        select('dotPlotSortDir', 'Direction', DIRECTION, 'desc'),
        toggle('dotPlotConnector', 'Join two dots with a line', true),
        number('dotPlotDotSize', 'Dot size (px)', { defaultValue: 9, min: 4, max: 24 }),
        select(
          'dotPlotReference',
          'Reference line',
          options(['None', 'none'], ['Average', 'average'], ['Median', 'median']),
          'none'
        ),
        text('xAxisTitle', 'Value axis title'),
        gridlines(),
        tooltip(),
        legend(
          options(['Bottom', 'bottom'], ['Top', 'top'], ['Left', 'left'], ['Right', 'right'], ['Hidden', 'none']),
          'bottom'
        )
      ]
    },
    format()
  ];
}

/** The sections of each type this file covers, for customize-schema.ts's list of drawn types. */
export const TIME_AND_RANKING_SECTIONS: Record<string, () => ISection[]> = {
  slope,
  bump,
  stream,
  control,
  calendar_heatmap: calendarHeatmap,
  cohort,
  ridgeline,
  bullet,
  waffle,
  marimekko,
  tornado,
  dot_plot: dotPlot
};
