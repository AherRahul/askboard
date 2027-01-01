/**
 * What the Python editor suggests where the cursor is (plan 11, 3.9): there is no language server, so the
 * text before the cursor decides.
 *
 *   sales["re|        the staged frame's columns (also tables["sales"]["re|)
 *   tables["|         the staged names
 *   sales.re|         the frame's columns as attributes, then common DataFrame members
 *   pd. / np. / px. / go. / lab.   that module's common members
 *   anything else     staged names, `tables`, `lab`, `pd`, `np` and a few builtins
 */

export type CompletionContext =
  { kind: 'columns'; alias: string } | { kind: 'aliases' } | { kind: 'members'; object: string } | { kind: 'all' };

const COLUMN_AFTER_TABLES = /\btables\[\s*["']([A-Za-z_]\w*)["']\s*\]\s*\[\s*["'][^"'\n]*$/;
const TABLES_KEY = /\btables\[\s*["'][^"'\n]*$/;
const COLUMN_KEY = /(?:^|[^\w.])([A-Za-z_]\w*)\[\s*["'][^"'\n]*$/;
const MEMBER_OF_TABLES = /\btables\[\s*["']([A-Za-z_]\w*)["']\s*\]\.\w*$/;
const MEMBER = /(?:^|[^\w.])([A-Za-z_]\w*)\.\w*$/;

/** The context at the end of `before` (the script's text up to the cursor); `aliases` are the staged names. */
export function completionContext(before: string, aliases: string[]): CompletionContext {
  const line = before.slice(before.lastIndexOf('\n') + 1);
  const known = new Set(aliases);

  let match = COLUMN_AFTER_TABLES.exec(line);
  if (match) return known.has(match[1]) ? { kind: 'columns', alias: match[1] } : { kind: 'aliases' };
  if (TABLES_KEY.test(line)) return { kind: 'aliases' };
  match = COLUMN_KEY.exec(line);
  if (match && known.has(match[1])) return { kind: 'columns', alias: match[1] };
  match = MEMBER_OF_TABLES.exec(line);
  if (match) return { kind: 'members', object: known.has(match[1]) ? match[1] : 'DataFrame' };
  match = MEMBER.exec(line);
  if (match) return { kind: 'members', object: match[1] };
  return { kind: 'all' };
}

/** Names that work as `frame.name` (columns with spaces or dots only work as `frame["a b"]`). */
export function isAttributeName(name: string): boolean {
  return /^[A-Za-z_]\w*$/.test(name);
}

// ── Static member lists ─────────────────────────────────────────────────────────────────────────

const words = (text: string): string[] => text.split(/\s+/).filter(Boolean);

export const DATAFRAME_MEMBERS = words(`
  head tail shape columns dtypes index values size empty T loc iloc at iat
  groupby agg aggregate apply assign astype copy count describe info nunique value_counts unique
  sort_values sort_index reset_index set_index rename drop dropna fillna isna notna isnull notnull
  duplicated drop_duplicates query filter merge join pivot pivot_table melt stack unstack explode
  sum mean median min max std var quantile corr cumsum cumprod diff pct_change round abs clip shift
  rolling expanding resample nlargest nsmallest sample where mask replace map to_dict to_list tolist
  iterrows itertuples plot str dt cat between isin idxmax idxmin
`);

export const MODULE_MEMBERS: Record<string, string[]> = {
  pd: words(`
    DataFrame Series concat merge to_datetime to_numeric to_timedelta date_range period_range Timestamp
    Timedelta NA NaT isna notna cut qcut get_dummies crosstab pivot_table melt unique factorize json_normalize
    options set_option Categorical Grouper IndexSlice
  `),
  np: words(`
    array arange linspace zeros ones full nan inf isnan isfinite where select round mean median std var sum
    cumsum min max minimum maximum abs sqrt exp log log1p log10 power clip percentile quantile unique
    sort argsort argmax argmin random histogram digitize corrcoef dot
  `),
  px: words(`
    bar line scatter area pie histogram box violin density_heatmap density_contour heatmap imshow treemap
    sunburst funnel scatter_matrix parallel_coordinates choropleth timeline strip ecdf
  `),
  go: words('Figure Bar Scatter Pie Histogram Heatmap Box Indicator Table Layout Waterfall Funnel Candlestick'),
  plt: words('figure subplots plot bar barh scatter hist pie title xlabel ylabel legend tight_layout gcf gca'),
  sns: words('barplot lineplot scatterplot histplot boxplot heatmap countplot pairplot set_theme')
};

/** The `lab` helper inside the sandbox (4.8). */
export const LAB_MEMBERS = [
  {
    name: 'output',
    detail: 'lab.output(name, value): show a table, figure, text or JSON',
    snippet: 'output("${1:name}", ${2:df})'
  },
  { name: 'params', detail: 'dict of run parameters', snippet: 'params' }
];

/** Names every script has (staged frames come first in the list). */
export const GLOBAL_NAMES = [
  { name: 'tables', detail: 'dict of staged DataFrames' },
  { name: 'lab', detail: 'Python editor helper: lab.output(name, value)' },
  { name: 'pd', detail: 'pandas' },
  { name: 'np', detail: 'NumPy' }
];

export const SNIPPETS = [
  { name: 'import numpy as np', detail: 'import' },
  { name: 'import plotly.express as px', detail: 'import' },
  { name: 'import matplotlib.pyplot as plt', detail: 'import' },
  { name: 'import seaborn as sns', detail: 'import' }
];
