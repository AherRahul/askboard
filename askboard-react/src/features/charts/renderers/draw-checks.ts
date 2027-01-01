/**
 * Whether a reply can be drawn at all, checked before a chart type's own builder runs.
 *
 * The server already refuses fields of the wrong kind (a text column summed, a number on a date slot), so
 * these are the cases that only the rows show: the value field came back without a single number (every
 * row empty, or text that isn't a number), every value is zero on a type where zero draws nothing, or a
 * funnel with stages below zero. Each answer names the field, so the reader knows what to change, in
 * place of an empty frame with axes and nothing on them.
 *
 * The types' own builders keep their sharper messages for the rest ("A slope chart compares two
 * periods.", "A waffle can't show negative values."); `drawSafely` is the net under all of them, for a
 * builder that throws or answers with neither a drawing nor a message.
 */
import { toNumber } from '../format';
import { planColumns, valueColumns, type IMeasureColumn } from './columns';
import { message } from './drawing-kit';
import { nameOf, type IBuilt, type IRenderContext } from './option-kit';

/** The types whose point needs both its X and its Y number, so either one empty leaves nothing to draw. */
const PAIRED = new Set(['scatter', 'bubble', 'hexbin']);

/** The types that draw nothing you can see when every value is zero (no bar, stage, step or band). */
const BLANK_AT_ZERO = new Set(['bar', 'funnel', 'waterfall', 'tornado', 'stream']);

/** The value slots a type can't draw without: Gauge and Bullet keep their value in `y.0`. */
function requiredSlots(chartType: string): string[] {
  if (PAIRED.has(chartType)) return ['x', 'y'];
  if (chartType === 'gauge' || chartType === 'bullet') return ['y.0'];
  return ['y'];
}

/** "Revenue", "Revenue and Orders", "Revenue, Orders and Margin". */
function joinNames(names: string[]): string {
  if (names.length <= 1) return names.join('');
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/** The title of the "value field has no numbers" message, so ChartView can say why when a rate is missing. */
export const NO_NUMBERS = 'There are no numbers to draw.';

/**
 * The message to show in place of the chart when its rows can't make one, or null when the type's
 * builder should draw. An empty reply is not checked here: the callers say "No data for these filters."
 */
export function cannotDraw(ctx: IRenderContext): IBuilt['message'] {
  const { rows, chartType } = ctx;
  if (rows.length === 0) return null;
  // The value fields as the reply names them (a raw read returns the columns as they are).
  const plan = planColumns(chartType, ctx.config, ctx.columns);
  const fields = requiredSlots(chartType).flatMap((slot) => valueColumns(plan, slot));
  if (fields.length === 0) return null;
  const numbers = fields.map((field) => rows.map((row) => toNumber(row[field.alias])));
  const name = (field: IMeasureColumn) => nameOf(ctx, field.column);

  // No numbers at all: for a point type, one empty axis is enough to leave nothing to draw.
  const empty = fields.filter((_, index) => numbers[index].every((value) => value === null));
  if (PAIRED.has(chartType) ? empty.length > 0 : empty.length === fields.length) {
    const names = empty.map(name);
    return {
      title: NO_NUMBERS,
      lines: [
        `${joinNames(names)} ${names.length === 1 ? 'has' : 'have'} no numbers in the rows these filters return.`,
        'Choose another value field, or change the filters.'
      ]
    };
  }

  // Every value zero: a bar, a funnel stage or a waterfall step of zero is not there to see.
  const present = numbers.flat().filter((value): value is number => value !== null);
  if (BLANK_AT_ZERO.has(chartType) && present.every((value) => value === 0)) {
    const names = fields.map(name);
    return {
      title: 'Every value is zero.',
      lines: [`${joinNames(names)} ${names.length === 1 ? 'is' : 'are'} 0 in every row, so there is nothing to draw.`]
    };
  }

  // A funnel narrows from stage to stage: a stage below zero has no width to draw.
  if (chartType === 'funnel') {
    const below = present.filter((value) => value < 0).length;
    if (below > 0) {
      return {
        title: "A funnel can't show negative values.",
        lines: [
          `${joinNames(fields.map(name))} is below zero in ${below} ${below === 1 ? 'stage' : 'stages'}.`,
          'Try a Bar or Waterfall chart for values that go below zero.'
        ]
      };
    }
  }
  return null;
}

/** The answer when a builder fails: said plainly, with the way out, never an empty frame. */
const NOT_DRAWN = message("This chart can't be drawn from this data.", [
  'Try other fields, or another chart type for these fields.'
]);

/**
 * Runs a type's builder behind the checks above. A builder that throws, or answers with neither a
 * drawing nor a message, shows NOT_DRAWN instead of a blank box (and the error goes to the console).
 */
export function drawSafely(build: (ctx: IRenderContext) => IBuilt, ctx: IRenderContext): IBuilt {
  const problem = cannotDraw(ctx);
  if (problem) return { option: null, message: problem };
  try {
    const built = build(ctx);
    return built.option || built.message ? built : NOT_DRAWN;
  } catch (error) {
    console.error(`The ${ctx.chartType} chart could not be built`, error);
    return NOT_DRAWN;
  }
}
