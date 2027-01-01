/**
 * Which reply column came from which DATA slot.
 *
 * The server names the reply's columns by its query plan (`app/charts/configs.py`, `plan()`): grouped
 * columns keep their names, a measure is named after its column, or `<column>__<aggregation>` when that
 * name is already a grouped column, and a column placed twice as a measure appears once. A freshness column
 * is read as MAX. Raw reads (Table's RAW RECORDS, a Scatter without EACH POINT) return the slot columns as
 * they are. This file repeats that plan so a renderer can ask "the X column" or "the Y measures" and get the
 * names the rows are keyed by.
 */
import { SLOTS, type ISlotSpec } from './chart-types';

export type ChartConfigLike = Record<string, unknown>;

export interface IMeasureColumn {
  /** the dataset column (what labels show) */
  column: string;
  aggregation: string;
  /** the reply column the values are under */
  alias: string;
  slot: string;
}

export interface IColumnPlan {
  raw: boolean;
  /** slot key -> the reply columns of that slot (dimension slots, and every slot of a raw read) */
  dims: Record<string, string[]>;
  /** slot key -> the measures of that slot (aggregate reads) */
  measures: Record<string, IMeasureColumn[]>;
  /** every measure in slot order, without repeats */
  allMeasures: IMeasureColumn[];
}

const AGGREGATIONS = ['sum', 'avg', 'count', 'count_distinct', 'min', 'max', 'first', 'last'];

/** The column names placed in one slot, in order (`y.0` and `y.1` are Gauge's value and target). */
export function slotColumns(config: ChartConfigLike, key: string): string[] {
  if (key === 'y.0' || key === 'y.1') {
    const y = Array.isArray(config.y) ? (config.y as unknown[]) : [];
    const item = y[Number(key.slice(-1))];
    return typeof item === 'string' && item ? [item] : [];
  }
  const value = config[key];
  if (typeof value === 'string') return value ? [value] : [];
  if (Array.isArray(value)) return value.filter((item): item is string => typeof item === 'string' && item !== '');
  return [];
}

export function aggregationOf(config: ChartConfigLike, column: string): string {
  const chosen = (config.metricAggregations as Record<string, string> | undefined)?.[column];
  const value = chosen || (typeof config.aggregation === 'string' ? config.aggregation : '') || 'sum';
  return AGGREGATIONS.includes(value) ? value : 'sum';
}

/** The types that always read rows as they are (the server registry's RAW_TYPES). */
const RAW_TYPES = new Set(['ridgeline', 'beeswarm', 'hexbin', 'geo_bubble', 'geo_density', 'geo_flow', 'parallel']);

function isRaw(chartType: string, config: ChartConfigLike): boolean {
  if (RAW_TYPES.has(chartType)) return true;
  if (chartType === 'table') return config.queryMode === 'raw';
  if (chartType === 'scatter' || chartType === 'bubble') return slotColumns(config, 'scatterPointColumn').length === 0;
  return false;
}

function visible(chartType: string, config: ChartConfigLike): ISlotSpec[] {
  const mode = config.queryMode === 'raw' ? 'raw' : 'aggregate';
  return (SLOTS[chartType] ?? []).filter((slot) => !slot.mode || slot.mode === mode);
}

/**
 * The plan of a config, with names checked against the reply: a name the reply doesn't have is looked up
 * without case, then by its position in the plan's column order.
 */
export function planColumns(chartType: string, config: ChartConfigLike, replyColumns: string[] = []): IColumnPlan {
  const slots = visible(chartType, config);
  const plan: IColumnPlan = { raw: isRaw(chartType, config), dims: {}, measures: {}, allMeasures: [] };
  const order: string[] = [];

  if (plan.raw) {
    for (const slot of slots) {
      plan.dims[slot.key] = slotColumns(config, slot.key);
      for (const name of plan.dims[slot.key]) if (!order.includes(name)) order.push(name);
    }
  } else {
    const dimensions: string[] = [];
    const measured: { column: string; aggregation: string; slot: string }[] = [];
    for (const slot of slots) {
      const values = slotColumns(config, slot.key);
      if (slot.role === 'max')
        measured.push(...values.map((column) => ({ column, aggregation: 'max', slot: slot.key })));
      else if (slot.kind === 'dimension') {
        plan.dims[slot.key] = values;
        for (const name of values) if (!dimensions.includes(name)) dimensions.push(name);
      } else
        measured.push(
          ...values.map((column) => ({ column, aggregation: aggregationOf(config, column), slot: slot.key }))
        );
    }
    const taken = new Set(dimensions);
    const byColumn = new Map<string, IMeasureColumn>();
    for (const item of measured) {
      let measure = byColumn.get(item.column);
      if (!measure) {
        const alias = taken.has(item.column) ? `${item.column}__${item.aggregation}` : item.column;
        taken.add(alias);
        measure = { column: item.column, aggregation: item.aggregation, alias, slot: item.slot };
        byColumn.set(item.column, measure);
        plan.allMeasures.push(measure);
      }
      // A measure placed in two slots answers both (the reply has it once).
      (plan.measures[item.slot] ??= []).push({ ...measure, slot: item.slot });
    }
    order.push(...dimensions, ...plan.allMeasures.map((measure) => measure.alias));
  }

  if (replyColumns.length === 0) return plan;
  const resolve = (name: string): string => {
    if (replyColumns.includes(name)) return name;
    const lower = name.toLowerCase();
    const loose = replyColumns.find((column) => column.toLowerCase() === lower);
    if (loose) return loose;
    const index = order.indexOf(name);
    return index >= 0 && replyColumns.length === order.length ? replyColumns[index] : name;
  };
  for (const key of Object.keys(plan.dims)) plan.dims[key] = plan.dims[key].map(resolve);
  for (const key of Object.keys(plan.measures))
    plan.measures[key] = plan.measures[key].map((measure) => ({ ...measure, alias: resolve(measure.alias) }));
  plan.allMeasures = plan.allMeasures.map((measure) => ({ ...measure, alias: resolve(measure.alias) }));
  return plan;
}

/** The first column of a dimension slot (or of any slot, in a raw read), or null. */
export function firstDim(plan: IColumnPlan, key: string): string | null {
  return plan.dims[key]?.[0] ?? null;
}

/** The value columns of a slot: its measures, or in a raw read the columns themselves. */
export function valueColumns(plan: IColumnPlan, key: string): IMeasureColumn[] {
  if (plan.raw)
    return (plan.dims[key] ?? []).map((column) => ({ column, aggregation: 'none', alias: column, slot: key }));
  return plan.measures[key] ?? [];
}

/** The name a column shows under: its alias from `columnAliases`, or the column itself. */
export function columnLabel(config: ChartConfigLike, column: string): string {
  const aliases = config.columnAliases as Record<string, unknown> | undefined;
  const alias = aliases?.[column];
  return typeof alias === 'string' && alias.trim() ? alias : column;
}
