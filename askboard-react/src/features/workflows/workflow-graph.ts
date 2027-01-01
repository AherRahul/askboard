/**
 * The builder's graph (plan 10, 3.18, 3.21, 3.22 and 5.4), kept apart from React so it can be tested:
 *
 * - the graph store: a reducer over `{nodes, edges}` with undo and redo (50 steps); typing in one field merges into
 *   one undo step, a drag is one step;
 * - where a step lands when it is clicked in the palette, and the layer bands behind the canvas;
 * - the connection rules (no link into an input, none out of an output, no loops, no duplicates);
 * - "Connect in order", "Arrange by stage" and "Start from a template";
 * - "Export as JSON" and "Import from JSON";
 * - the counters and the "Active Connections" lines of the Properties panel.
 */
import type { ICatalogStep, IWfEdge, IWfNode, Layer, StepConfig } from './workflow-types';

export interface IGraph {
  nodes: IWfNode[];
  edges: IWfEdge[];
}

export const EMPTY_GRAPH: IGraph = { nodes: [], edges: [] };

// ── Ids ─────────────────────────────────────────────────────────────────────────────────────────

/** "n_7k2c3f": short, readable, and within the server's 32-character id rule. */
export function newId(prefix: 'n' | 'e', taken: Iterable<string> = [], random: () => number = Math.random): string {
  const used = new Set(taken);
  for (;;) {
    const hex = Math.floor(random() * 0xffffff)
      .toString(16)
      .padStart(6, '0');
    const id = `${prefix}_${hex}`;
    if (!used.has(id)) return id;
  }
}

/** A deep copy of plain JSON values (the catalogue's defaults are shared between nodes otherwise). */
export function copyJson<T>(value: T): T {
  return value === undefined ? value : (JSON.parse(JSON.stringify(value)) as T);
}

/** JSON with sorted keys, so two graphs compare equal whatever order their keys arrived in. */
export function stableStringify(value: unknown): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value) ?? 'null';
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(',')}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .filter(([, item]) => item !== undefined)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${stableStringify(item)}`).join(',')}}`;
}

// ── New steps ───────────────────────────────────────────────────────────────────────────────────

/** A step as the palette adds it: the palette's name and description, the catalogue's defaults. */
export function makeNode(step: ICatalogStep, id: string, position: { x: number; y: number }): IWfNode {
  return {
    id,
    type: step.type,
    layer: step.layer,
    name: step.name,
    description: step.description,
    position: { x: Math.round(position.x), y: Math.round(position.y) },
    config: copyJson(step.defaults) ?? {},
    error_handling: 'fail',
    retries: null
  };
}

// ── Layout: bands, columns and where a step lands ───────────────────────────────────────────────

export const BAND_WIDTH = 380;
export const BAND_GAP = 20;
export const NODE_WIDTH = 220;
export const NODE_GAP = 40;
/** A processing column beyond the first (Arrange by stage with steps after steps). */
export const COLUMN_STEP = 260;
/** The first step of a band sits under the band's label strip. */
export const FIRST_Y = 96;

/** About how tall each card is before React Flow has measured it (cards with inline controls are taller). */
const HEIGHTS: Record<string, number> = { database: 245, filter: 200, join: 245 };
export const nodeHeight = (type: string, measured?: number): number => measured ?? HEIGHTS[type] ?? 120;

export interface IBand {
  layer: Layer;
  x: number;
  width: number;
}

/**
 * How deep each processing step sits: 1 for a step fed straight from inputs (or not fed at all), 2 for one fed by
 * a depth-1 step, and so on (the longest path). Loops stop counting.
 */
export function processingDepths(graph: IGraph): Map<string, number> {
  const byId = new Map(graph.nodes.map((node) => [node.id, node]));
  const depth = new Map<string, number>();
  const visiting = new Set<string>();
  const of = (id: string): number => {
    const known = depth.get(id);
    if (known !== undefined) return known;
    if (visiting.has(id)) return 1;
    visiting.add(id);
    let best = 0;
    for (const edge of graph.edges) {
      if (edge.target !== id) continue;
      const source = byId.get(edge.source);
      if (source?.layer === 'processing') best = Math.max(best, of(source.id));
    }
    visiting.delete(id);
    depth.set(id, best + 1);
    return best + 1;
  };
  for (const node of graph.nodes) if (node.layer === 'processing') of(node.id);
  return depth;
}

/** The three bands (input, processing, output); the processing band widens for each extra column of steps. */
export function bandLayout(graph: IGraph): IBand[] {
  const columns = Math.max(1, ...processingDepths(graph).values());
  const processingWidth = BAND_WIDTH + (columns - 1) * COLUMN_STEP;
  const processingX = BAND_WIDTH + BAND_GAP;
  return [
    { layer: 'input', x: 0, width: BAND_WIDTH },
    { layer: 'processing', x: processingX, width: processingWidth },
    { layer: 'output', x: processingX + processingWidth + BAND_GAP, width: BAND_WIDTH }
  ];
}

const bandOf = (graph: IGraph, layer: Layer): IBand => bandLayout(graph).find((band) => band.layer === layer)!;

/** The left edge of a card centred in a band's first column. */
export const columnX = (band: IBand, column = 1): number =>
  band.x + (BAND_WIDTH - NODE_WIDTH) / 2 + (column - 1) * COLUMN_STEP;

/** A clicked palette item lands in its layer's column, under the last step of that layer (3.21). */
export function placeInLayer(
  graph: IGraph,
  layer: Layer,
  heights: Record<string, number> = {}
): { x: number; y: number } {
  const band = bandOf(graph, layer);
  const same = graph.nodes.filter((node) => node.layer === layer);
  const bottom = same.reduce(
    (lowest, node) => Math.max(lowest, node.position.y + nodeHeight(node.type, heights[node.id]) + NODE_GAP),
    FIRST_Y
  );
  return { x: columnX(band), y: bottom };
}

/**
 * "Arrange by stage" (3.18): inputs in the input column, processing steps in columns by how deep they sit, outputs in
 * the output column; within a column, top to bottom in their current order, 40 px apart.
 */
export function arrangeByStage(graph: IGraph, heights: Record<string, number> = {}): IWfNode[] {
  const depths = processingDepths(graph);
  const bands = bandLayout(graph);
  const columnOf = (node: IWfNode): string =>
    node.layer === 'processing' ? `p${depths.get(node.id) ?? 1}` : node.layer;
  const columns = new Map<string, IWfNode[]>();
  for (const node of graph.nodes) {
    const key = columnOf(node);
    columns.set(key, [...(columns.get(key) ?? []), node]);
  }
  const placed = new Map<string, { x: number; y: number }>();
  for (const [key, nodes] of columns) {
    const ordered = [...nodes].sort((a, b) => a.position.y - b.position.y || a.position.x - b.position.x);
    const layer: Layer = key.startsWith('p') ? 'processing' : (key as Layer);
    const band = bands.find((item) => item.layer === layer)!;
    const x = columnX(band, layer === 'processing' ? Number(key.slice(1)) : 1);
    let y = FIRST_Y;
    for (const node of ordered) {
      placed.set(node.id, { x, y });
      y += nodeHeight(node.type, heights[node.id]) + NODE_GAP;
    }
  }
  return graph.nodes.map((node) => ({ ...node, position: placed.get(node.id) ?? node.position }));
}

// ── Links ───────────────────────────────────────────────────────────────────────────────────────

/** True when `to` can be reached from `from` along the links. */
export function reaches(graph: IGraph, from: string, to: string): boolean {
  const seen = new Set<string>();
  const todo = [from];
  while (todo.length) {
    const current = todo.pop()!;
    if (current === to) return true;
    if (seen.has(current)) continue;
    seen.add(current);
    for (const edge of graph.edges) if (edge.source === current) todo.push(edge.target);
  }
  return false;
}

/** Why a link can't be drawn (3.22 and 4.15 rule 3), or null when it can. */
export function connectionProblem(graph: IGraph, source: string, target: string): string | null {
  const from = graph.nodes.find((node) => node.id === source);
  const to = graph.nodes.find((node) => node.id === target);
  if (!from || !to) return 'Link two steps on the canvas.';
  if (source === target) return "A step can't link to itself.";
  if (to.layer === 'input') return 'Nothing can link into an input.';
  if (from.layer === 'output') return "An output can't link onward.";
  if (graph.edges.some((edge) => edge.source === source && edge.target === target))
    return `${from.name} is already linked to ${to.name}.`;
  if (reaches(graph, target, source)) return `That link would make a loop between ${from.name} and ${to.name}.`;
  return null;
}

/** A Join's left input is order 0 and its right 1: a new link takes the lowest order its target doesn't use. */
export function nextOrder(edges: IWfEdge[], target: string): number {
  const used = new Set(edges.filter((edge) => edge.target === target).map((edge) => edge.order));
  let order = 0;
  while (used.has(order)) order += 1;
  return order;
}

export function makeEdge(graph: IGraph, source: string, target: string, id: string): IWfEdge {
  return { id, source, target, order: nextOrder(graph.edges, target) };
}

/**
 * "Connect in order" and "Connect all steps" (3.18, 3.23): every input to the first processing step, the
 * processing steps in order of their x position, the last one to every output; with no processing steps, every
 * input to every output. The links it draws replace the canvas's links (Undo brings them back).
 */
export function connectInOrder(
  graph: IGraph,
  idFor: (taken: string[]) => string = (taken) => newId('e', taken)
): IWfEdge[] {
  const inputs = graph.nodes.filter((node) => node.layer === 'input');
  const outputs = graph.nodes.filter((node) => node.layer === 'output');
  const steps = graph.nodes
    .filter((node) => node.layer === 'processing')
    .sort((a, b) => a.position.x - b.position.x || a.position.y - b.position.y);
  const pairs: [string, string][] = [];
  if (steps.length === 0) {
    for (const input of inputs) for (const output of outputs) pairs.push([input.id, output.id]);
  } else {
    for (const input of inputs) pairs.push([input.id, steps[0].id]);
    for (let index = 1; index < steps.length; index++) pairs.push([steps[index - 1].id, steps[index].id]);
    for (const output of outputs) pairs.push([steps[steps.length - 1].id, output.id]);
  }
  const edges: IWfEdge[] = [];
  for (const [source, target] of pairs) {
    const id = idFor(edges.map((edge) => edge.id));
    edges.push({ id, source, target, order: nextOrder(edges, target) });
  }
  return edges;
}

/** True when "Connect in order" has something to link (an input and an output); the menu item itself stays enabled. */
export const canConnectInOrder = (graph: IGraph): boolean =>
  graph.nodes.some((node) => node.layer === 'input') && graph.nodes.some((node) => node.layer === 'output');

// ── Start from a template (3.22) ────────────────────────────────────────────────────────────────

/** Database -> Clean NA -> Aggregate -> Store to Database, and Email fed from Aggregate; default settings. */
export function etlTemplate(steps: ICatalogStep[], random: () => number = Math.random): IGraph {
  const byType = new Map(steps.map((step) => [step.type, step]));
  const wanted = ['database', 'clean_na', 'aggregate', 'store_database', 'email'];
  const ids: string[] = [];
  const nodes: IWfNode[] = [];
  for (const type of wanted) {
    const step = byType.get(type);
    if (!step) continue;
    const id = newId('n', ids, random);
    ids.push(id);
    nodes.push(makeNode(step, id, { x: 0, y: 0 }));
  }
  const idOf = (type: string): string | undefined => nodes.find((node) => node.type === type)?.id;
  const links: [string, string][] = [
    ['database', 'clean_na'],
    ['clean_na', 'aggregate'],
    ['aggregate', 'store_database'],
    ['aggregate', 'email']
  ];
  const edges: IWfEdge[] = [];
  for (const [from, to] of links) {
    const source = idOf(from);
    const target = idOf(to);
    if (!source || !target) continue;
    const id = newId(
      'e',
      edges.map((edge) => edge.id),
      random
    );
    edges.push({ id, source, target, order: nextOrder(edges, target) });
  }
  // Store to Database first, then Email, in the output column.
  const graph = { nodes, edges };
  return { nodes: arrangeByStage(graph), edges };
}

// ── Counters and the Active Connections list (3.23) ─────────────────────────────────────────────

export interface ICounts {
  inputs: number;
  steps: number;
  outputs: number;
  links: number;
}

export function countsOf(graph: IGraph): ICounts {
  const count = (layer: Layer): number => graph.nodes.filter((node) => node.layer === layer).length;
  return { inputs: count('input'), steps: count('processing'), outputs: count('output'), links: graph.edges.length };
}

/** "Database → Visual Transform": an arrow, since the steps run in that direction. */
export function edgeLabel(graph: IGraph, edge: IWfEdge): string {
  const name = (id: string): string => graph.nodes.find((node) => node.id === id)?.name ?? id;
  return `${name(edge.source)} → ${name(edge.target)}`;
}

// ── The graph store ─────────────────────────────────────────────────────────────────────────────

export const HISTORY_LIMIT = 50;

export interface IGraphState extends IGraph {
  past: IGraph[];
  future: IGraph[];
  /** The last change's merge key: typing in the same field again replaces that undo step instead of adding one. */
  mergeKey: string | null;
}

export type NodePatch = Partial<Pick<IWfNode, 'name' | 'description' | 'error_handling' | 'retries' | 'position'>>;

export type GraphAction =
  /** A graph read from the server: no history. */
  | { type: 'load'; graph: IGraph }
  /** The server's copy of what was just saved: replaces the present, keeps the history. */
  | { type: 'sync'; graph: IGraph }
  /** Template, import, Connect in order, Arrange by stage: one undo step. */
  | { type: 'replace'; graph: IGraph }
  | { type: 'add_node'; node: IWfNode }
  | { type: 'update_node'; id: string; patch: NodePatch; mergeKey?: string }
  | { type: 'update_config'; id: string; patch: StepConfig; mergeKey?: string }
  /** A drag in progress: no history (drag_end records it). */
  | { type: 'move_node'; id: string; position: { x: number; y: number } }
  /** A drag ended: one undo step back to where it started, when the step moved at all. */
  | { type: 'drag_end'; id: string; from: { x: number; y: number } }
  /** Arrow keys: a 10 px nudge, one undo step per key press. */
  | { type: 'nudge'; id: string; dx: number; dy: number }
  | { type: 'remove_node'; id: string }
  | { type: 'add_edge'; edge: IWfEdge }
  | { type: 'remove_edge'; id: string }
  | { type: 'undo' }
  | { type: 'redo' };

export const initialGraphState = (graph: IGraph = EMPTY_GRAPH): IGraphState => ({
  nodes: graph.nodes,
  edges: graph.edges,
  past: [],
  future: [],
  mergeKey: null
});

const present = (state: IGraphState): IGraph => ({ nodes: state.nodes, edges: state.edges });

function commit(state: IGraphState, next: IGraph, mergeKey: string | null = null): IGraphState {
  if (mergeKey !== null && mergeKey === state.mergeKey) return { ...state, ...next, future: [] };
  const past = [...state.past, present(state)].slice(-HISTORY_LIMIT);
  return { ...next, past, future: [], mergeKey };
}

function mapNode(state: IGraphState, id: string, change: (node: IWfNode) => IWfNode): IWfNode[] {
  return state.nodes.map((node) => (node.id === id ? change(node) : node));
}

export function graphReducer(state: IGraphState, action: GraphAction): IGraphState {
  switch (action.type) {
    case 'load':
      return initialGraphState(action.graph);
    case 'sync':
      return { ...state, nodes: action.graph.nodes, edges: action.graph.edges, mergeKey: null };
    case 'replace':
      return commit(state, action.graph);
    case 'add_node':
      return commit(state, { nodes: [...state.nodes, action.node], edges: state.edges });
    case 'update_node': {
      if (!state.nodes.some((node) => node.id === action.id)) return state;
      const nodes = mapNode(state, action.id, (node) => ({ ...node, ...action.patch }));
      return commit(state, { nodes, edges: state.edges }, action.mergeKey ?? null);
    }
    case 'update_config': {
      if (!state.nodes.some((node) => node.id === action.id)) return state;
      const nodes = mapNode(state, action.id, (node) => ({ ...node, config: { ...node.config, ...action.patch } }));
      return commit(state, { nodes, edges: state.edges }, action.mergeKey ?? null);
    }
    case 'move_node': {
      const position = { x: Math.round(action.position.x), y: Math.round(action.position.y) };
      return { ...state, nodes: mapNode(state, action.id, (node) => ({ ...node, position })), mergeKey: null };
    }
    case 'drag_end': {
      const node = state.nodes.find((item) => item.id === action.id);
      if (!node || (node.position.x === Math.round(action.from.x) && node.position.y === Math.round(action.from.y)))
        return state;
      const before = mapNode(state, action.id, (item) => ({ ...item, position: { ...action.from } }));
      return {
        ...state,
        past: [...state.past, { nodes: before, edges: state.edges }].slice(-HISTORY_LIMIT),
        future: [],
        mergeKey: null
      };
    }
    case 'nudge': {
      const node = state.nodes.find((item) => item.id === action.id);
      if (!node) return state;
      const position = { x: node.position.x + action.dx, y: node.position.y + action.dy };
      return commit(state, { nodes: mapNode(state, action.id, (item) => ({ ...item, position })), edges: state.edges });
    }
    case 'remove_node': {
      if (!state.nodes.some((node) => node.id === action.id)) return state;
      return commit(state, {
        nodes: state.nodes.filter((node) => node.id !== action.id),
        edges: state.edges.filter((edge) => edge.source !== action.id && edge.target !== action.id)
      });
    }
    case 'add_edge':
      if (connectionProblem(present(state), action.edge.source, action.edge.target)) return state;
      return commit(state, { nodes: state.nodes, edges: [...state.edges, action.edge] });
    case 'remove_edge':
      if (!state.edges.some((edge) => edge.id === action.id)) return state;
      return commit(state, { nodes: state.nodes, edges: state.edges.filter((edge) => edge.id !== action.id) });
    case 'undo': {
      const previous = state.past[state.past.length - 1];
      if (!previous) return state;
      return {
        ...previous,
        past: state.past.slice(0, -1),
        future: [present(state), ...state.future].slice(0, HISTORY_LIMIT),
        mergeKey: null
      };
    }
    case 'redo': {
      const next = state.future[0];
      if (!next) return state;
      return {
        ...next,
        past: [...state.past, present(state)].slice(-HISTORY_LIMIT),
        future: state.future.slice(1),
        mergeKey: null
      };
    }
  }
}

// ── Export as JSON and Import from JSON (3.18, 4.17) ────────────────────────────────────────────

export interface IExported {
  name: string;
  description: string | null;
  settings: Record<string, unknown>;
  nodes: IWfNode[];
  edges: IWfEdge[];
}

/** A step without its secrets or the uploaded file (files belong to one workflow). */
export function exportNode(node: IWfNode, secretKeys: string[]): IWfNode {
  const config: StepConfig = {};
  for (const [key, value] of Object.entries(node.config)) {
    if (key === 'secret_ref' || secretKeys.includes(key)) continue;
    config[key] = key === 'file_id' ? null : value;
  }
  return { ...node, config };
}

/** `{name}.workflow.json` (3.18): name, description, settings, nodes and edges; no organization, ids or secrets. */
export function exportWorkflow(
  name: string,
  description: string | null,
  settings: Record<string, unknown>,
  graph: IGraph,
  secretKeysOf: (type: string) => string[]
): IExported {
  const kept = { ...settings };
  delete kept.is_published;
  return {
    name,
    description: description || null,
    settings: kept,
    nodes: graph.nodes.map((node) => exportNode(node, secretKeysOf(node.type))),
    edges: graph.edges.map((edge) => ({ ...edge }))
  };
}

/** The server's download name: letters, digits, spaces, dashes and underscores kept, the rest "_". */
export function exportFileName(name: string): string {
  const safe = [...name]
    .map((ch) => (/[\p{L}\p{N} _-]/u.test(ch) ? ch : '_'))
    .join('')
    .trim();
  return `${safe || 'workflow'}.workflow.json`;
}

export const IMPORT_NOT_JSON = "This file isn't JSON.";
export const IMPORT_NOT_WORKFLOW = "This file isn't an automation exported from Askboard.";
export const IMPORT_UNKNOWN_STEP = "This file has a step of a type this workspace doesn't know: {type}.";

export interface IImported {
  graph: IGraph;
  name: string | null;
  description: string | null;
  settings: Record<string, unknown> | null;
}

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/**
 * Reads an exported workflow. Steps keep their ids and positions; unknown keys are dropped by the server on save.
 * Throws an Error with the sentence to show when the file can't be used.
 */
export function parseImport(text: string, steps: ICatalogStep[]): IImported {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    throw new Error(IMPORT_NOT_JSON);
  }
  if (!isObject(raw) || !Array.isArray(raw.nodes) || (raw.edges !== undefined && !Array.isArray(raw.edges)))
    throw new Error(IMPORT_NOT_WORKFLOW);
  const byType = new Map(steps.map((step) => [step.type, step]));
  const nodes: IWfNode[] = [];
  const ids = new Set<string>();
  for (const item of raw.nodes as unknown[]) {
    if (!isObject(item) || typeof item.id !== 'string' || !item.id || ids.has(item.id))
      throw new Error(IMPORT_NOT_WORKFLOW);
    const step = byType.get(String(item.type));
    if (!step) throw new Error(IMPORT_UNKNOWN_STEP.replace('{type}', String(item.type)));
    ids.add(item.id);
    const position = isObject(item.position) ? item.position : {};
    const handling = item.error_handling;
    nodes.push({
      id: item.id,
      type: step.type,
      layer: step.layer,
      name: typeof item.name === 'string' && item.name.trim() ? item.name : step.name,
      description: typeof item.description === 'string' ? item.description : step.description,
      position: { x: Number(position.x) || 0, y: Number(position.y) || 0 },
      config: { ...copyJson(step.defaults), ...(isObject(item.config) ? item.config : {}) },
      error_handling: handling === 'skip' || handling === 'empty' ? handling : 'fail',
      retries: typeof item.retries === 'number' ? item.retries : null
    });
  }
  const edges: IWfEdge[] = [];
  for (const item of (raw.edges as unknown[] | undefined) ?? []) {
    if (!isObject(item) || typeof item.source !== 'string' || typeof item.target !== 'string') continue;
    if (!ids.has(item.source) || !ids.has(item.target)) continue;
    const id =
      typeof item.id === 'string' && item.id
        ? item.id
        : newId(
            'e',
            edges.map((edge) => edge.id)
          );
    const order = typeof item.order === 'number' ? item.order : nextOrder(edges, item.target);
    edges.push({ id, source: item.source, target: item.target, order });
  }
  return {
    graph: { nodes, edges },
    name: typeof raw.name === 'string' ? raw.name : null,
    description: typeof raw.description === 'string' ? raw.description : null,
    settings: isObject(raw.settings) ? raw.settings : null
  };
}

/** Import (4.17): connections and datasets that aren't this workspace's are cleared, and so are uploaded files. */
export function clearForeignRefs(nodes: IWfNode[], connectionIds: Set<number>, datasetIds: Set<number>): IWfNode[] {
  return nodes.map((node) => {
    const config = { ...node.config };
    if ('connection_id' in config && !connectionIds.has(Number(config.connection_id))) config.connection_id = null;
    if ('dataset_id' in config && !datasetIds.has(Number(config.dataset_id))) config.dataset_id = null;
    if ('file_id' in config) config.file_id = null;
    delete config.secret_ref;
    return { ...node, config };
  });
}
