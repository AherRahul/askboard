/**
 * Option builders for Chord (flows between the members of one group) and Circle packing (groups nested
 * in groups, sized by value). Pure, like options.ts: reply rows and config in, an option or a message out.
 */
import { categoryLabel, formatPercent, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import { message, mix, readIn, rowsText, type ICustomParams, type Shape } from './drawing-kit';
import {
  baseOption,
  compareNames,
  foldGroups,
  MAX_SERIES,
  nameOf,
  OTHER,
  pxOf,
  readBool,
  readList,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import { packSiblings, type ICircle } from './pack-layout';

// ── Chord ───────────────────────────────────────────────────────────────────────────────────────

export interface IFlow {
  source: string;
  target: string;
  value: number;
}

export interface IChordModel {
  /** the places around the circle, in drawing order */
  nodes: { name: string; out: number; in: number; color: string }[];
  flows: IFlow[];
  /** places folded into "Other" (past eight, so every place keeps its own colour) */
  folded: string[];
  /** flows left out: below zero, or within "Other" */
  negatives: number;
}

/**
 * The places and flows of a chord: values added up per (from, to) pair, places past eight folded into
 * "Other" (the smallest by traffic), and places sorted by traffic, by name or as they first appear.
 */
export function chordModel(ctx: IRenderContext, source: string, target: string, value: string): IChordModel {
  const { config, rows } = ctx;
  const sums = new Map<string, IFlow>();
  const traffic = new Map<string, number>();
  const seen: string[] = [];
  let negatives = 0;
  for (const row of rows) {
    const amount = toNumber(row[value]);
    if (amount === null || amount === 0) continue;
    if (amount < 0) {
      negatives += 1;
      continue;
    }
    const from = categoryLabel(row[source]);
    const to = categoryLabel(row[target]);
    for (const name of [from, to]) {
      if (!traffic.has(name)) seen.push(name);
      traffic.set(name, (traffic.get(name) ?? 0) + amount);
    }
    const key = `${from}\u0001${to}`;
    const flow = sums.get(key) ?? { source: from, target: to, value: 0 };
    flow.value += amount;
    sums.set(key, flow);
  }

  const fold = foldGroups(traffic, MAX_SERIES, readList(config, 'seriesOrder'));
  const rename = (name: string) => (fold.folded.has(name) ? OTHER : name);
  const merged = new Map<string, IFlow>();
  for (const flow of sums.values()) {
    const from = rename(flow.source);
    const to = rename(flow.target);
    const key = `${from}\u0001${to}`;
    const item = merged.get(key) ?? { source: from, target: to, value: 0 };
    item.value += flow.value;
    merged.set(key, item);
  }
  const flows = [...merged.values()];

  // Colours follow the place (its slot in name order), whatever order the places are drawn in.
  const colorOf = new Map(fold.kept.map((name, i) => [name, seriesColor(ctx, i, name)]));
  const outOf = new Map<string, number>();
  const inOf = new Map<string, number>();
  for (const flow of flows) {
    outOf.set(flow.source, (outOf.get(flow.source) ?? 0) + flow.value);
    inOf.set(flow.target, (inOf.get(flow.target) ?? 0) + flow.value);
  }
  const sort = readString(config, 'chordSort', 'traffic');
  const order = [...fold.kept];
  const total = (name: string) => (outOf.get(name) ?? 0) + (inOf.get(name) ?? 0);
  if (sort === 'traffic') order.sort((a, b) => total(b) - total(a) || compareNames(a, b));
  if (sort === 'none') {
    const first = (name: string) => (name === OTHER ? Infinity : seen.indexOf(name));
    order.sort((a, b) => first(a) - first(b));
  }
  const nodes = order.map((name) => ({
    name,
    out: outOf.get(name) ?? 0,
    in: inOf.get(name) ?? 0,
    color: colorOf.get(name) ?? ctx.theme.other
  }));
  return { nodes, flows, folded: [...fold.folded], negatives };
}

/**
 * Chord (3.13.16): the places of SOURCE and TARGET around a circle, each arc as long as its traffic (out
 * and in), and a ribbon from each source to each target as wide as the flow, in the source's colour.
 * Hovering a place lights up its ribbons. Reads: x (from), series (to), y (value), chordPadAngle (radians),
 * chordInnerRadius, chordRibbonOpacity, chordShowLabels, chordSort (traffic, name, none), seriesOrder,
 * tooltipEnabled, colors and the value format.
 */
export function chordOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const source = firstDim(plan, 'x');
  const target = firstDim(plan, 'series');
  const measure = valueColumns(plan, 'y')[0];
  if (!source || !target || !measure) return message('Add the from, to and value fields.');
  const model = chordModel(ctx, source, target, measure.alias);
  if (model.flows.length === 0) {
    return model.negatives
      ? message('A chord diagram cannot show negative flows.', [
          `All ${rowsText(model.negatives)} with a value are below zero. A flow needs a positive amount.`
        ])
      : message('There are no flows to draw.', ['No row has a value above zero for these filters.']);
  }

  const format = valueFormatter(ctx, measure.column);
  const label = nameOf(ctx, measure.column);
  const labels = readBool(config, 'chordShowLabels', true);
  const outer = labels ? 66 : 88;
  const inner = outer * readIn(config, 'chordInnerRadius', 0.9, 0.5, 0.98);
  const pad = (readIn(config, 'chordPadAngle', 0.03, 0, 0.3) * 180) / Math.PI;
  const opacity = readIn(config, 'chordRibbonOpacity', 0.6, 0.05, 1);
  const grand = model.flows.reduce((sum, flow) => sum + flow.value, 0);

  const notes: string[] = [];
  if (model.folded.length)
    notes.push(`${model.folded.length} smaller places are combined in "${OTHER}" so each place keeps its own colour.`);
  if (model.negatives)
    notes.push(`${rowsText(model.negatives)} below zero ${model.negatives === 1 ? 'is' : 'are'} left out.`);

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: {
          dataType?: string;
          name: string;
          data: { source?: string; target?: string; value?: number };
        }) => {
          if (item.dataType === 'edge') {
            const flow = item.data;
            const back = model.flows.find((other) => other.source === flow.target && other.target === flow.source);
            const lines = [{ name: label, value: format(flow.value) }];
            if (back && flow.source !== flow.target)
              lines.push({ name: `${flow.target} → ${flow.source}`, value: format(back.value) });
            return tooltipHtml(`${flow.source} → ${flow.target}`, lines);
          }
          const node = model.nodes.find((item2) => item2.name === item.name);
          if (!node) return '';
          return tooltipHtml(node.name, [
            { name: 'Out', value: format(node.out), color: node.color },
            { name: 'In', value: format(node.in) },
            { name: 'Share of all flows', value: formatPercent(grand ? (node.out + node.in) / (2 * grand) : 0) }
          ]);
        }
      }),
      series: [
        {
          type: 'chord',
          id: 'chord',
          name: label,
          center: ['50%', '50%'],
          radius: [`${inner}%`, `${outer}%`],
          startAngle: 90,
          clockwise: true,
          padAngle: pad,
          minAngle: 1,
          itemStyle: { borderColor: theme.surface, borderWidth: 1, borderRadius: 0 },
          lineStyle: { color: 'source', opacity, width: 0 },
          label: {
            show: labels,
            position: 'outside',
            distance: px(6),
            color: theme.ink,
            fontSize: px(12),
            width: px(110),
            overflow: 'truncate',
            ellipsis: '…'
          },
          // Short arcs side by side would print their names on top of each other: the later one gives way.
          labelLayout: { hideOverlap: true },
          emphasis: { focus: 'adjacency', lineStyle: { opacity: Math.min(1, opacity + 0.3) } },
          blur: { itemStyle: { opacity: 0.35 }, lineStyle: { opacity: 0.08 } },
          data: model.nodes.map((node) => ({ name: node.name, itemStyle: { color: node.color } })),
          // A ribbon's name is its source place (ECharts would call it "A > B"), so clicking one cross-filters
          // a dashboard to that place, as clicking the place's own arc does.
          links: model.flows.map((flow) => ({
            id: flow.source,
            source: flow.source,
            target: flow.target,
            value: flow.value
          }))
        }
      ]
    }
  };
}

// ── Circle packing ──────────────────────────────────────────────────────────────────────────────

export interface IPackedNode {
  name: string;
  value: number;
  /** the PARENT this group sits in ('' without a parent field; the parent's own name for a parent) */
  parent: string;
  level: 'parent' | 'leaf';
  x: number;
  y: number;
  r: number;
  color: string;
}

/**
 * Nested circles in pixels, centred in a `width` x `height` box: leaves sized by value (area), packed
 * inside their parent with `padding` pixels around each, the parents packed together. The padding is
 * given in pixels, so the layout runs twice: once to learn the scale, once with the padding at that scale.
 */
export function packNested(
  groups: { name: string; parent: string; value: number }[],
  width: number,
  height: number,
  padding: number
): { nodes: Omit<IPackedNode, 'color'>[]; radius: number } {
  const parents = [...new Set(groups.map((group) => group.parent))];
  const nested = parents.length > 1 || parents[0] !== '';
  const fit = Math.max(1, Math.min(width, height) / 2 - 2);

  const run = (pad: number) => {
    const byParent = parents.map((parent) => {
      const leaves = groups
        .filter((group) => group.parent === parent)
        .sort((a, b) => b.value - a.value)
        .map((group) => ({ group, circle: { x: 0, y: 0, r: Math.sqrt(group.value) + pad } as ICircle }));
      const inner = packSiblings(leaves.map((leaf) => leaf.circle));
      // A parent is packed one padding wider than it is drawn, so neighbouring parents never touch.
      return { parent, leaves, circle: { x: 0, y: 0, r: inner + (nested ? pad * 2 : 0) } as ICircle };
    });
    const ordered = [...byParent].sort((a, b) => b.circle.r - a.circle.r);
    const outer = nested ? packSiblings(ordered.map((item) => item.circle)) : byParent[0].circle.r;
    return { byParent, outer };
  };

  const first = run(0);
  const scale0 = fit / (first.outer || 1);
  const { byParent, outer } = run(padding / scale0);
  const scale = fit / (outer || 1);
  const cx = width / 2;
  const cy = height / 2;
  const pad = padding / scale0;
  const nodes: Omit<IPackedNode, 'color'>[] = [];
  for (const item of byParent) {
    const value = item.leaves.reduce((sum, leaf) => sum + leaf.group.value, 0);
    if (nested) {
      nodes.push({
        name: item.parent,
        value,
        parent: item.parent,
        level: 'parent',
        x: cx + item.circle.x * scale,
        y: cy + item.circle.y * scale,
        r: (item.circle.r - pad) * scale
      });
    }
    for (const leaf of item.leaves) {
      nodes.push({
        name: leaf.group.name,
        value: leaf.group.value,
        parent: item.parent,
        level: 'leaf',
        x: cx + (item.circle.x + leaf.circle.x) * scale,
        y: cy + (item.circle.y + leaf.circle.y) * scale,
        r: Math.max(0.5, (leaf.circle.r - pad) * scale)
      });
    }
  }
  return { nodes, radius: outer * scale };
}

/**
 * Circle packing (3.13.27): one circle per GROUP value, its area the value, inside one circle per PARENT
 * value when PARENT / LEVEL 2 is set. Parents take the palette in name order (eight at most, the rest in
 * "Other"); their groups are a deeper tint of the same colour. Groups with room are named, bigger ones
 * also show their value. Reads: x (group), series (parent), y (value), circlePackPadding,
 * circlePackShowLabels, circlePackLabelThreshold, seriesOrder, tooltipEnabled, colors and the value format.
 */
export function circlePackOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const groupColumn = firstDim(plan, 'x');
  const parentColumn = firstDim(plan, 'series');
  const measure = valueColumns(plan, 'y')[0];
  if (!groupColumn || !measure) return message('Add the group and value fields.');
  const label = nameOf(ctx, measure.column);

  const sums = new Map<string, { name: string; parent: string; value: number }>();
  for (const row of ctx.rows) {
    const value = toNumber(row[measure.alias]);
    if (value === null) continue;
    const name = categoryLabel(row[groupColumn]);
    const parent = parentColumn ? categoryLabel(row[parentColumn]) : '';
    const key = `${parent}\u0001${name}`;
    const item = sums.get(key) ?? { name, parent, value: 0 };
    item.value += value;
    sums.set(key, item);
  }
  const all = [...sums.values()];
  const groups = all.filter((group) => group.value > 0);
  const dropped = all.length - groups.length;
  if (groups.length === 0) {
    return message('There is nothing above zero to draw.', [
      `Circle sizes show ${label}, so a group needs a value above zero to have a circle.`
    ]);
  }

  // Parents past eight fold into "Other", so every parent keeps its own colour.
  let parents = [''];
  if (parentColumn) {
    const totals = new Map<string, number>();
    for (const group of groups) totals.set(group.parent, (totals.get(group.parent) ?? 0) + group.value);
    const fold = foldGroups(totals, MAX_SERIES, readList(config, 'seriesOrder'));
    parents = fold.kept;
    for (const group of groups) if (fold.folded.has(group.parent)) group.parent = OTHER;
  }
  const colorOf = new Map(parents.map((parent, i) => [parent, seriesColor(ctx, i, parent || label, measure.column)]));

  const width = ctx.size?.width ?? 640;
  const height = ctx.size?.height ?? 400;
  const padding = px(readIn(config, 'circlePackPadding', 4, 0, 24));
  const { nodes } = packNested(groups, width, height, padding);
  const packed: IPackedNode[] = nodes.map((node) => ({ ...node, color: colorOf.get(node.parent) ?? theme.other }));

  const format = valueFormatter(ctx, measure.column);
  const short = valueFormatter(ctx, measure.column, 'compact');
  const showLabels = readBool(config, 'circlePackShowLabels', true);
  const threshold = px(readIn(config, 'circlePackLabelThreshold', 14, 4, 80));
  const total = groups.reduce((sum, group) => sum + group.value, 0);
  const parentTotal = new Map<string, number>();
  for (const group of groups) parentTotal.set(group.parent, (parentTotal.get(group.parent) ?? 0) + group.value);

  const renderItem = (params: ICustomParams): Shape => {
    const node = packed[params.dataIndex];
    const leaf = node.level === 'leaf';
    // Text sits on a tint mixed from the surface, so the ink colour reads on it in both themes.
    const fill = leaf ? mix(theme.surface, node.color, 0.55) : mix(theme.surface, node.color, 0.1);
    const children: Shape[] = [
      {
        type: 'circle',
        shape: { cx: node.x, cy: node.y, r: node.r },
        style: { fill, stroke: leaf ? theme.surface : mix(theme.surface, node.color, 0.5), lineWidth: 1 },
        emphasis: { style: { stroke: theme.ink, lineWidth: 1.5 } }
      }
    ];
    if (showLabels && leaf && node.r >= threshold) {
      const roomy = node.r >= threshold * 2;
      children.push({
        type: 'text',
        silent: true,
        style: {
          text: roomy ? `{name|${plain(node.name)}}\n{value|${plain(short(node.value))}}` : plain(node.name),
          x: node.x,
          y: node.y,
          align: 'center',
          verticalAlign: 'middle',
          width: node.r * 1.7,
          overflow: 'truncate',
          ellipsis: '…',
          fill: theme.ink,
          fontSize: px(11),
          rich: {
            name: { fill: theme.ink, fontSize: px(12), fontWeight: 600, lineHeight: px(16) },
            value: { fill: theme.ink, fontSize: px(11), lineHeight: px(14) }
          }
        }
      });
    }
    if (showLabels && !leaf && node.r >= px(36)) {
      // The name sits just inside the top of the circle, cut to the circle's width at that height, with a
      // halo of the parent's fill so it stays readable where a group's circle reaches up under it.
      const drop = px(16);
      const chord = 2 * Math.sqrt(Math.max(0, 2 * node.r * drop - drop * drop));
      children.push({
        type: 'text',
        silent: true,
        z2: 10,
        style: {
          text: node.name,
          x: node.x,
          y: node.y - node.r + px(4),
          align: 'center',
          verticalAlign: 'top',
          width: Math.max(px(24), chord - px(8)),
          overflow: 'truncate',
          ellipsis: '…',
          fill: theme.ink,
          fontSize: px(12),
          fontWeight: 600,
          // In a custom series a text's stroke is its glyph outline (textBorderColor would box it).
          stroke: fill,
          lineWidth: px(3)
        }
      });
    }
    return { type: 'group', children };
  };

  return {
    note: dropped ? `${rowsText(dropped, 'group')} at or below zero ${dropped === 1 ? 'is' : 'are'} left out.` : null,
    option: {
      ...baseOption(ctx),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { dataIndex: number }) => {
          const node = packed[item.dataIndex];
          if (!node) return '';
          if (node.level === 'parent') {
            const count = groups.filter((group) => group.parent === node.name).length;
            return tooltipHtml(node.name, [
              { name: label, value: format(node.value), color: node.color },
              { name: 'Share of the total', value: formatPercent(total ? node.value / total : 0) },
              { name: 'Groups inside', value: String(count) }
            ]);
          }
          const lines: { name: string; value: string; color?: string }[] = [
            { name: label, value: format(node.value), color: node.color }
          ];
          if (parentColumn) {
            const within = parentTotal.get(node.parent) ?? 0;
            lines.push({ name: `Share of ${node.parent}`, value: formatPercent(within ? node.value / within : 0) });
          }
          lines.push({ name: 'Share of the total', value: formatPercent(total ? node.value / total : 0) });
          return tooltipHtml(node.name, lines);
        }
      }),
      series: [
        {
          type: 'custom',
          id: 'circle-pack',
          name: label,
          coordinateSystem: 'none',
          renderItem,
          // A click on a parent is no single group: it carries no name, so it doesn't cross-filter.
          data: packed.map((node) => ({
            name: node.level === 'leaf' ? node.name : '',
            value: [node.x, node.y, node.r]
          }))
        }
      ]
    }
  };
}

/** Text going into ECharts rich labels: braces and bars would be read as markup. */
function plain(text: string): string {
  return text.replace(/[{}|]/g, '');
}
