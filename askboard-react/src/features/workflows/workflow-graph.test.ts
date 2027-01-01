import { describe, expect, it } from 'vitest';
import { CATALOG } from './workflow-catalog.fixture';
import {
  arrangeByStage,
  BAND_GAP,
  BAND_WIDTH,
  bandLayout,
  canConnectInOrder,
  clearForeignRefs,
  COLUMN_STEP,
  columnX,
  connectInOrder,
  connectionProblem,
  countsOf,
  edgeLabel,
  etlTemplate,
  exportFileName,
  exportWorkflow,
  FIRST_Y,
  graphReducer,
  HISTORY_LIMIT,
  IGraph,
  IMPORT_NOT_JSON,
  IMPORT_NOT_WORKFLOW,
  initialGraphState,
  makeNode,
  newId,
  NODE_GAP,
  parseImport,
  placeInLayer,
  processingDepths,
  stableStringify
} from './workflow-graph';
import type { IWfEdge, IWfNode } from './workflow-types';

const steps = CATALOG.steps;
const step = (type: string) => steps.find((item) => item.type === type)!;

function node(type: string, id: string, x = 0, y = 0, name?: string): IWfNode {
  const made = makeNode(step(type), id, { x, y });
  return name ? { ...made, name } : made;
}
const edge = (id: string, source: string, target: string, order = 0): IWfEdge => ({ id, source, target, order });

describe('ids and plain helpers', () => {
  it('makes short ids that are not taken', () => {
    const values = [0, 0, 0.5];
    let at = 0;
    const random = () => values[Math.min(at++, values.length - 1)];
    const first = newId('n', [], random);
    expect(first).toMatch(/^n_[a-z0-9]{6}$/);
    const second = newId('n', [first], random);
    expect(second).not.toBe(first);
    expect(newId('e')).toMatch(/^e_[a-z0-9]{6}$/);
  });

  it('writes the same JSON whatever the key order', () => {
    expect(stableStringify({ b: 1, a: { d: 2, c: undefined } })).toBe(stableStringify({ a: { d: 2 }, b: 1 }));
  });

  it('makes a node with the palette name, description and default settings', () => {
    const made = makeNode(step('visual_transform'), 'n_1', { x: 10.4, y: 20.6 });
    expect(made).toMatchObject({
      id: 'n_1',
      type: 'visual_transform',
      layer: 'processing',
      name: 'Visual Transform',
      description: 'Select, group, filter, aggregate',
      position: { x: 10, y: 21 },
      error_handling: 'fail',
      retries: null
    });
    expect(made.config.operation).toBe('filter');
    // A copy: changing it leaves the catalogue alone.
    (made.config as Record<string, unknown>).operation = 'sort';
    expect(step('visual_transform').defaults.operation).toBe('filter');
  });
});

describe('the graph store', () => {
  const start = (): ReturnType<typeof initialGraphState> => initialGraphState({ nodes: [node('api', 'a')], edges: [] });

  it('adds, edits and removes steps, each one undo step', () => {
    let state = start();
    state = graphReducer(state, { type: 'add_node', node: node('email', 'b') });
    state = graphReducer(state, { type: 'update_node', id: 'b', patch: { name: 'Mail ops' } });
    expect(state.nodes.map((item) => item.name)).toEqual(['API', 'Mail ops']);
    expect(state.past).toHaveLength(2);
    state = graphReducer(state, { type: 'undo' });
    expect(state.nodes[1].name).toBe('Email');
    state = graphReducer(state, { type: 'undo' });
    expect(state.nodes).toHaveLength(1);
    state = graphReducer(state, { type: 'redo' });
    state = graphReducer(state, { type: 'redo' });
    expect(state.nodes[1].name).toBe('Mail ops');
    expect(state.future).toHaveLength(0);
  });

  it('keeps typing in one field as one undo step', () => {
    let state = start();
    for (const url of ['h', 'ht', 'https://x.io'])
      state = graphReducer(state, { type: 'update_config', id: 'a', patch: { url }, mergeKey: 'a:url' });
    expect(state.past).toHaveLength(1);
    expect(state.nodes[0].config.url).toBe('https://x.io');
    state = graphReducer(state, { type: 'update_config', id: 'a', patch: { method: 'POST' } });
    expect(state.past).toHaveLength(2);
    state = graphReducer(state, { type: 'undo' });
    state = graphReducer(state, { type: 'undo' });
    expect(state.nodes[0].config.url).toBeNull();
  });

  it('records a drag once, and only when the step moved', () => {
    let state = start();
    state = graphReducer(state, { type: 'move_node', id: 'a', position: { x: 5, y: 5 } });
    state = graphReducer(state, { type: 'move_node', id: 'a', position: { x: 50.2, y: 60.7 } });
    expect(state.past).toHaveLength(0);
    state = graphReducer(state, { type: 'drag_end', id: 'a', from: { x: 0, y: 0 } });
    expect(state.nodes[0].position).toEqual({ x: 50, y: 61 });
    expect(state.past).toHaveLength(1);
    state = graphReducer(state, { type: 'undo' });
    expect(state.nodes[0].position).toEqual({ x: 0, y: 0 });

    const still = graphReducer(start(), { type: 'drag_end', id: 'a', from: { x: 0, y: 0 } });
    expect(still.past).toHaveLength(0);
  });

  it('nudges by the arrow keys', () => {
    const state = graphReducer(start(), { type: 'nudge', id: 'a', dx: 10, dy: -10 });
    expect(state.nodes[0].position).toEqual({ x: 10, y: -10 });
    expect(state.past).toHaveLength(1);
  });

  it('removes a step with its links', () => {
    let state = initialGraphState({
      nodes: [node('api', 'a'), node('filter', 'f'), node('email', 'm')],
      edges: [edge('e1', 'a', 'f'), edge('e2', 'f', 'm')]
    });
    state = graphReducer(state, { type: 'remove_node', id: 'f' });
    expect(state.nodes.map((item) => item.id)).toEqual(['a', 'm']);
    expect(state.edges).toEqual([]);
  });

  it('refuses a link the rules refuse', () => {
    let state = initialGraphState({ nodes: [node('api', 'a'), node('email', 'm')], edges: [] });
    state = graphReducer(state, { type: 'add_edge', edge: edge('e1', 'm', 'a') });
    expect(state.edges).toEqual([]);
    state = graphReducer(state, { type: 'add_edge', edge: edge('e1', 'a', 'm') });
    expect(state.edges).toHaveLength(1);
    state = graphReducer(state, { type: 'remove_edge', id: 'e1' });
    expect(state.edges).toEqual([]);
  });

  it('keeps at most 50 undo steps', () => {
    let state = start();
    for (let index = 0; index < HISTORY_LIMIT + 10; index++)
      state = graphReducer(state, { type: 'nudge', id: 'a', dx: 1, dy: 0 });
    expect(state.past).toHaveLength(HISTORY_LIMIT);
  });

  it('loads without history and syncs the saved copy without losing it', () => {
    let state = graphReducer(start(), { type: 'nudge', id: 'a', dx: 1, dy: 0 });
    const saved: IGraph = { nodes: [{ ...state.nodes[0], config: { url: '' } }], edges: [] };
    state = graphReducer(state, { type: 'sync', graph: saved });
    expect(state.nodes[0].config).toEqual({ url: '' });
    expect(state.past).toHaveLength(1);
    state = graphReducer(state, { type: 'load', graph: saved });
    expect(state.past).toHaveLength(0);
  });
});

describe('connection rules', () => {
  const graph: IGraph = {
    nodes: [
      node('api', 'a', 0, 0, 'Orders API'),
      node('filter', 'f', 0, 0, 'Filter'),
      node('email', 'm', 0, 0, 'Email')
    ],
    edges: [edge('e1', 'a', 'f')]
  };

  it('names what is wrong', () => {
    expect(connectionProblem(graph, 'f', 'f')).toBe("A step can't link to itself.");
    expect(connectionProblem(graph, 'f', 'a')).toBe('Nothing can link into an input.');
    expect(connectionProblem(graph, 'm', 'f')).toBe("An output can't link onward.");
    expect(connectionProblem(graph, 'a', 'f')).toBe('Orders API is already linked to Filter.');
    expect(connectionProblem(graph, 'x', 'f')).toBe('Link two steps on the canvas.');
    expect(connectionProblem(graph, 'f', 'm')).toBeNull();
  });

  it('refuses a loop', () => {
    const chain: IGraph = {
      nodes: [node('filter', 'p', 0, 0, 'P'), node('sort', 'q', 0, 0, 'Q')],
      edges: [edge('e1', 'p', 'q')]
    };
    expect(connectionProblem(chain, 'q', 'p')).toBe('That link would make a loop between Q and P.');
  });
});

describe('Connect in order', () => {
  it('links inputs to the first step, the steps by x, the last to every output', () => {
    const graph: IGraph = {
      nodes: [
        node('api', 'a1'),
        node('upload', 'a2'),
        node('sort', 's2', 700),
        node('filter', 's1', 400),
        node('email', 'o1'),
        node('slack', 'o2')
      ],
      edges: [edge('old', 'a1', 'o1')]
    };
    let at = 0;
    const links = connectInOrder(graph, () => `e${++at}`).map((item) => [item.source, item.target]);
    expect(links).toEqual([
      ['a1', 's1'],
      ['a2', 's1'],
      ['s1', 's2'],
      ['s2', 'o1'],
      ['s2', 'o2']
    ]);
  });

  it('links every input to every output when there are no steps', () => {
    const graph: IGraph = { nodes: [node('api', 'a'), node('dataset', 'd'), node('email', 'm')], edges: [] };
    expect(connectInOrder(graph).map((item) => [item.source, item.target])).toEqual([
      ['a', 'm'],
      ['d', 'm']
    ]);
  });

  it('gives a Join its left and right order', () => {
    const graph: IGraph = {
      nodes: [node('api', 'a'), node('dataset', 'd'), node('join', 'j'), node('email', 'm')],
      edges: []
    };
    const links = connectInOrder(graph);
    expect(links.filter((item) => item.target === 'j').map((item) => item.order)).toEqual([0, 1]);
  });

  it('needs an input and an output', () => {
    expect(canConnectInOrder({ nodes: [node('api', 'a')], edges: [] })).toBe(false);
    expect(canConnectInOrder({ nodes: [node('api', 'a'), node('email', 'm')], edges: [] })).toBe(true);
  });
});

describe('bands and Arrange by stage', () => {
  it('widens the processing band for each extra column of steps', () => {
    const flat = bandLayout({ nodes: [], edges: [] });
    expect(flat.map((band) => [band.layer, band.x, band.width])).toEqual([
      ['input', 0, BAND_WIDTH],
      ['processing', BAND_WIDTH + BAND_GAP, BAND_WIDTH],
      ['output', 2 * (BAND_WIDTH + BAND_GAP), BAND_WIDTH]
    ]);
    const deep: IGraph = {
      nodes: [node('api', 'a'), node('filter', 'f'), node('sort', 's'), node('email', 'm')],
      edges: [edge('1', 'a', 'f'), edge('2', 'f', 's'), edge('3', 's', 'm')]
    };
    expect(processingDepths(deep)).toEqual(
      new Map([
        ['f', 1],
        ['s', 2]
      ])
    );
    expect(bandLayout(deep)[1].width).toBe(BAND_WIDTH + COLUMN_STEP);
  });

  it('places a clicked step under the last one of its layer', () => {
    const empty = placeInLayer({ nodes: [], edges: [] }, 'input');
    expect(empty).toEqual({ x: columnX(bandLayout({ nodes: [], edges: [] })[0]), y: FIRST_Y });
    const one: IGraph = { nodes: [node('api', 'a', 80, FIRST_Y)], edges: [] };
    expect(placeInLayer(one, 'input', { a: 150 }).y).toBe(FIRST_Y + 150 + NODE_GAP);
    expect(placeInLayer(one, 'output').y).toBe(FIRST_Y);
  });

  it('lays steps out in columns, 40 px apart, keeping their order', () => {
    const graph: IGraph = {
      nodes: [
        node('api', 'a', 999, 300),
        node('upload', 'u', 5, 10),
        node('filter', 'f'),
        node('sort', 's'),
        node('email', 'm')
      ],
      edges: [edge('1', 'a', 'f'), edge('2', 'f', 's'), edge('3', 's', 'm')]
    };
    const placed = new Map(arrangeByStage(graph, { u: 100 }).map((item) => [item.id, item.position]));
    const bands = bandLayout(graph);
    expect(placed.get('u')).toEqual({ x: columnX(bands[0]), y: FIRST_Y });
    expect(placed.get('a')).toEqual({ x: columnX(bands[0]), y: FIRST_Y + 100 + NODE_GAP });
    expect(placed.get('f')!.x).toBe(columnX(bands[1], 1));
    expect(placed.get('s')!.x).toBe(columnX(bands[1], 2));
    expect(placed.get('m')!.x).toBe(columnX(bands[2]));
  });
});

describe('Start from a template', () => {
  it('places five connected steps with default settings', () => {
    const template = etlTemplate(steps);
    expect(template.nodes.map((item) => item.type)).toEqual([
      'database',
      'clean_na',
      'aggregate',
      'store_database',
      'email'
    ]);
    const type = (id: string) => template.nodes.find((item) => item.id === id)!.type;
    expect(template.edges.map((item) => `${type(item.source)}>${type(item.target)}`)).toEqual([
      'database>clean_na',
      'clean_na>aggregate',
      'aggregate>store_database',
      'aggregate>email'
    ]);
    expect(new Set(template.nodes.map((item) => item.position.x)).size).toBe(4);
    expect(countsOf(template)).toEqual({ inputs: 1, steps: 2, outputs: 2, links: 4 });
  });
});

describe('Active Connections', () => {
  it('labels a link by its steps', () => {
    const graph: IGraph = {
      nodes: [node('database', 'd'), node('visual_transform', 'v')],
      edges: [edge('e', 'd', 'v')]
    };
    expect(edgeLabel(graph, graph.edges[0])).toBe('Database → Visual Transform');
  });
});

describe('Export and Import as JSON', () => {
  const secretKeys = (type: string) =>
    step(type)
      .fields.filter((field) => field.kind === 'secret')
      .map((field) => field.key);

  it('leaves out secrets, uploaded files and the published flag', () => {
    const api = node('api', 'a');
    api.config = { ...api.config, auth_type: 'bearer', bearer_token: 'tok', secret_ref: { configured: true } };
    const upload = node('upload', 'u');
    upload.config = { ...upload.config, file_id: 12 };
    const out = exportWorkflow(
      'Daily sync',
      '',
      { is_published: true, overlap_policy: 'skip' },
      { nodes: [api, upload], edges: [] },
      secretKeys
    );
    expect(out.description).toBeNull();
    expect(out.settings).toEqual({ overlap_policy: 'skip' });
    expect(out.nodes[0].config).not.toHaveProperty('bearer_token');
    expect(out.nodes[0].config).not.toHaveProperty('secret_ref');
    expect(out.nodes[0].config.auth_type).toBe('bearer');
    expect(out.nodes[1].config.file_id).toBeNull();
    expect(JSON.stringify(out)).not.toContain('tok');
  });

  it('names the file as the server does', () => {
    expect(exportFileName('Daily revenue: v2/final')).toBe('Daily revenue_ v2_final.workflow.json');
    expect(exportFileName('***')).toBe('___.workflow.json');
    expect(exportFileName('')).toBe('workflow.workflow.json');
  });

  it('reads back what it wrote', () => {
    const graph: IGraph = {
      nodes: [node('api', 'a', 10, 20), node('email', 'm', 30, 40)],
      edges: [edge('e1', 'a', 'm')]
    };
    const text = JSON.stringify(exportWorkflow('Copy me', 'About it', {}, graph, secretKeys));
    const back = parseImport(text, steps);
    expect(back.name).toBe('Copy me');
    expect(back.description).toBe('About it');
    expect(back.graph.nodes.map((item) => [item.id, item.type, item.layer, item.position])).toEqual([
      ['a', 'api', 'input', { x: 10, y: 20 }],
      ['m', 'email', 'output', { x: 30, y: 40 }]
    ]);
    expect(back.graph.edges).toEqual([edge('e1', 'a', 'm')]);
  });

  it('says why a file can not be used', () => {
    expect(() => parseImport('{nope', steps)).toThrow(IMPORT_NOT_JSON);
    expect(() => parseImport('{"name":"x"}', steps)).toThrow(IMPORT_NOT_WORKFLOW);
    expect(() => parseImport('{"nodes":[{"id":"a","type":"teleport"}]}', steps)).toThrow(
      "This file has a step of a type this workspace doesn't know: teleport."
    );
  });

  it('fills defaults and drops links to steps it does not have', () => {
    const back = parseImport(
      JSON.stringify({ nodes: [{ id: 'a', type: 'api' }], edges: [{ source: 'a', target: 'gone' }] }),
      steps
    );
    expect(back.graph.nodes[0].name).toBe('API');
    expect(back.graph.nodes[0].config.method).toBe('GET');
    expect(back.graph.edges).toEqual([]);
  });

  it("clears another workspace's connections, datasets and files", () => {
    const db = node('database', 'd');
    db.config = { ...db.config, connection_id: 7 };
    const ds = node('dataset', 's');
    ds.config = { ...ds.config, dataset_id: 3 };
    const cleared = clearForeignRefs([db, ds], new Set([1]), new Set([3]));
    expect(cleared[0].config.connection_id).toBeNull();
    expect(cleared[1].config.dataset_id).toBe(3);
  });
});
